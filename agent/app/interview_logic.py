"""出题、追问、评分的业务规则。图节点只负责暂停和流转。"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from app.answer_guard import enforce_answer_evidence, point_supported
from app.cite import CiteError, retry_hint, validate_missing_topic, validate_refs
from app.config import settings
from app.identifiers import check_identifiers
from app.index_build import slice_lines
from app.llm import LlmError, Usage, chat_json
from app.schema import check_evaluation, check_followup, check_question
from app.prompts import DATA_RULE, EVAL_SYSTEM, FOLLOWUP_SYSTEM, QUESTION_SYSTEM, wrap
from app.score import IncompleteEvaluation, incomplete_result, score_answer


MAX_TOPICS = 8
MAX_REVIEW_TOPICS = 2
MIN_METHOD_LINES = 5


def _req_key(text: str) -> str:
    value = re.sub(r"[\s、，,。；;：:和与及/]", "", str(text or ""))
    return value.replace("复习：", "")


def is_tiny_method(ref: Dict[str, Any], symbols: List[Dict[str, Any]]) -> bool:
    """只有几行的方法（例如 ThreadLocal 的 set/get）讲不出调用流程，不适合作为主题代码。"""
    found = _lookup_symbol(ref, symbols)
    if (found.get("symbol_kind") or ref.get("kind") or "") != "方法":
        return False
    start = int(found.get("start_line") or ref.get("start") or 0)
    end = int(found.get("end_line") or ref.get("end") or 0)
    return 0 < end - start + 1 < MIN_METHOD_LINES


def class_key(ref: Dict[str, Any]) -> str:
    """同一个类：文件 + 类名。方法用 owner，类本身用自己的名字。"""
    if not ref or not ref.get("file"):
        return ""
    return f"{ref.get('file')}#{ref.get('owner') or ref.get('symbol') or ''}"


def _lookup_symbol(ref: Dict[str, Any], symbols: List[Dict[str, Any]]) -> Dict[str, Any]:
    for s in symbols:
        if s.get("file_path") == ref.get("file") and s.get("symbol_name") == ref.get("symbol") \
                and int(s.get("start_line") or 0) == int(ref.get("start") or 0):
            return s
    for s in symbols:
        if s.get("file_path") == ref.get("file") and s.get("symbol_name") == ref.get("symbol"):
            return s
    return {"file_path": ref.get("file"), "symbol_name": ref.get("symbol"), "owner": ref.get("owner") or "",
            "symbol_kind": ref.get("kind") or ""}


def is_flow_suitable(ref: Dict[str, Any], symbols: List[Dict[str, Any]], snippets: Optional[Dict[str, str]] = None) -> bool:
    """启动类、配置类、DTO/实体/常量不适合出“讲调用流程”的题。"""
    from app.evidence import ROLE_BUSINESS, symbol_role
    if not ref or not ref.get("file"):
        return False
    path = str(ref.get("file"))
    if not path.endswith((".java", ".py")):
        return False
    return symbol_role(_lookup_symbol(ref, symbols), snippets) == ROLE_BUSINESS


def choose_ref(refs: List[Dict[str, Any]], symbols: List[Dict[str, Any]], snippets: Optional[Dict[str, str]],
               used_classes: Optional[set] = None) -> Dict[str, Any]:
    """优先选有业务逻辑的类和方法；同一场已经问过的类往后排。都没有时返回空。"""
    used_classes = used_classes or set()
    refs = [r for r in refs or [] if (r.get("file") or "").endswith((".java", ".py"))]
    good = [r for r in refs if is_flow_suitable(r, symbols, snippets)]
    good = [r for r in good if not is_tiny_method(r, symbols)] or good
    fresh = [r for r in good if class_key(r) not in used_classes]
    pool = fresh or good
    methods = [r for r in pool if (r.get("kind") or "") == "方法"]
    pool = methods or pool
    return dict(pool[0]) if pool else {}


def _business_refs_for(requirement: str, symbols: List[Dict[str, Any]], snippets: Optional[Dict[str, str]]) -> List[Dict[str, Any]]:
    from app.topic_match import related_symbols
    refs = []
    for s in related_symbols(requirement, symbols):
        refs.append({"file": s["file_path"], "start": s["start_line"], "end": s["end_line"], "symbol": s["symbol_name"],
                     "owner": s.get("owner") or "", "kind": s.get("symbol_kind") or ""})
    return [r for r in refs if is_flow_suitable(r, symbols, snippets)]


def pick_topics(gaps: List[Dict[str, Any]], weak_points: List[Dict[str, Any]],
                symbols: List[Dict[str, Any]], limit: int = MAX_TOPICS,
                snippets: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    """选题规则：
    - 复习主题最多 2 个，同一条 JD 要求只复习一次，且换成这条要求下有业务逻辑的代码；
    - 其余位置按对照结果依次安排 JD 的其他要求，每条要求只出一次；
    - 不再用无关符号补足题数，没有新主题就结束。
    """
    topics: List[Dict[str, Any]] = []
    seen_topics = set()
    used_classes: set = set()
    gap_by_req = {(g.get("requirement") or ""): g for g in gaps}

    def gap_for(origin: str) -> Dict[str, Any]:
        """薄弱点记的是上一场的要求文字，模型重新拆 JD 时措辞可能略有不同（“熟悉 Java、Spring Boot”和“熟悉 Java 和 Spring Boot”）。
        先精确匹配，再按去掉标点和连接词后的文字匹配。"""
        if origin in gap_by_req:
            return gap_by_req[origin]
        key = _req_key(origin)
        for req, g in gap_by_req.items():
            if key and _req_key(req) == key:
                return g
        return {}
    for weak in weak_points:
        if weak.get("status") == "已掌握":
            continue
        point = weak.get("point_text") or "薄弱点"
        code_ref = weak.get("code_ref") or {}
        origin = weak.get("topic") or code_ref.get("requirement") or point
        if origin in seen_topics or any(_req_key(origin) == _req_key(x) for x in seen_topics):
            continue
        gap = gap_for(origin)
        candidates = list(gap.get("code_evidence") or [])
        if code_ref.get("file"):
            candidates.append(code_ref)
        ref = choose_ref(candidates, symbols, snippets, used_classes)
        if not ref and gap.get("code_evidence") == [] and gap:
            ref = {}
        if not ref and not gap:
            ref = code_ref if code_ref.get("file") and is_flow_suitable(code_ref, symbols, snippets) else {}
            if not ref:
                extra = _business_refs_for(origin, symbols, snippets)
                ref = choose_ref(extra, symbols, snippets, used_classes)
        compare = code_ref.get("compare_evidence") or gap.get("compare_evidence") or []
        if not ref and compare:
            # 代码里没有这项技术，但有可对比的相近实现：复习时仍用对比代码出题
            ref = dict(compare[0])
        missing = not bool(gap.get("code_evidence")) if gap else not bool(ref)
        topics.append({
            "topic": "复习：" + origin,
            "origin_topic": origin,
            "reason": "上一场未掌握",
            "code_ref": ref,
            "compare_evidence": compare,
            "weak_point": point,
            "weak_points": [point],
            "missing_code": missing,
            "question_kind": "missing_impl" if missing else "code",
            "gap_status": gap.get("status") or "",
            "resume_evidence": gap.get("resume_evidence") or "",
        })
        if ref:
            used_classes.add(class_key(ref))
        seen_topics.add(origin)
        if len(topics) >= MAX_REVIEW_TOPICS:
            break
    # 同一条要求的其他薄弱点合并进同一个复习主题，报告里仍能看到
    for weak in weak_points:
        origin = weak.get("topic") or (weak.get("code_ref") or {}).get("requirement")
        for t in topics:
            if t["origin_topic"] == origin and weak.get("point_text") and weak.get("point_text") not in t["weak_points"]:
                t["weak_points"].append(weak.get("point_text"))
    priority = {"RESUME_ONLY": 0, "MISSING": 1, "CODE_ONLY": 2, "COVERED": 3}
    ordered = sorted(gaps, key=lambda g: priority.get(g.get("status") or "", 9))
    for gap in ordered:
        if len(topics) >= limit:
            break
        requirement = gap.get("requirement") or "项目实现"
        if requirement in seen_topics or any(_req_key(requirement) == _req_key(x) for x in seen_topics):
            continue
        refs = gap.get("code_evidence") or []
        compare = gap.get("compare_evidence") or []
        if refs:
            ref = choose_ref(refs, symbols, snippets, used_classes) or choose_ref(refs, symbols, snippets)
            missing = not bool(ref)
            if missing:
                ref = {}
        else:
            ref = compare[0] if compare else {}
            missing = True
        topics.append({
            "topic": requirement,
            "origin_topic": requirement,
            "reason": gap.get("status"),
            "code_ref": ref,
            "compare_evidence": compare,
            "weak_point": None,
            "missing_code": missing,
            "question_kind": "missing_impl" if missing else "code",
            "gap_status": gap.get("status") or "",
            "resume_evidence": gap.get("resume_evidence") or "",
        })
        if ref and not missing:
            used_classes.add(class_key(ref))
        seen_topics.add(requirement)
    return topics[:limit]


def _fallback_symbol(symbols: List[Dict[str, Any]], offset: int = 0) -> Dict[str, Any]:
    def usable(item: Dict[str, Any]) -> bool:
        path = (item.get("file_path") or "").replace("\\", "/")
        parts = path.lower().split("/")
        if any(part in {"test", "tests"} for part in parts) or parts[-1].startswith("test_"):
            return False
        span = int(item.get("end_line") or 0) - int(item.get("start_line") or 0)
        return item.get("symbol_kind") in {"类", "接口", "方法"} and span >= 4

    methods = [s for s in symbols if s.get("symbol_kind") == "方法" and usable(s)]
    classes = [s for s in symbols if s.get("symbol_kind") in {"类", "接口"} and usable(s)]
    pool = methods or classes or [s for s in symbols if s.get("symbol_kind") != "文件"]
    if not pool:
        pool = symbols
    if not pool:
        return {}
    item = pool[offset % len(pool)]
    return {
        "file": item["file_path"],
        "start": item["start_line"],
        "end": item["end_line"],
        "symbol": item["symbol_name"],
        "owner": item.get("owner") or "",
    }


def generate_question(topic: Dict[str, Any], files: List[Dict[str, Any]],
                      symbols: List[Dict[str, Any]], snippets: Dict[str, str],
                      followup_of: Optional[Dict[str, Any]] = None,
                      last_answer: str = "",
                      force_bad_first: bool = False) -> Dict[str, Any]:
    hint = ""
    last_error = None
    for attempt in range(3):
        draft = _draft_question(topic, snippets, followup_of, last_answer, hint, force_bad_first and attempt == 0)
        try:
            _validate_question(draft, topic, files, symbols)
            draft["cite_attempts"] = attempt + 1
            draft = _pin_to_topic(draft, topic, symbols, snippets, followup_of)
            draft["snippet"] = _join_snippets(draft.get("code_refs") or [], snippets)
            return _finish_question(draft, topic, is_followup=bool(followup_of))
        except CiteError as exc:
            last_error = exc
            hint = retry_hint(exc)
    fallback = _rule_question(topic, snippets, followup_of)
    try:
        _validate_question(fallback, topic, files, symbols)
    except CiteError as fallback_error:
        if fallback.get("code_refs"):
            ref = fallback["code_refs"][0]
            fallback["question"] = (
                f"请打开 `{ref.get('file')}` 第 {ref.get('start')}-{ref.get('end')} 行，"
                f"讲解 `{ref.get('symbol')}` 在项目里负责什么。"
            )
            validate_refs(fallback["code_refs"], files, symbols, fallback["question"])
            if not missing_compare_kept(topic, fallback):
                # 兜底题已经改成“讲解这段代码”，不再是对比题，得分点也要跟着换成讲解代码的得分点
                topic = {**topic, "question_kind": "code", "missing_code": False}
                fallback["must_points"] = [f"说明 {ref.get('symbol')} 的职责", "结合引用行号讲清主要步骤"]
                fallback["good_points"] = ["提到失败处理或边界情况"]
        elif "其实有相关实现" in str(fallback_error):
            # 对照结果认为代码里没有证据，但索引里能按关键词或语言找到相关符号。
            # 这时不再坚持“没有找到”，改成引用其中一个相关符号来提问，避免整场面试失败。
            from app.topic_match import related_symbols
            origin = topic.get("origin_topic") or topic.get("topic") or ""
            hits = related_symbols(origin, symbols)
            item = hits[0]
            ref = {
                "file": item["file_path"],
                "start": item["start_line"],
                "end": item["end_line"],
                "symbol": item["symbol_name"],
                "owner": item.get("owner") or "",
            }
            label = f"{ref['owner']}.{ref['symbol']}" if ref["owner"] and ref["owner"] != ref["symbol"] else ref["symbol"]
            if followup_of:
                fallback["question"] = (
                    f"你刚才的回答还不够具体。请继续结合 `{label}`（{ref['file']} 第 {ref['start']}-{ref['end']} 行）"
                    f"说明它的输入、关键步骤和失败时怎么处理。"
                )
            else:
                fallback["question"] = (
                    f"请打开 `{ref['file']}` 第 {ref['start']}-{ref['end']} 行，讲解 `{label}` 在项目里负责什么，"
                    f"一次调用会经过哪些步骤。"
                )
            fallback["code_refs"] = [ref]
            fallback["must_points"] = [f"说明 {ref['symbol']} 的职责", "结合引用行号讲清主要步骤"]
            validate_refs(fallback["code_refs"], files, symbols, fallback["question"])
            topic = {**topic, "question_kind": "code", "missing_code": False}
        else:
            _validate_question(fallback, topic, files, symbols)
    fallback["cite_attempts"] = 3
    fallback["cite_fallback"] = True
    fallback["cite_error"] = str(last_error) if last_error else ""
    fallback["snippet"] = _join_snippets(fallback.get("code_refs") or [], snippets)
    return _finish_question(fallback, topic, is_followup=bool(followup_of))


OFF_TOPIC_ASKS = ("设计", "你会怎么", "如何改", "怎么改", "改造", "如果要", "如果让你", "做在哪里", "做到什么程度", "卡在哪")


def _align_code_question(draft: Dict[str, Any], topic: Dict[str, Any], ref: Dict[str, Any]) -> Dict[str, Any]:
    """真实模式下代码题的得分点由规则给出：说明引用代码的职责、讲清主要步骤。

    模型有时改问别的：问索引优化经历、问“如果改成 Redis 你会怎么设计”。这时题目和得分点问的不是同一件事，
    按得分点回答反而会丢分。规则：题目必须点名引用的方法或类，并且不能改问设计方案或经历；否则换成规则题面。
    """
    text = str(draft.get("question") or "")
    names = [n for n in (ref.get("symbol"), ref.get("owner")) if n]
    named = any(n in text for n in names)
    off_topic = any(k in text for k in OFF_TOPIC_ASKS)
    if named and not off_topic:
        return draft
    rule = _rule_question(topic, {}, None)
    rule["text_replaced"] = True
    rule["model_question"] = text
    return rule


def _align_missing_question(draft: Dict[str, Any], topic: Dict[str, Any]) -> Dict[str, Any]:
    """代码里没有这项技术、也没有对比代码时，得分点是“说明这项经历做在哪里、做到什么程度”。题目要问这两点。"""
    text = str(draft.get("question") or "")
    if "哪里" in text or "程度" in text:
        return draft
    rule = _rule_question(topic, {}, None)
    rule["text_replaced"] = True
    rule["model_question"] = text
    return rule


def _align_followup(draft: Dict[str, Any], parent: Dict[str, Any]) -> Dict[str, Any]:
    """追问的得分点沿用上一题引用的代码。

    - 上一题引用了代码：追问要点名这段代码的方法或类，否则换成规则追问；
    - 上一题是“没有实现”的经历题且没有引用：追问仍要问做在哪里、做到什么程度。
    """
    text = str(draft.get("question") or "")
    refs = parent.get("code_refs") or draft.get("code_refs") or []
    if refs and refs[0].get("file"):
        ref = refs[0]
        names = [n for n in (ref.get("symbol"), ref.get("owner")) if n]
        if any(n in text for n in names):
            return draft
    elif "哪里" in text or "程度" in text:
        return draft
    topic = {"topic": parent.get("topic"), "origin_topic": parent.get("origin_topic") or parent.get("topic"),
             "code_ref": refs[0] if refs else {}, "question_kind": parent.get("question_kind") or "code",
             "compare_evidence": parent.get("compare_evidence") or []}
    rule = _rule_question(topic, {}, {**parent, "code_refs": refs})
    rule["code_refs"] = refs
    rule["text_replaced"] = True
    rule["model_question"] = text
    return rule


def _pin_to_topic(draft: Dict[str, Any], topic: Dict[str, Any], symbols: List[Dict[str, Any]],
                  snippets: Dict[str, str], followup_of: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """真实模型出的代码题，引用必须落在程序为这个主题选好的代码上。

    程序选题时已经按对照证据挑了有业务逻辑的类和方法。模型如果改引到别的类
    （例如启动类、配置类，或者和这条 JD 要求无关的代码），题目和引用就对不上，
    这时改用规则题：题目和引用都来自主题选好的代码。追问沿用上一题的引用，不在这里处理。
    """
    if settings.use_mock or draft.get("cite_fallback"):
        return draft
    kind = topic.get("question_kind") or ("missing_impl" if topic.get("missing_code") else "code")
    if followup_of:
        return _align_followup(draft, followup_of)
    ref = topic.get("code_ref") or {}
    refs = draft.get("code_refs") or []
    if kind != "code" or not ref.get("file") or not refs:
        if kind == "missing_impl" and not refs:
            return _align_missing_question(draft, topic)
        return draft
    first = refs[0]
    found = _lookup_symbol(first, symbols)
    first_class = class_key({"file": first.get("file"), "owner": found.get("owner") or first.get("owner"),
                             "symbol": first.get("symbol")})
    same = first.get("file") == ref.get("file") and (
        (first.get("symbol") or "") == (ref.get("symbol") or "") or first_class == class_key(ref)
    )
    if same and is_flow_suitable(first, symbols, snippets):
        return _align_code_question(draft, topic, ref)
    rule = _rule_question(topic, snippets, None)
    rule["cite_replaced"] = True
    rule["model_refs"] = refs
    return rule


def _finish_question(draft: Dict[str, Any], topic: Dict[str, Any], is_followup: bool = False) -> Dict[str, Any]:
    draft = _stamp_topic(draft, topic)
    if draft.get("rubric_by_rule") or not settings.use_mock:
        # 真实模式下得分点由规则按题目类型给出，保证得分点和题目、追问对应，也不受模型写出的长得分点影响
        draft.update(rubric_for(draft))
    draft = normalize_rubric(draft)
    draft["question"] = with_context(draft["question"], topic, is_followup or bool(draft.get("is_followup")))
    return draft


STATUS_TEXT = {
    "COVERED": "简历和代码都能对上",
    "CODE_ONLY": "代码里有实现，简历没有写",
    "RESUME_ONLY": "简历写了，代码里没有找到实现",
    "MISSING": "简历和代码都没有对上",
}


def rubric_for(question: Dict[str, Any]) -> Dict[str, Any]:
    refs = question.get("code_refs") or []
    symbol = (refs[0].get("symbol") if refs else "") or "这段代码"
    kind = question.get("question_kind") or "code"
    text = question.get("question") or ""
    if question.get("is_followup") and "换个角度" in text:
        if refs:
            return {"must_points": [f"说明 {symbol} 失败或异常时的表现", "说明你会怎么处理"],
                    "good_points": ["提到边界情况"], "rubric_by_rule": True}
        return {"must_points": ["说明准备怎么设计", "说明先做哪一步"], "good_points": [], "rubric_by_rule": True}
    if kind == "missing_impl" and not refs:
        return {"must_points": ["说明这项经历做在哪里", "说明做到什么程度"],
                "good_points": ["说明如果没做过，卡在哪一步"], "rubric_by_rule": True}
    if kind == "missing_impl":
        return {"must_points": [f"说明 {symbol} 的职责", "说明对比代码和原主题是否同一回事"],
                "good_points": ["提到失败处理或边界情况"], "rubric_by_rule": True}
    if question.get("is_followup"):
        return {"must_points": [f"说明 {symbol} 的职责", "结合引用代码说明关键步骤"],
                "good_points": ["提到失败处理或边界情况"], "rubric_by_rule": True}
    return {"must_points": [f"说明 {symbol} 的职责", "结合引用行号讲清主要步骤"],
            "good_points": ["提到失败处理或边界情况"], "rubric_by_rule": True}


def with_context(question: str, topic: Dict[str, Any], is_followup: bool = False) -> str:
    """主题目前在面试里补一句背景，让题目能看出和 JD 要求、简历写法、对照结论的关系。"""
    if is_followup or (question or "").startswith("【"):
        return question
    origin = topic.get("origin_topic") or topic.get("topic") or ""
    if not origin or origin.startswith("讲解 "):
        return question
    parts = [f"JD 要求「{origin}」"]
    resume = (topic.get("resume_evidence") or "").strip()
    if resume:
        parts.append("简历：" + (resume[:60] + "…" if len(resume) > 60 else resume))
    status = STATUS_TEXT.get(topic.get("gap_status") or "")
    if status:
        parts.append("对照结论：" + status)
    if topic.get("weak_point"):
        points = topic.get("weak_points") or [topic.get("weak_point")]
        parts.append("上一场没讲清：" + "；".join(str(x) for x in points[:2]))
    return "【" + "｜".join(parts) + "】" + question


MAX_MUST_POINTS = 3
MAX_GOOD_POINTS = 2
MAX_POINT_CHARS = 40


def normalize_rubric(draft: Dict[str, Any]) -> Dict[str, Any]:
    """得分点数量和长度设上限，报告不会太长；重复的得分点去掉。"""
    def clean(points, limit):
        out = []
        for p in points or []:
            text = " ".join(str(p).split())
            if len(text) > MAX_POINT_CHARS:
                cut = re.split(r"[，,；;：:。]", text)[0]
                text = cut if 4 <= len(cut) <= MAX_POINT_CHARS else text[:MAX_POINT_CHARS]
            if text and text not in out:
                out.append(text)
        return out[:limit]
    draft["must_points"] = clean(draft.get("must_points"), MAX_MUST_POINTS)
    draft["good_points"] = clean(draft.get("good_points"), MAX_GOOD_POINTS)
    draft["red_flags"] = clean(draft.get("red_flags"), 2)
    return draft


def missing_compare_kept(topic: Dict[str, Any], fallback: Dict[str, Any]) -> bool:
    """索引里确实没有该主题实现、兜底题引用的是对比代码时，保留对比题的问法和得分点。"""
    compare = topic.get("compare_evidence") or []
    refs = fallback.get("code_refs") or []
    if not compare or not refs:
        return False
    keys = {(c.get("file"), c.get("symbol")) for c in compare}
    return (refs[0].get("file"), refs[0].get("symbol")) in keys


def _stamp_topic(draft: Dict[str, Any], topic: Dict[str, Any]) -> Dict[str, Any]:
    draft["topic"] = str(draft.get("topic") or topic.get("topic") or "")
    draft["origin_topic"] = topic.get("origin_topic") or topic.get("topic") or draft["topic"]
    draft["question_kind"] = topic.get("question_kind") or ("missing_impl" if topic.get("missing_code") else "code")
    draft["compare_evidence"] = topic.get("compare_evidence") or []
    return draft


def _validate_question(draft: Dict[str, Any], topic: Dict[str, Any],
                       files: List[Dict[str, Any]], symbols: List[Dict[str, Any]]) -> None:
    kind = topic.get("question_kind") or ("missing_impl" if topic.get("missing_code") else "code")
    refs = draft.get("code_refs") or []
    if kind == "missing_impl":
        origin = topic.get("origin_topic") or topic.get("topic") or ""
        validate_missing_topic(origin, symbols, draft)
        if refs:
            validate_refs(refs, files, symbols, draft.get("question") or "")
        return
    validate_refs(refs, files, symbols, draft.get("question") or "")


def _draft_question(topic: Dict[str, Any], snippets: Dict[str, str],
                    followup_of: Optional[Dict[str, Any]], last_answer: str,
                    hint: str, force_bad: bool) -> Dict[str, Any]:
    if settings.use_mock or force_bad:
        draft = _rule_question(topic, snippets, followup_of)
        if force_bad:
            draft["code_refs"] = [{"file": "not-exist/Fake.java", "start": 1, "end": 9, "symbol": "Fake"}]
            draft["question"] = "请讲解 FakeService 的实现。"
        return draft
    ref = topic.get("code_ref") or {}
    snippet = ""
    if ref.get("file"):
        snippet = slice_lines(snippets, ref.get("file") or "", int(ref.get("start") or 1), int(ref.get("end") or 1))
    user = "\n".join([
        DATA_RULE,
        wrap("TOPIC", json.dumps(topic, ensure_ascii=False)),
        wrap("CODE", snippet[:2500]),
        wrap("FOLLOWUP_OF", json.dumps(followup_of or {}, ensure_ascii=False)),
        wrap("LAST_ANSWER", last_answer[:2000]),
        hint,
    ])
    try:
        parsed = chat_json([
            {"role": "system", "content": QUESTION_SYSTEM},
            {"role": "user", "content": user},
        ], Usage(), checker=check_question)
        refs = parsed.get("code_refs")
        if refs is None:
            refs = [ref] if ref.get("file") else []
        return {
            "question": str(parsed.get("question") or ""),
            "topic": str(parsed.get("topic") or topic.get("topic") or ""),
            "code_refs": refs,
            "must_points": parsed.get("must_points") or [],
            "good_points": parsed.get("good_points") or [],
            "red_flags": parsed.get("red_flags") or [],
        }
    except LlmError as exc:
        # 真实模型模式出题失败时直接报错，不悄悄改用规则题目
        raise LlmError(f"模型出题失败：{exc}") from exc


def _rule_question(topic: Dict[str, Any], snippets: Dict[str, str],
                   followup_of: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    ref = topic.get("code_ref") or {}
    symbol = ref.get("symbol") or "这段代码"
    path = ref.get("file") or ""
    start = int(ref.get("start") or 1)
    end = int(ref.get("end") or start)
    owner = ref.get("owner") or ""
    label = f"{owner}.{symbol}" if owner and owner != symbol else symbol
    weak = topic.get("weak_point")
    origin = topic.get("origin_topic") or topic.get("topic") or symbol
    parent_refs = (followup_of or {}).get("code_refs") or []
    if not path and parent_refs and parent_refs[0].get("file"):
        # 主题本身没有代码位置，但上一题已经引用了校验过的代码（例如兜底时改成了代码题），追问沿用这份引用
        ref = parent_refs[0]
        symbol = ref.get("symbol") or symbol
        path = ref.get("file") or ""
        start = int(ref.get("start") or 1)
        end = int(ref.get("end") or start)
        owner = ref.get("owner") or ""
        label = f"{owner}.{symbol}" if owner and owner != symbol else symbol
    missing = topic.get("question_kind") == "missing_impl" or topic.get("missing_code")
    if missing and path and (followup_of or {}).get("question_kind") == "code":
        missing = False
    compare = topic.get("compare_evidence") or []
    second = bool(followup_of) and "换个角度" in str((followup_of or {}).get("_followup_reason") or "")
    if followup_of and second:
        if path:
            question = (
                f"换个角度：如果 `{label}`（{path} 第 {start}-{end} 行）收到异常输入或依赖的服务失败，"
                f"会发生什么？你会怎么处理？"
            )
            must = [f"说明 {symbol} 失败或异常时的表现", "说明你会怎么处理"]
            refs = [{"file": path, "start": start, "end": end, "symbol": symbol, "owner": owner}]
        else:
            question = f"换个角度：如果项目里要补上「{origin}」，你会怎么设计？先做哪一步？"
            must = ["说明准备怎么设计", "说明先做哪一步"]
            refs = []
    elif followup_of:
        if missing and not (followup_of.get("code_refs") or path):
            question = (
                f"你刚才的回答还不够具体。请继续说明「{origin}」这项经历是在哪里做的、做到什么程度。"
            )
            must = ["说明这项经历做在哪里", "说明做到什么程度"]
            refs: List[Dict[str, Any]] = []
        elif missing:
            question = (
                f"你刚才的回答还不够具体。请继续结合对比代码 `{label}`（{path} 第 {start}-{end} 行）"
                f"说明它和「{origin}」是不是一回事，以及失败时怎么处理。"
            )
            must = ["说明对比代码的职责", "说明它和原主题是否同一回事"]
            refs = [{"file": path, "start": start, "end": end, "symbol": symbol, "owner": owner}]
        else:
            question = (
                f"你刚才的回答还不够具体。请继续结合 `{symbol}`（{path} 第 {start}-{end} 行）"
                f"说明它的输入、关键步骤和失败时怎么处理。"
            )
            must = [f"指出 {symbol} 的职责", "结合引用代码说明关键步骤"]
            refs = [{"file": path, "start": start, "end": end, "symbol": symbol, "owner": owner}]
    elif missing and not path:
        if weak:
            question = (
                f"上一场这里没有讲清：{weak}。主题仍是「{origin}」。"
                f"当前索引里没有找到与「{origin}」相关的实现。"
                f"请说明这项经历是在哪里做的、做到什么程度。如果项目里其实没有做，也请直接说明。"
            )
        else:
            question = (
                f"当前索引里没有找到与「{origin}」相关的实现。"
                f"请说明这项经历是在哪里做的、做到什么程度。如果项目里其实没有做，也请直接说明。"
            )
        must = ["说明这项经历做在哪里", "说明做到什么程度"]
        refs = []
    elif missing:
        question = (
            f"当前索引里没有找到与「{origin}」相关的实现，但找到了可以对比的代码。"
            f"请打开 `{path}` 第 {start}-{end} 行，结合 `{label}` 说明这段代码做了什么，"
            f"以及它和「{origin}」是不是一回事。"
        )
        must = [f"说明 {symbol} 的职责", "说明对比代码和原主题是否同一回事"]
        refs = [{"file": path, "start": start, "end": end, "symbol": symbol, "owner": owner}]
    elif weak:
        question = (
            f"上一场这里没有讲清：{weak}。请打开 `{path}` 第 {start}-{end} 行，"
            f"结合 `{symbol}` 重新说明。"
        )
        must = [weak, f"说明 {symbol} 的职责"]
        refs = [{"file": path, "start": start, "end": end, "symbol": symbol, "owner": owner}]
    else:
        question = (
            f"请打开 `{path}` 第 {start}-{end} 行，讲解 `{symbol}` 在项目里负责什么，"
            f"一次调用会经过哪些步骤。"
        )
        must = [f"说明 {symbol} 的职责", "结合引用行号讲清主要步骤"]
        refs = [{"file": path, "start": start, "end": end, "symbol": symbol, "owner": owner}]
    return {
        "question": question,
        "topic": str(topic.get("topic") or origin),
        "origin_topic": origin,
        "question_kind": "missing_impl" if missing else "code",
        "code_refs": refs,
        "must_points": must,
        "good_points": ["提到失败处理或边界情况"] if not missing or path else ["说明如果没做过，卡在哪一步"],
        "red_flags": ["描述与引用代码明显不符"],
        "compare_evidence": compare,
    }


def decide_followup(question: Dict[str, Any], answer: str, followup_count: int,
                    evaluation: Dict[str, Any]) -> Dict[str, Any]:
    if followup_count >= 2:
        return {"need_followup": False, "reason": "本题追问已满 2 次"}
    if settings.use_mock:
        short = len((answer or "").strip()) < 40
        missed = evaluation.get("missed_points") or []
        need = short or bool(missed)
        angle = "换个角度问失败处理和边界" if followup_count == 1 else "请把刚才没讲清的步骤补上"
        return {
            "need_followup": need,
            "question": "",
            "reason": angle if need else "回答已覆盖主要得分点",
        }
    try:
        parsed = chat_json([
            {"role": "system", "content": FOLLOWUP_SYSTEM},
            {"role": "user", "content": "\n".join([
                DATA_RULE,
                wrap("QUESTION", question.get("question") or ""),
                wrap("ANSWER", answer[:3000]),
                wrap("EVAL", json.dumps({
                    "missed": evaluation.get("missed_points"),
                    "followup_count": followup_count,
                }, ensure_ascii=False)),
            ])},
        ], Usage(), checker=check_followup)
        need = bool(parsed.get("need_followup"))
        return {
            "need_followup": need,
            "question": str(parsed.get("question") or ""),
            "reason": str(parsed.get("reason") or ""),
        }
    except LlmError:
        return {"need_followup": False, "reason": "追问模型失败，进入下一题"}


def evaluate_answer(question: Dict[str, Any], answer: str, symbols: List[Dict[str, Any]],
                    snippets: Dict[str, str]) -> Dict[str, Any]:
    names = [s.get("symbol_name") for s in symbols if s.get("symbol_name")]
    # 源码里出现过的名字不算“查不到”，避免把片段里的类型和调用误判成未知标识符
    for text in (snippets or {}).values():
        names.extend(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text or ""))
    ident = check_identifiers(answer, names)
    rubric = {
        "must_points": question.get("must_points") or [],
        "good_points": question.get("good_points") or [],
    }
    raw = _raw_evaluation(question, answer, snippets)
    raw = enforce_answer_evidence(question, answer, raw, snippets)
    try:
        scored = score_answer(rubric, raw, ident["unknown"])
    except IncompleteEvaluation as exc:
        scored = incomplete_result(str(exc))
    scored["identifier_check"] = ident
    scored["comment"] = raw.get("comment") or ""
    scored["model_raw_keys"] = sorted(list(raw.keys()))
    return scored


def _raw_evaluation(question: Dict[str, Any], answer: str, snippets: Dict[str, str]) -> Dict[str, Any]:
    must = list(question.get("must_points") or [])
    good = list(question.get("good_points") or [])
    if settings.use_mock:
        covered = []
        missed = []
        for point in must + good:
            if point_supported(question, answer or "", point):
                covered.append(point)
            else:
                missed.append(point)
        claims = []
        text = answer or ""
        for sym in _symbols_of(question):
            if sym and (f"没有{sym}" in text or f"不存在{sym}" in text):
                ref = (question.get("code_refs") or [{}])[0]
                claims.append({
                    "claim": f"回答称 {sym} 不存在",
                    "file": ref.get("file"),
                    "start": ref.get("start"),
                    "end": ref.get("end"),
                    "reason": "索引和引用行号里能找到该符号",
                })
        return {
            "covered_points": covered,
            "missed_points": missed,
            "incorrect_claims": claims,
            "comment": "mock 模式按去重后的回答内容和标识符做规则评分，不是真实模型判断。",
        }
    snippet = _join_snippets(question.get("code_refs") or [], snippets)
    try:
        parsed = chat_json([
            {"role": "system", "content": EVAL_SYSTEM},
            {"role": "user", "content": "\n".join([
                DATA_RULE,
                wrap("QUESTION", question.get("question") or ""),
                wrap("RUBRIC", json.dumps({
                    "must_points": must,
                    "good_points": good,
                    "red_flags": question.get("red_flags") or [],
                }, ensure_ascii=False)),
                wrap("CODE", snippet[:3000]),
                wrap("ANSWER", (answer or "")[:4000]),
            ])},
        ], Usage(), checker=check_evaluation)
        return parsed
    except LlmError as exc:
        return {"comment": f"模型评分失败：{exc}"}


def _symbols_of(question: Dict[str, Any]) -> List[str]:
    names = []
    for ref in question.get("code_refs") or []:
        if ref.get("symbol"):
            names.append(str(ref["symbol"]))
    return names


def _join_snippets(refs: List[Dict[str, Any]], snippets: Dict[str, str]) -> str:
    parts = []
    for ref in refs:
        parts.append(slice_lines(
            snippets,
            str(ref.get("file") or ""),
            int(ref.get("start") or 1),
            int(ref.get("end") or 1),
        ))
    return "\n\n".join(parts)

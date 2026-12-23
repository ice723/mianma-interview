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


def pick_topics(gaps: List[Dict[str, Any]], weak_points: List[Dict[str, Any]],
                symbols: List[Dict[str, Any]], limit: int = 5) -> List[Dict[str, Any]]:
    topics: List[Dict[str, Any]] = []
    seen_topics = set()
    # 下一场优先考还没掌握的薄弱点，主题仍回到原来的要求
    for weak in weak_points:
        if weak.get("status") == "已掌握":
            continue
        point = weak.get("point_text") or "薄弱点"
        code_ref = weak.get("code_ref") or {}
        origin = weak.get("topic") or code_ref.get("requirement") or point
        missing = code_ref.get("question_kind") == "missing_impl" or not code_ref.get("file")
        topics.append({
            "topic": "复习：" + point,
            "origin_topic": origin,
            "reason": "上一场未掌握",
            "code_ref": code_ref if code_ref.get("file") else {},
            "compare_evidence": code_ref.get("compare_evidence") or [],
            "weak_point": point,
            "missing_code": missing,
            "question_kind": "missing_impl" if missing else "code",
        })
        if origin:
            seen_topics.add(origin)
        if len(topics) >= limit:
            return topics[:limit]
    priority = {"RESUME_ONLY": 0, "MISSING": 1, "CODE_ONLY": 2, "COVERED": 3}
    ordered = sorted(gaps, key=lambda g: priority.get(g.get("status") or "", 9))
    for gap in ordered:
        requirement = gap.get("requirement") or "项目实现"
        if requirement in seen_topics:
            continue
        refs = gap.get("code_evidence") or []
        compare = gap.get("compare_evidence") or []
        missing = not bool(refs)
        ref = refs[0] if refs else (compare[0] if compare else {})
        topics.append({
            "topic": requirement,
            "origin_topic": requirement,
            "reason": gap.get("status"),
            "code_ref": ref,
            "compare_evidence": compare,
            "weak_point": None,
            "missing_code": missing,
            "question_kind": "missing_impl" if missing else "code",
        })
        seen_topics.add(requirement)
        if len(topics) >= max(4, min(limit, 6)):
            break
    while len(topics) < 4:
        ref = _fallback_symbol(symbols, offset=len(topics))
        if not ref:
            break
        topics.append({
            "topic": f"讲解 {ref.get('symbol')}",
            "origin_topic": f"讲解 {ref.get('symbol')}",
            "reason": "补足代码主题",
            "code_ref": ref,
            "compare_evidence": [],
            "weak_point": None,
            "missing_code": False,
            "question_kind": "code",
        })
    return topics[:6]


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
            draft["snippet"] = _join_snippets(draft.get("code_refs") or [], snippets)
            return _stamp_topic(draft, topic)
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
    return _stamp_topic(fallback, topic)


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
    if followup_of:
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

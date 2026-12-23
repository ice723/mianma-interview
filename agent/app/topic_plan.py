"""选题：决定一场面试问哪些主题、每个主题用哪段代码。

规则：
- 上一场没掌握的薄弱点先复习，复习主题最多 2 个，同一条 JD 要求只复习一次；
- 其余位置按对照结果依次安排 JD 的其他要求：简历写了但代码没有 > 两边都没有 > 代码有但简历没写 > 两边都有；
- 每条要求只出一次，一场默认最多 6 个主题（INTERVIEW_MAX_TOPICS 可改）；
- 主题代码优先选有业务逻辑的方法，启动类、配置类、DTO 和只有几行的方法不选；同一场已问过的类往后排。
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from app.config import settings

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
    if (ref.get("symbol") or "") == "lifespan":
        # FastAPI 的 lifespan 只是启动时建目录，不算业务逻辑
        return False
    return symbol_role(_lookup_symbol(ref, symbols), snippets) == ROLE_BUSINESS


def _own_and_called_text(ref: Dict[str, Any], snippets: Dict[str, str]) -> str:
    """这段代码的文本，加上同一文件里被它直接调用的方法的文本。"""
    lines = (snippets.get(ref.get("file") or "") or "").splitlines()
    start = max(1, int(ref.get("start") or 1))
    end = min(len(lines), max(start, int(ref.get("end") or start)))
    own = "\n".join(lines[start - 1:end])
    called = set(re.findall(r"\b([A-Za-z_]\w*)\s*\(", own)) - {ref.get("symbol") or ""}
    extra = []
    for i, line in enumerate(lines):
        m = re.search(r"\b(?:def|void|boolean|int|long|String|[A-Z]\w*(?:<[^>]*>)?)\s+([A-Za-z_]\w*)\s*\(", line)
        if not m or m.group(1) not in called:
            continue
        j = i
        while j < len(lines) and "{" not in lines[j] and ":" not in lines[j]:
            j += 1
        depth = 0
        started = False
        while j < len(lines):
            extra.append(lines[j])
            depth += lines[j].count("{") - lines[j].count("}")
            started = started or "{" in lines[j]
            if started and depth <= 0:
                break
            if not started and lines[j].rstrip().endswith(":") and (ref.get("file") or "").endswith(".py"):
                k = j + 1
                indent = len(lines[j]) - len(lines[j].lstrip())
                while k < len(lines) and (not lines[k].strip() or len(lines[k]) - len(lines[k].lstrip()) > indent):
                    extra.append(lines[k]); k += 1
                break
            j += 1
    return own + "\n" + "\n".join(extra)


def mentions_requirement(ref: Dict[str, Any], requirement: str, snippets: Optional[Dict[str, str]]) -> bool:
    """这段代码的名字、文件名或代码内容里有没有出现这条要求里的技术词（例如 rabbit、redis）。"""
    from app.topic_match import keyword_hit, requirement_keys
    keys = [k for k in requirement_keys(requirement) if k.isascii()]
    if not keys:
        return False
    # 看这段代码自己的内容和它在同一个文件里直接调用的方法：Redis 限流写在 doFilterInternal 调用的 allow 里。
    # 不看整个文件，否则同一个文件里的其他方法（例如只列文档的 DocumentController.list）也会被当成相关。
    text = _own_and_called_text(ref, snippets or {})
    for k in keys:
        if keyword_hit(k, ref.get("symbol") or "", ref.get("file") or ""):
            return True
        if k.lower() in text.lower():
            return True
    return False


def choose_ref(refs: List[Dict[str, Any]], symbols: List[Dict[str, Any]], snippets: Optional[Dict[str, str]],
               used_classes: Optional[set] = None, requirement: str = "") -> Dict[str, Any]:
    """优先选有业务逻辑的类和方法；同一场已经问过的类往后排。都没有时返回空。
    给出要求时，名字或内容里出现这项技术的代码排在前面，避免因为“问过的类往后排”而选到和这项技术无关的代码。"""
    used_classes = used_classes or set()
    refs = [r for r in refs or [] if (r.get("file") or "").endswith((".java", ".py"))]
    good = [r for r in refs if is_flow_suitable(r, symbols, snippets)]
    good = [r for r in good if not is_tiny_method(r, symbols)] or good
    related = [r for r in good if requirement and mentions_requirement(r, requirement, snippets)]
    fresh = [r for r in good if class_key(r) not in used_classes]
    related_fresh = [r for r in fresh if r in related]
    # 先选没问过、又和这项技术直接相关的代码；没有时允许再用和这项技术直接相关的类；都没有才按原来的顺序
    pool = related_fresh or related or fresh or good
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
                symbols: List[Dict[str, Any]], limit: Optional[int] = None,
                snippets: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    """选题规则：
    - 复习主题最多 2 个，同一条 JD 要求只复习一次，且换成这条要求下有业务逻辑的代码；
    - 其余位置按对照结果依次安排 JD 的其他要求，每条要求只出一次；
    - 不再用无关符号补足题数，没有新主题就结束。
    """
    limit = settings.interview_max_topics if limit is None else limit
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
        ref = choose_ref(candidates, symbols, snippets, used_classes, origin)
        if not ref and gap.get("code_evidence") == [] and gap:
            ref = {}
        if not ref and not gap:
            ref = code_ref if code_ref.get("file") and is_flow_suitable(code_ref, symbols, snippets) else {}
            if not ref:
                extra = _business_refs_for(origin, symbols, snippets)
                ref = choose_ref(extra, symbols, snippets, used_classes, origin)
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
            "gap_note": gap.get("note") or "",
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
            ref = choose_ref(refs, symbols, snippets, used_classes, requirement) or choose_ref(refs, symbols, snippets, None, requirement)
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
            "gap_note": gap.get("note") or "",
        })
        if ref and not missing:
            used_classes.add(class_key(ref))
        seen_topics.add(requirement)
    return topics[:limit]



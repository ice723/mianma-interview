"""JD 拆条、简历对照、代码对照。mock 模式用关键词规则，真实模式走模型后再用索引核对引用。"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from app.cite import CiteError, validate_refs
from app.evidence import describe_evidence, find_evidence, public_ref
from app.config import settings
from app.llm import LlmError, Usage, chat_json
from app.schema import check_gap, check_jd
from app.prompts import DATA_RULE, GAP_SYSTEM, JD_SYSTEM, wrap
from app.redact import redact
from app.topic_match import (
    KEYWORD_HINTS,
    compare_symbols,
    is_test_path,
    keyword_hit,
    related_symbols,
    requirement_keys,
)


def split_jd(jd_text: str) -> List[Dict[str, str]]:
    text = redact(jd_text or "")
    if not settings.use_mock:
        try:
            parsed = chat_json([
                {"role": "system", "content": JD_SYSTEM},
                {"role": "user", "content": DATA_RULE + "\n" + wrap("JD", text[:6000])},
            ], Usage(), checker=check_jd)
            items = parsed.get("requirements") or []
            result = []
            for item in items:
                line = str(item.get("text") or "").strip()
                if line:
                    result.append({"text": line, "category": str(item.get("category") or "其他")})
            if result:
                return result[:10]
        except LlmError as exc:
            # 真实模型模式失败时直接报错，不悄悄改用规则拆条
            raise LlmError(f"模型拆分 JD 失败：{exc}") from exc
    return _split_jd_rules(text)


TITLE_LINE_RE = re.compile(r"^(岗位|职位|招聘岗位|岗位名称|职位名称|应聘岗位)\s*[:：]")


def _split_jd_rules(text: str) -> List[Dict[str, str]]:
    lines = []
    for raw in re.split(r"[\n；;。]", text):
        line = re.sub(r"^[\s\d\.、\-\*•]+", "", raw).strip()
        if len(line) >= 4:
            lines.append(line)
    # “岗位：xxx”“职位：xxx”这类标题行只是岗位名称，不是要求
    body = [line for line in lines if not TITLE_LINE_RE.match(line)]
    if body:
        lines = body
    if len(lines) < 3:
        for title, keys in KEYWORD_HINTS:
            if any(k.lower() in text.lower() for k in keys):
                lines.append(title)
    uniq = []
    for line in lines:
        if line not in uniq:
            uniq.append(line)
    return [{"text": item, "category": "技能"} for item in uniq[:8]]


def analyze_gaps(requirements: List[Dict[str, str]], resume_text: str,
                 files: List[Dict[str, Any]], symbols: List[Dict[str, Any]],
                 snippets: Dict[str, str], aux_texts: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    resume = redact(resume_text or "")
    results = []
    for req in requirements:
        found = find_evidence(req["text"], files, symbols, snippets, aux_texts)
        if settings.use_mock:
            results.append(_gap_rules(req, resume, symbols, snippets, found))
        else:
            results.append(_gap_model(req, resume, files, symbols, snippets, found))
    return results


def _is_constructor(symbol: Dict[str, Any]) -> bool:
    owner = symbol.get("owner") or ""
    return symbol.get("symbol_kind") == "方法" and bool(owner) and symbol.get("symbol_name") == owner


def evidence_item(symbol: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "file": symbol["file_path"],
        "start": symbol["start_line"],
        "end": symbol["end_line"],
        "symbol": symbol["symbol_name"],
        "owner": symbol.get("owner") or "",
        "kind": symbol.get("symbol_kind") or "",
    }


def select_evidence(symbols: List[Dict[str, Any]], limit: int = 3) -> List[Dict[str, Any]]:
    """优先给最能说明问题的方法，不把类和它的构造方法拆成两条。"""
    ranked = []
    for symbol in symbols:
        if symbol.get("symbol_kind") == "文件" or _is_constructor(symbol):
            continue
        path = symbol.get("file_path") or ""
        if is_test_path(path):
            continue
        span = int(symbol.get("end_line") or 0) - int(symbol.get("start_line") or 0)
        ranked.append((span, symbol))
    methods = [item for item in ranked if item[1].get("symbol_kind") == "方法"]
    types = [item for item in ranked if item[1].get("symbol_kind") != "方法"]
    methods.sort(key=lambda item: item[0], reverse=True)
    types.sort(key=lambda item: item[0], reverse=True)
    chosen = [item[1] for item in (methods or types)[:limit]]
    if methods:
        owners = {(s.get("file_path"), s.get("owner") or s.get("symbol_name")) for s in chosen}
        chosen = [
            s for s in chosen
            if not (
                s.get("symbol_kind") in {"类", "接口", "枚举", "记录"}
                and (s.get("file_path"), s.get("symbol_name")) in owners
            )
        ]
    return [evidence_item(symbol) for symbol in chosen]


def _rank_related(requirement: str, symbols: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    keys = requirement_keys(requirement)
    scored = []
    for symbol in related_symbols(requirement, symbols):
        name = symbol.get("symbol_name") or ""
        path = symbol.get("file_path") or ""
        score = sum(3 for k in keys if keyword_hit(k, name, "")) + sum(1 for k in keys if keyword_hit(k, "", path))
        span = int(symbol.get("end_line") or 0) - int(symbol.get("start_line") or 0)
        method_bonus = 2 if symbol.get("symbol_kind") == "方法" and not _is_constructor(symbol) else 0
        scored.append((score + method_bonus, span, symbol))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item[2] for item in scored]


def _resume_rule(req_text: str, resume: str, techs: List[str]) -> bool:
    keys = requirement_keys(req_text)
    lower = resume.lower()
    if any(k in lower for k in keys):
        return True
    from app.evidence import matched_techs
    for tech in matched_techs(resume):
        if tech["name"] in techs:
            return True
    return False


def _combine(resume_hit: bool, found: Dict[str, Any]) -> Dict[str, Any]:
    """按程序证据和简历是否体现得出结论。"""
    level = found["level"]
    code_hit = level == "used"
    status = _status(resume_hit, code_hit)
    if code_hit:
        evidence = [public_ref(e) for e in found["used"][:3]]
    else:
        evidence = []
    if level == "used":
        note = _note(status, False)
        kinds = {e.get("level") for e in found["used"]}
        if kinds == {"config"}:
            note += " 代码证据来自配置文件中的连接配置，没有找到直接调用的业务代码。"
    elif level == "declared_only":
        where = "简历写了，但" if resume_hit else ""
        note = f"{where}依赖文件里声明了相关依赖，但源码和配置里没有找到实际使用，不能算已实现。"
    else:
        note = _note(status, False)
    return {"code_hit": code_hit, "status": status, "code_evidence": evidence, "note": note,
            "code_level": level}


def _gap_rules(req: Dict[str, str], resume: str, symbols: List[Dict[str, Any]],
               snippets: Dict[str, str], found: Dict[str, Any]) -> Dict[str, Any]:
    req_text = req["text"]
    resume_hit = _resume_rule(req_text, resume, found["techs"])
    merged = _combine(resume_hit, found)
    compare = [] if merged["code_hit"] else select_evidence(_rank_compare(req_text, symbols))
    note = merged["note"]
    if compare and "对比" not in note:
        note += " 索引里有可对比的相近实现，面试时可以对照着问。"
    return {
        "requirement": req_text,
        "category": req.get("category") or "技能",
        "resume_hit": resume_hit,
        "resume_evidence": "简历中出现了相关表述" if resume_hit else "简历中没有找到对应表述",
        "code_hit": merged["code_hit"],
        "code_level": merged["code_level"],
        "code_evidence": merged["code_evidence"],
        "declared_evidence": [public_ref(e) for e in found["declared"][:3]],
        "compare_evidence": compare,
        "status": merged["status"],
        "note": note,
    }


def _rank_compare(requirement: str, symbols: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    hits = compare_symbols(requirement, symbols)
    hits.sort(
        key=lambda item: (
            1 if item.get("symbol_kind") == "方法" and not _is_constructor(item) else 0,
            int(item.get("end_line") or 0) - int(item.get("start_line") or 0),
        ),
        reverse=True,
    )
    return hits


def _gap_model(req: Dict[str, str], resume: str, files: List[Dict[str, Any]],
               symbols: List[Dict[str, Any]], snippets: Dict[str, str],
               found: Dict[str, Any]) -> Dict[str, Any]:
    # 模型只看程序找到的候选证据，不再把截断的符号清单交给模型自己找
    try:
        parsed = chat_json([
            {"role": "system", "content": GAP_SYSTEM},
            {"role": "user", "content": "\n".join([
                DATA_RULE,
                wrap("REQUIREMENT", req["text"]),
                wrap("RESUME", resume[:4000]),
                wrap("CODE_EVIDENCE", describe_evidence(found)),
            ])},
        ], Usage(), checker=check_gap)
    except LlmError as exc:
        # 真实模型模式失败时直接报错，不悄悄改用规则对照
        raise LlmError(f"模型对照失败：{exc}") from exc
    resume_hit = bool(parsed.get("resume_hit"))
    merged = _combine(resume_hit, found)
    compare = [] if merged["code_hit"] else select_evidence(_rank_compare(req["text"], symbols))
    note = str(parsed.get("note") or "").strip()
    # 模型说明和程序结论冲突时，以程序证据为准，并换成规则说明
    if merged["code_level"] == "used" and (not parsed.get("code_hit") or parsed.get("status") in {"RESUME_ONLY", "MISSING"}):
        note = merged["note"] + "（模型原先认为代码里没有对应实现，程序在索引里找到了使用证据，已按程序结果更正。）"
    elif merged["code_level"] != "used" and (parsed.get("code_hit") or parsed.get("status") in {"COVERED", "CODE_ONLY"}):
        note = merged["note"]
    elif merged["code_level"] == "declared_only" or not note:
        note = merged["note"]
    if compare and "对比" not in note:
        note += " 索引里有可对比的相近实现，面试时可以对照着问。"
    return {
        "requirement": req["text"],
        "category": req.get("category") or "技能",
        "resume_hit": resume_hit,
        "resume_evidence": str(parsed.get("resume_evidence") or ""),
        "code_hit": merged["code_hit"],
        "code_level": merged["code_level"],
        "code_evidence": merged["code_evidence"],
        "declared_evidence": [public_ref(e) for e in found["declared"][:3]],
        "compare_evidence": compare,
        "status": merged["status"],
        "note": note[:480],
    }


def _symbols_for_refs(refs: List[Dict[str, Any]], symbols: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    found = []
    for ref in refs:
        path = str(ref.get("file") or ref.get("file_path") or "")
        name = str(ref.get("symbol") or "")
        for symbol in symbols:
            if symbol.get("file_path") == path and (not name or symbol.get("symbol_name") == name):
                found.append(symbol)
                break
    return found


def _status(resume_hit: bool, code_hit: bool) -> str:
    if resume_hit and code_hit:
        return "COVERED"
    if (not resume_hit) and code_hit:
        return "CODE_ONLY"
    if resume_hit and (not code_hit):
        return "RESUME_ONLY"
    return "MISSING"


def _note(status: str, has_compare: bool = False) -> str:
    text = {
        "COVERED": "简历和代码都能对上，面试时核对是否讲得清。",
        "CODE_ONLY": "代码里有实现，但简历没写，面试可能被问到却没准备。",
        "RESUME_ONLY": "简历写了，但当前索引里找不到对应实现，有讲不清或简历夸大的风险。",
        "MISSING": "JD 要求了，简历和代码都还对不上。",
    }[status]
    if has_compare:
        text += " 索引里有可对比的相近实现，面试时可以对照着问。"
    return text

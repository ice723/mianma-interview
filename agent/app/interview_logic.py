"""评分：把一次回答交给模型（或 mock 规则）判断覆盖了哪些得分点，再由代码按规则算分。

选题在 topic_plan.py，出题在 question_gen.py，追问在 followup.py。
这里保留旧的导入名字，方便其他模块和测试继续使用。
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from app.answer_guard import enforce_answer_evidence, is_code_question, point_supported
from app.config import settings
from app.followup import build_followup, decide_followup, missed_points  # noqa: F401
from app.identifiers import check_identifiers
from app.index_build import slice_lines
from app.llm import LlmError, Usage, chat_json
from app.prompts import DATA_RULE, EVAL_REGULAR_SYSTEM, EVAL_SYSTEM, wrap
from app.question_gen import generate_main_question  # noqa: F401
from app.schema import check_evaluation
from app.score import IncompleteEvaluation, incomplete_result, score_answer
from app.topic_plan import class_key, pick_topics  # noqa: F401


def evaluate_answer(question: Dict[str, Any], answer: str, symbols: List[Dict[str, Any]],
                    snippets: Dict[str, str], code_check: bool = True) -> Dict[str, Any]:
    names = [s.get("symbol_name") for s in symbols if s.get("symbol_name")]
    # 源码里出现过的名字不算“查不到”，避免把片段里的类型和调用误判成未知标识符
    for text in (snippets or {}).values():
        names.extend(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text or ""))
    ident = check_identifiers(answer, names) if code_check else {"unknown": [], "known": []}
    rubric = {
        "must_points": question.get("must_points") or [],
        "good_points": question.get("good_points") or [],
    }
    raw = _raw_evaluation(question, answer, snippets)
    if not code_check:
        raw["incorrect_claims"] = []
    raw = enforce_answer_evidence(question, answer, raw, snippets)
    try:
        scored = score_answer(rubric, raw, ident["unknown"])
    except IncompleteEvaluation as exc:
        scored = incomplete_result(str(exc))
    expression = raw.get("expression_score")
    if type(expression) in (int, float) and 0 <= expression <= 10:
        scored["expression_score"] = round(expression, 1)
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
        for ref in question.get("code_refs") or []:
            sym = ref.get("symbol")
            if sym and (f"没有{sym}" in text or f"不存在{sym}" in text):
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
            "comment": "已按得分点核对回答内容。",
        }
    snippet = _join_snippets(question.get("code_refs") or [], snippets)
    regular = not is_code_question(question)
    system_prompt = EVAL_REGULAR_SYSTEM if regular else EVAL_SYSTEM
    system_prompt += (
        "另在同一 JSON 顶层返回 expression_score 数字，独立评价回答的表达结构（0到10分）。"
        "是否直接回应问题占4分、组织有层次占3分、关键细节清楚占3分。完全无关或空话给0分。"
        "不要根据点评长度或内容得分推断表达分。"
    )
    parts = [
        DATA_RULE,
        wrap("QUESTION", question.get("question") or ""),
        wrap("RUBRIC", json_dumps({
            "must_points": must,
            "good_points": good,
            "red_flags": question.get("red_flags") or [],
        })),
    ]
    if not regular:
        parts.append(wrap("CODE", snippet[:8000]))
    parts.append(wrap("ANSWER", (answer or "")[:4000]))
    try:
        return chat_json([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": "\n".join(parts)},
        ], Usage(), checker=check_evaluation)
    except LlmError as exc:
        # 评分失败不给 0 分：缺少字段会被判为“无法评分”，这一轮不计入总分
        return {"comment": f"模型评分失败：{exc}"}


def json_dumps(value: Any) -> str:
    import json
    return json.dumps(value, ensure_ascii=False)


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


def generate_question(topic: Dict[str, Any], files: List[Dict[str, Any]], symbols: List[Dict[str, Any]],
                      snippets: Dict[str, str], followup_of: Optional[Dict[str, Any]] = None,
                      last_answer: str = "", force_bad_first: bool = False) -> Dict[str, Any]:
    """兼容旧调用：主问题走出题模块；追问按上一题的得分点生成。"""
    if followup_of:
        targets = list(followup_of.get("must_points") or [])[:2] or ["说明关键步骤"]
        parent = dict(followup_of)
        parent.setdefault("origin_topic", topic.get("origin_topic") or topic.get("topic"))
        if not parent.get("code_refs") and (topic.get("code_ref") or {}).get("file"):
            parent["code_refs"] = [topic["code_ref"]]
        return build_followup(parent, targets, 1)
    return generate_main_question(topic, files, symbols, snippets, force_bad_first=force_bad_first)


def validate_question_refs(question: Dict[str, Any], symbols_files: List[Dict[str, Any]],
                           symbols: List[Dict[str, Any]]) -> None:
    """检查题目引用的文件和行号在索引里存在。"""
    from app.cite import validate_refs
    if question.get("code_refs"):
        validate_refs(question["code_refs"], symbols_files, symbols, question.get("question") or "")

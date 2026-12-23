"""追问：只问上一次回答没讲到的得分点，追问由程序按得分点生成，不再让模型另写一道题。

规则：
- 每个主题最多追问 2 次；
- 第一次追问：问上一次回答没讲到的得分点（最多 2 条）；
- 第二次追问：只问还没讲到、而且上一次追问没问过的得分点；没有这样的得分点就不追问；
- 同一主题连续两次回答都是“未掌握”（基本没答出来），不再追问，进入下一主题。

追问的得分点就是它问的那几条，所以题目和得分点一定对应。
"""

from __future__ import annotations

from typing import Any, Dict, List

from app.question_gen import MAX_QUESTION_CHARS, origin_of, ref_label

MAX_FOLLOWUPS = 2
# “答不出”按“未掌握”（低于 4 分）算；“薄弱”说明讲到了一部分，仍可以追问
LOW_GRADES = {"未掌握"}


def _hit(point: str, items: List[str]) -> bool:
    needle = point.strip()
    return any(needle == x.strip() or needle in x or x in needle for x in items)


def missed_points(question: Dict[str, Any], evaluation: Dict[str, Any]) -> List[str]:
    """这道题的得分点里，回答没讲到的那些。以题目自己的得分点为准，不用模型改写过的说法。"""
    points = list(question.get("must_points") or []) + list(question.get("good_points") or [])
    must = list(question.get("must_points") or [])
    if evaluation.get("status") != "SCORED":
        return []
    covered = [str(x) for x in evaluation.get("covered_points") or []]
    missed = [p for p in must if not _hit(p, covered)]
    missed += [p for p in points if p not in must and _hit(p, [str(x) for x in evaluation.get("missed_points") or []])]
    return missed


def covered_points(question: Dict[str, Any], evaluation: Dict[str, Any]) -> List[str]:
    """这道题的得分点里，回答讲到了的那些。"""
    if evaluation.get("status") != "SCORED":
        return []
    covered = [str(x) for x in evaluation.get("covered_points") or []]
    points = list(question.get("must_points") or []) + list(question.get("good_points") or [])
    return [p for p in points if _hit(p, covered)]


def decide_followup(question: Dict[str, Any], evaluation: Dict[str, Any], followup_count: int,
                    asked_points: List[str], low_streak: int,
                    topic_points: List[str] | None = None, topic_covered: List[str] | None = None,
                    topic_must: List[str] | None = None) -> Dict[str, Any]:
    """topic_points 是这个主题主问题的全部得分点，topic_covered 是这个主题到目前为止讲到过的得分点。
    不传时只看当前这道题。"""
    if followup_count >= MAX_FOLLOWUPS:
        return {"need_followup": False, "reason": "这个主题已经追问 2 次"}
    if low_streak >= 2:
        return {"need_followup": False, "reason": "连续两次回答未掌握，进入下一主题"}
    if topic_points is None:
        missed = missed_points(question, evaluation)
    else:
        covered = list(topic_covered or []) + covered_points(question, evaluation)
        missed = [p for p in topic_points if not _hit(p, covered)]
        if evaluation.get("status") != "SCORED":
            missed = []
    if followup_count == 0:
        # 先问必须讲到的得分点，再问加分点
        targets = missed[:2]
    else:
        # 上一次追问已经答到“基本掌握”及以上，不再追问
        if evaluation.get("grade") in {"掌握", "基本掌握"}:
            return {"need_followup": False, "reason": "追问已答到基本掌握，进入下一主题"}
        # 第二次追问只问必须讲到、还没讲到、而且上次追问没问过的得分点
        must = list(topic_must if topic_must is not None else (question.get("must_points") or []))
        targets = [p for p in missed if p in must and not _hit(p, asked_points)][:1]
    if not targets:
        return {"need_followup": False, "reason": "没有新的没讲到的得分点"}
    return {"need_followup": True, "targets": targets, "reason": "回答没讲到：" + "；".join(targets)}


def build_followup(parent: Dict[str, Any], targets: List[str], followup_no: int) -> Dict[str, Any]:
    refs = parent.get("code_refs") or []
    where = f"结合 {ref_label(refs[0])}，" if refs and refs[0].get("file") else ""
    lead = "再追问一次：" if followup_no >= 2 else "请补充说明："
    # 得分点本身可能以句号结尾，拼接后再加句号会出现“。。”
    points = "；".join(str(t).strip().rstrip("。.；; ") for t in targets)
    text = lead + where + points + "。"
    if len(text) > MAX_QUESTION_CHARS and where:
        text = lead + points + "。"
    if len(text) > MAX_QUESTION_CHARS:
        text = text[:MAX_QUESTION_CHARS - 1] + "…"
    return {
        "question": text[:MAX_QUESTION_CHARS],
        "topic": parent.get("topic"),
        "origin_topic": origin_of(parent),
        "question_kind": parent.get("question_kind") or "code",
        "ask_kind": parent.get("ask_kind") or "code",
        "code_refs": refs,
        "compare_evidence": parent.get("compare_evidence") or [],
        "context": parent.get("context") or {},
        "must_points": list(targets),
        "good_points": [],
        "red_flags": parent.get("red_flags") or [],
        "is_followup": True,
        "parent_turn": parent.get("turn_no"),
        "followup_targets": list(targets),
        "snippet": parent.get("snippet") or "",
    }

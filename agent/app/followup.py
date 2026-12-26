"""追问：只问上一次回答没讲到的得分点。

规则：
- 每个主题最多追问 2 次；
- 第一次追问：问上一次回答没讲到的得分点（最多 2 条）；
- 第二次追问：只问还没讲到、而且上一次追问没问过的得分点；没有这样的得分点就不追问；
- 同一主题连续两次回答都是“未掌握”（基本没答出来），不再追问，进入下一主题。

追问的得分点就是它问的那几条，所以题目和得分点一定对应。
代码题的追问由程序按得分点拼接；叙述题的追问把得分点改写成自然问句，
不逐字念得分点原文，也不在句子中间硬截断。
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List

from app.config import settings
from app.llm import LlmError, Usage, chat_json
from app.prompts import DATA_RULE, FOLLOWUP_REGULAR_SYSTEM, wrap
from app.question_gen import MAX_QUESTION_CHARS, origin_of, ref_label
from app.schema import SchemaError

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
    if not refs and parent.get("question_kind") == "regular":
        text = _regular_followup_text(parent, targets, followup_no)
    else:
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
        "ask_kind": parent.get("ask_kind") or parent.get("question_kind") or "code",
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


# 叙述题追问：把得分点改写成自然的问句，不逐字念得分点原文。
# 真实模式先让模型改写；模型失败或输出不合格时用下面的模板，追问本身不中断面试。
FOLLOWUP_TEMPLATES = [
    (("背景", "身份"), "你的学校、专业或实习背景是怎样的？"),
    (("技能", "技术"), "你掌握哪些和岗位相关的技术，能具体说说吗？"),
    (("项目",), "这个项目里你具体做了什么？"),
    (("负责", "部分"), "你在其中负责哪一块，是怎么做的？"),
    (("步骤", "实现", "做法"), "关键实现分哪几步，能展开讲讲吗？"),
    (("情境",), "当时具体是什么情况？"),
    (("行动",), "你当时是怎么做的？"),
    (("结果",), "最后结果如何？"),
    (("反思", "改进"), "事后有没有复盘，下次会怎么改进？"),
    (("原理", "概念"), "它的原理或核心概念是什么？"),
    (("场景", "适用"), "它适合用在什么场景？"),
    (("例子", "用法"), "能举一个你会怎么用的例子吗？"),
    (("顺序", "结构"), "回答按什么顺序展开，先讲什么后讲什么？"),
]


def _regular_followup_text(parent: Dict[str, Any], targets: List[str], followup_no: int) -> str:
    if not settings.use_mock:
        try:
            parsed = chat_json([
                {"role": "system", "content": FOLLOWUP_REGULAR_SYSTEM},
                {"role": "user", "content": "\n".join([
                    DATA_RULE,
                    wrap("QUESTION", parent.get("question") or ""),
                    wrap("MISSED", json.dumps(targets, ensure_ascii=False)),
                ])},
            ], Usage(), checker=_check_followup_text)
            return str(parsed["question"]).strip()
        except LlmError:
            pass
    return _rule_followup_text(targets, followup_no)


def _check_followup_text(payload: Dict[str, Any]) -> None:
    text = str(payload.get("question") or "").strip()
    if not 8 <= len(text) <= MAX_QUESTION_CHARS:
        raise SchemaError("追问文字长度不合格")


def _rule_followup_text(targets: List[str], followup_no: int) -> str:
    lead = "再追问一次：" if followup_no >= 2 else "追问一下："
    asks: List[str] = []
    for target in targets:
        text = str(target)
        for keys, ask in FOLLOWUP_TEMPLATES:
            if any(k in text for k in keys):
                if ask not in asks:
                    asks.append(ask)
                break
        else:
            core = re.sub(r"^(说明|讲清|提到|给出|能|能够|请)\s*", "", text.strip().rstrip("。.；;"))
            if core:
                asks.append("关于「" + core + "」，能再具体讲讲吗？")
    if not asks:
        asks = ["刚才的回答还不够具体，能再展开讲讲吗？"]
    text = lead + "".join(asks)
    # 超长时整条去掉一个问句，不在句子中间硬截断
    while len(text) > MAX_QUESTION_CHARS and len(asks) > 1:
        asks.pop()
        text = lead + "".join(asks)
    return text

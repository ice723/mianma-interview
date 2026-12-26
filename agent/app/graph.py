"""一场面试的状态图。

出题后 interrupt 暂停等回答；提交后再评分、决定追问或下一题。
同一场会暂停多次。interrupt 恢复时，当前节点会从头执行，
所以暂停前的写库必须按 session + 轮次做成幂等。

流程上限：一场默认最多 6 个主题、12 轮（含追问），可配置；到上限正常结束并生成报告。
"""

from __future__ import annotations

import logging
import sqlite3
from typing import Any, Dict, List, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.config import settings
from app.events import append_event
from app.followup import LOW_GRADES, build_followup, covered_points, decide_followup, missed_points
from app.index_build import build_index
from app.interview_logic import evaluate_answer
from app.java_api import emit_trace, notify_complete, notify_waiting
from app.question_gen import generate_main_question
from app.regular_interview import (
    dimension_scores,
    generate_regular_question,
    plan_regular_topics,
    skipped_evaluation,
)
from app.score import TOTAL_RULE, session_total
from app.topic_plan import pick_topics
from app.question_gen import rephrase_question

logger = logging.getLogger(__name__)

_GRAPH = None
_CONN = None


class InterviewState(TypedDict, total=False):
    thread_id: str
    session_id: int
    repo_root: str
    jd_text: str
    resume_text: str
    gaps: list
    weak_points: list
    files: list
    symbols: list
    snippets: dict
    topics: list
    topic_index: int
    followup_count: int
    asked_points: list
    topic_points: list
    topic_covered: list
    topic_must: list
    low_streak: int
    turn_no: int
    current_question: dict
    questions: list
    evaluations: list
    last_answer: str
    pending_followup: dict
    report: dict
    model_mode: str
    force_bad_cite: bool
    halt_reason: str
    interview_type: str
    difficulty: str
    max_topics: int
    max_turns: int
    use_repo: bool
    skipped: bool
    finish_early: bool


def _norm(text: Any) -> str:
    return "".join(str(text or "").split())


def _trace(state: InterviewState, node: str, title: str, detail: Any) -> None:
    append_event(state["thread_id"], "progress", {"node": node, "title": title, "detail": detail})
    emit_trace(state["thread_id"], state.get("session_id"), node, title, detail)


def _max_turns(state: InterviewState) -> int:
    try:
        value = int(state.get("max_turns") or 0)
    except (TypeError, ValueError):
        value = 0
    return value if value > 0 else settings.interview_max_turns


def _regular(state: InterviewState) -> bool:
    return bool(state.get("interview_type"))


def prepare(state: InterviewState) -> InterviewState:
    mode = settings.model_mode
    repo_root = str(state.get("repo_root") or "").strip()
    use_repo = bool(state.get("use_repo")) and bool(repo_root)
    if use_repo:
        index = build_index(__import__("pathlib").Path(repo_root))
    else:
        index = {"files": [], "symbols": [], "snippets": {}}
    new_state = {
        "files": index["files"],
        "symbols": index["symbols"],
        "snippets": index["snippets"],
        "model_mode": mode,
        "topic_index": 0,
        "followup_count": 0,
        "asked_points": [],
        "topic_points": [],
        "topic_covered": [],
        "topic_must": [],
        "low_streak": 0,
        "turn_no": 1,
        "questions": [],
        "evaluations": [],
        "pending_followup": {},
        "use_repo": use_repo,
        "skipped": False,
        "finish_early": False,
    }
    merged = {**state, **new_state}
    _trace(merged, "prepare", "装载面试材料，准备选题", {
        "fileCount": len(index["files"]),
        "symbolCount": len(index["symbols"]),
        "modelMode": mode,
        "useRepo": use_repo,
        "interviewType": state.get("interview_type") or "CODE",
    })
    return new_state


def plan(state: InterviewState) -> InterviewState:
    if _regular(state):
        topics = plan_regular_topics(
            str(state.get("interview_type") or "COMPREHENSIVE"),
            str(state.get("difficulty") or "INTERN"),
            int(state.get("max_topics") or settings.interview_max_topics),
            str(state.get("jd_text") or ""),
            str(state.get("resume_text") or ""),
            state.get("gaps") or [],
            state.get("weak_points") or [],
            state.get("symbols") or [],
            state.get("snippets") or {},
            bool(state.get("use_repo")),
        )
    else:
        topics = pick_topics(state.get("gaps") or [], state.get("weak_points") or [], state.get("symbols") or [],
                             snippets=state.get("snippets") or {})
    _trace(state, "plan", f"选出 {len(topics)} 个面试主题", {"topics": [t.get("topic") for t in topics]})
    return {"topics": topics, "topic_index": 0}


def ask(state: InterviewState) -> InterviewState:
    topics = state.get("topics") or []
    index = int(state.get("topic_index") or 0)
    turn_no = int(state.get("turn_no") or 1)
    followup = state.get("pending_followup") or {}
    previous = list(state.get("questions") or [])
    max_turns = _max_turns(state)
    if turn_no > max_turns:
        return {"halt_reason": f"已达到本场 {max_turns} 轮上限"}
    if followup.get("need_followup"):
        parent = state.get("current_question") or {}
        question = build_followup(parent, list(followup.get("targets") or []), int(state.get("followup_count") or 1))
        question["question_kind"] = parent.get("question_kind") or question.get("question_kind")
        question["stage"] = parent.get("stage")
        question["code_check"] = bool(parent.get("code_check") or parent.get("code_refs"))
        question["reference_answer"] = parent.get("reference_answer") or ""
    else:
        asked = {_norm(q.get("question")) for q in previous}
        question = None
        skipped = []
        while index < len(topics):
            if _regular(state):
                draft = generate_regular_question(
                    topics[index], state.get("files") or [], state.get("symbols") or [], state.get("snippets") or {},
                    str(state.get("jd_text") or ""), str(state.get("resume_text") or ""),
                    str(state.get("difficulty") or "INTERN"),
                )
            else:
                draft = generate_main_question(
                    topics[index], state.get("files") or [], state.get("symbols") or [], state.get("snippets") or {},
                    force_bad_first=bool(state.get("force_bad_cite")) and index == 0 and not previous,
                )
            if _norm(draft.get("question")) in asked:
                # 和已问过的题文字相同（常见于两个主题引用同一段代码）：换成本主题要求的问法，仍重复才跳过
                draft = {**draft, "question": rephrase_question(draft)}
            if _norm(draft.get("question")) not in asked:
                question = draft
                break
            skipped.append(topics[index].get("topic"))
            index += 1
        if question is None:
            # 剩下的主题出的题都和已问过的重复，正常结束，不再凑题
            return {"halt_reason": "没有新的主题可问", "topic_index": index, "skipped_topics": skipped}
    question["topic_index"] = index
    question["turn_no"] = turn_no
    extra_state = {"topic_index": index} if not question.get("is_followup") else {}
    # 恢复时节点会重跑：同一轮次只保留一份
    questions = [q for q in previous if q.get("turn_no") != turn_no]
    questions.append(_public_question_record(question))
    _trace(state, "ask", f"第 {turn_no} 轮出题", {
        "topic": question.get("topic"),
        "refs": question.get("code_refs"),
        "citeAttempts": question.get("cite_attempts"),
    })
    return {"current_question": question, "questions": questions, "pending_followup": {}, **extra_state}


def wait_answer(state: InterviewState) -> InterviewState:
    question = state.get("current_question") or {}
    turn_no = int(question.get("turn_no") or state.get("turn_no") or 1)
    public_payload = {
        "sessionId": state.get("session_id"),
        "threadId": state.get("thread_id"),
        "turnNo": turn_no,
        "status": "WAITING_ANSWER",
        "modelMode": state.get("model_mode"),
        "question": {
            "turnNo": turn_no,
            "topic": question.get("topic"),
            "questionText": question.get("question"),
            "codeRefs": question.get("code_refs"),
            "snippet": question.get("snippet"),
            "isFollowup": bool(question.get("is_followup")),
            "questionKind": question.get("question_kind") or ("code" if question.get("code_refs") else "regular"),
            "stage": question.get("stage") or "",
            # 得分点故意不放进暂停载荷，避免面试中途漏到前端
        },
        "rubric": {
            "must_points": question.get("must_points") or [],
            "good_points": question.get("good_points") or [],
            "red_flags": question.get("red_flags") or [],
            # 背景信息和得分点存在同一列，面试中只把背景发给前端
            "context": question.get("context") or {},
            "reference_answer": question.get("reference_answer") or "",
            "question_kind": question.get("question_kind") or "",
            "stage": question.get("stage") or "",
        },
    }
    try:
        notify_waiting(int(state["session_id"]), public_payload)
    except Exception as exc:  # noqa: BLE001
        logger.warning("通知 Java 暂停失败（测试环境可忽略）：%s", exc)
    _trace(state, "wait_answer", f"第 {turn_no} 轮已出题，等待回答", {"turnNo": turn_no})
    resumed = interrupt({
        "turnNo": turn_no,
        "questionText": question.get("question"),
        "codeRefs": question.get("code_refs"),
        "message": "请回答当前问题",
    })
    answer = ""
    got_turn = turn_no
    action = ""
    if isinstance(resumed, dict):
        answer = str(resumed.get("answerText") or resumed.get("answer") or "")
        got_turn = int(resumed.get("turnNo") or turn_no)
        action = str(resumed.get("action") or "")
    elif isinstance(resumed, str):
        answer = resumed
    if got_turn != turn_no:
        return {"halt_reason": f"轮次不匹配，期望 {turn_no} 收到 {got_turn}", "last_answer": answer}
    if action == "finish":
        return {"last_answer": answer or "（提前结束）", "halt_reason": "用户提前结束并生成报告",
                "finish_early": True, "skipped": False}
    if action == "skip":
        return {"last_answer": "（跳过本题）", "skipped": True, "finish_early": False}
    return {"last_answer": answer, "skipped": False, "finish_early": False}


def grade(state: InterviewState) -> InterviewState:
    if state.get("finish_early"):
        return {}
    if state.get("halt_reason") and not state.get("skipped"):
        return {}
    question = state.get("current_question") or {}
    answer = state.get("last_answer") or ""
    if state.get("skipped"):
        evaluation = skipped_evaluation(question)
    else:
        symbols = state.get("symbols") or []
        snippets = state.get("snippets") or {}
        code_check = bool(question.get("code_check") or question.get("code_refs") or question.get("question_kind") == "code")
        evaluation = evaluate_answer(question, answer, symbols if code_check else [], snippets if code_check else {},
                                     code_check=code_check)
        if not code_check:
            evaluation["incorrect_claims"] = []
            evaluation["unknown_identifiers"] = []
    evaluation["turn_no"] = question.get("turn_no")
    evaluation["is_followup"] = bool(question.get("is_followup"))
    evaluation["question_kind"] = question.get("question_kind") or ""
    evaluation["reference_answer"] = question.get("reference_answer") or ""
    evaluation["improvement"] = _improvement(question, evaluation)
    # 遗漏只记录这道题自己的得分点，报告和薄弱点里不会出现模型改写的说法
    evaluation["missed_rubric_points"] = missed_points(question, evaluation)
    if evaluation.get("status") == "SCORED":
        evaluation["missed_points"] = list(evaluation["missed_rubric_points"])
    evaluations = [e for e in (state.get("evaluations") or []) if e.get("turn_no") != evaluation["turn_no"]]
    evaluations.append(evaluation)
    followup_count = int(state.get("followup_count") or 0)
    asked_points = list(state.get("asked_points") or [])
    low = evaluation.get("status") == "SCORED" and evaluation.get("grade") in LOW_GRADES
    low_streak = int(state.get("low_streak") or 0) + 1 if low else 0
    # 主题得分点以主问题为准；追问只问其中还没讲到的点
    if question.get("is_followup"):
        topic_points = list(state.get("topic_points") or [])
    else:
        topic_points = list(question.get("must_points") or []) + list(question.get("good_points") or [])
        topic_must = list(question.get("must_points") or [])
    topic_covered = list(state.get("topic_covered") or []) if question.get("is_followup") else []
    if question.get("is_followup"):
        topic_must = list(state.get("topic_must") or [])
    decision = decide_followup(question, evaluation, followup_count, asked_points, low_streak,
                               topic_points, topic_covered, topic_must)
    topic_covered = topic_covered + covered_points(question, evaluation)
    update_topic = {"topic_points": topic_points, "topic_covered": topic_covered, "topic_must": topic_must}
    topic_index = int(state.get("topic_index") or 0)
    turn_no = int(question.get("turn_no") or state.get("turn_no") or 1)
    update: Dict[str, Any] = {
        "evaluations": evaluations,
        "turn_no": turn_no + 1,
        "last_answer": answer,
        **update_topic,
    }
    max_turns = _max_turns(state)
    if turn_no >= max_turns:
        decision = {"need_followup": False, "reason": f"已达到本场 {max_turns} 轮上限"}
        update["halt_reason"] = decision["reason"]
    # 剩余轮数要优先留给还没问的主题：轮数不够时不追问，保证代码对照题和 HR 题都能轮到
    remaining_topics = len(state.get("topics") or []) - topic_index - 1
    if decision.get("need_followup") and remaining_topics > 0 and max_turns - turn_no <= remaining_topics:
        decision = {"need_followup": False, "reason": "剩余轮数先留给还没问的主题"}
    if state.get("skipped"):
        decision = {"need_followup": False, "reason": "本题已跳过"}
    if decision.get("need_followup"):
        update["pending_followup"] = decision
        update["followup_count"] = followup_count + 1
        update["asked_points"] = asked_points + list(decision.get("targets") or [])
        update["low_streak"] = low_streak
    else:
        update["pending_followup"] = {}
        update["followup_count"] = 0
        update["asked_points"] = []
        update["low_streak"] = 0
        update["topic_index"] = topic_index + 1
    _trace(state, "grade", f"第 {question.get('turn_no')} 轮已评分", {
        "status": evaluation.get("status"),
        "score": evaluation.get("score"),
        "followup": decision.get("need_followup"),
        "reason": decision.get("reason"),
    })
    return update


def route_after_ask(state: InterviewState) -> str:
    # 出题时发现到了上限或剩下的主题都会重复，直接生成报告，不再等回答
    if state.get("halt_reason") and (state.get("current_question") or {}).get("turn_no") != state.get("turn_no"):
        return "report"
    return "wait_answer"


def route_after_grade(state: InterviewState) -> str:
    if state.get("halt_reason"):
        return "report"
    if (state.get("pending_followup") or {}).get("need_followup"):
        return "ask"
    if int(state.get("topic_index") or 0) < len(state.get("topics") or []):
        return "ask"
    return "report"


def _weak_topic_of(question: Dict[str, Any]) -> str:
    """薄弱点归属的主题。常规面试里插入的代码题归在项目深挖下，不归到技术主题。"""
    origin = question.get("origin_topic") or str(question.get("topic") or "").replace("复习：", "")
    topic = str(question.get("topic") or "")
    if question.get("question_kind") == "code" and topic.startswith("项目深挖"):
        return topic
    return origin


def weak_points_of(questions: List[Dict[str, Any]], evaluations: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """薄弱点 = 要求 + 具体没讲到的得分点 + 这一轮引用的代码位置，三者都取自同一轮。"""
    from app.followup import covered_points
    by_turn = {q.get("turn_no"): q for q in questions}
    weak: List[Dict[str, Any]] = []
    seen = set()
    # 同一主题后面的追问答出来的得分点，不再记为薄弱点
    covered_by_topic: Dict[str, List[str]] = {}
    for item in evaluations:
        question = by_turn.get(item.get("turn_no")) or {}
        origin = _weak_topic_of(question)
        covered_by_topic.setdefault(origin, []).extend(covered_points(question, item))
    for item in evaluations:
        question = by_turn.get(item.get("turn_no")) or {}
        origin = _weak_topic_of(question)
        refs = question.get("code_refs") or []
        for point in item.get("missed_rubric_points") or []:
            key = (origin, point)
            if key in seen or any(point == c or point in c or c in point for c in covered_by_topic.get(origin, [])):
                continue
            seen.add(key)
            ref = dict(refs[0]) if refs else {}
            ref["question_kind"] = question.get("question_kind") or "code"
            ref["requirement"] = origin
            if question.get("compare_evidence"):
                ref["compare_evidence"] = question.get("compare_evidence")
            weak.append({"topic": origin, "point_text": point, "code_ref": ref})
    return weak


def report(state: InterviewState) -> InterviewState:
    evaluations = state.get("evaluations") or []
    pairs = []
    incomplete = False
    for item in evaluations:
        if item.get("status") != "SCORED" or item.get("score") is None:
            incomplete = True
            continue
        pairs.append((float(item["score"]), bool(item.get("is_followup"))))
    total = None if incomplete and not pairs else session_total(pairs)
    if total is None:
        grade_text = "无法评分"
    else:
        from app.score import grade_of
        grade_text = grade_of(total)
    questions = state.get("questions") or []
    report_obj = {
        "modelMode": state.get("model_mode"),
        "totalScore": total,
        "grade": grade_text,
        "totalRule": TOTAL_RULE,
        "incomplete": incomplete,
        "questions": questions,
        "evaluations": evaluations,
        "weakPoints": weak_points_of(questions, evaluations),
        "haltReason": state.get("halt_reason"),
        "limits": {"maxTopics": state.get("max_topics") or settings.interview_max_topics,
                   "maxTurns": _max_turns(state)},
        "dimensions": dimension_scores(questions, evaluations),
        "interviewType": state.get("interview_type") or "",
        "difficulty": state.get("difficulty") or "",
        "useRepo": bool(state.get("use_repo")),
        "mockNotice": "",
    }
    _trace(state, "report", "生成复盘报告", {"totalScore": total, "grade": grade_text})
    try:
        notify_complete(int(state["session_id"]), {
            "sessionId": state.get("session_id"),
            "threadId": state.get("thread_id"),
            "report": report_obj,
            "modelMode": state.get("model_mode"),
        })
    except Exception as exc:  # noqa: BLE001
        logger.warning("通知 Java 完成失败（测试环境可忽略）：%s", exc)
    append_event(state["thread_id"], "done", {"status": "FINISHED"})
    return {"report": report_obj}


def _public_question_record(question: Dict[str, Any]) -> Dict[str, Any]:
    # checkpoint 里保留得分点，供复盘；前端接口由 Java 过滤
    return {
        "turn_no": question.get("turn_no"),
        "topic": question.get("topic"),
        "origin_topic": question.get("origin_topic"),
        "question_kind": question.get("question_kind"),
        "ask_kind": question.get("ask_kind"),
        "question": question.get("question"),
        "code_refs": question.get("code_refs"),
        "compare_evidence": question.get("compare_evidence"),
        "context": question.get("context") or {},
        "snippet": question.get("snippet"),
        "is_followup": question.get("is_followup"),
        "must_points": question.get("must_points"),
        "good_points": question.get("good_points"),
        "red_flags": question.get("red_flags"),
        "cite_attempts": question.get("cite_attempts"),
        "rule_question": question.get("rule_question"),
        "reference_answer": question.get("reference_answer") or "",
        "stage": question.get("stage") or "",
        "code_check": bool(question.get("code_check") or question.get("code_refs")),
    }


def _improvement(question: Dict[str, Any], evaluation: Dict[str, Any]) -> str:
    missed = evaluation.get("missed_points") or evaluation.get("missed_rubric_points") or []
    reference = str(question.get("reference_answer") or "").strip()
    if missed:
        text = "建议补上：" + "；".join(str(x) for x in missed[:3])
        if reference:
            text += "。参考：" + reference
        return text[:400]
    if reference:
        return "回答已覆盖主要得分点。参考：" + reference[:300]
    return str(evaluation.get("comment") or "可以再把关键步骤讲具体一些。")


def build_graph():
    global _GRAPH, _CONN
    if _GRAPH is not None:
        return _GRAPH
    from pathlib import Path
    Path(settings.checkpoint_path).parent.mkdir(parents=True, exist_ok=True)
    _CONN = sqlite3.connect(settings.checkpoint_path, check_same_thread=False)
    saver = SqliteSaver(_CONN)
    graph = StateGraph(InterviewState)
    graph.add_node("prepare", prepare)
    graph.add_node("plan", plan)
    graph.add_node("ask", ask)
    graph.add_node("wait_answer", wait_answer)
    graph.add_node("grade", grade)
    graph.add_node("report", report)
    graph.add_edge(START, "prepare")
    graph.add_edge("prepare", "plan")
    graph.add_edge("plan", "ask")
    graph.add_conditional_edges("ask", route_after_ask, {"wait_answer": "wait_answer", "report": "report"})
    graph.add_edge("wait_answer", "grade")
    graph.add_conditional_edges("grade", route_after_grade, {"ask": "ask", "report": "report"})
    graph.add_edge("report", END)
    _GRAPH = graph.compile(checkpointer=saver)
    return _GRAPH


def reset_graph_for_tests() -> None:
    """测试里切换临时 checkpoint 文件后，丢掉已编译的图，模拟进程重启。"""
    global _GRAPH, _CONN
    _GRAPH = None
    if _CONN is not None:
        _CONN.close()
        _CONN = None

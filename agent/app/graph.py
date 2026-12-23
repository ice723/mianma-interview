"""一场面试的状态图。

出题后 interrupt 暂停等回答；提交后再评分、决定追问或下一题。
同一场会暂停多次。interrupt 恢复时，当前节点会从头执行，
所以暂停前的写库必须按 session + 轮次做成幂等。
"""

from __future__ import annotations

import logging
import sqlite3
from typing import Any, Dict, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.config import settings
from app.events import append_event
from app.index_build import build_index
from app.interview_logic import decide_followup, evaluate_answer, generate_question, pick_topics
from app.java_api import emit_trace, notify_complete, notify_waiting
from app.score import TOTAL_RULE, session_total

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


def _trace(state: InterviewState, node: str, title: str, detail: Any) -> None:
    append_event(state["thread_id"], "progress", {"node": node, "title": title, "detail": detail})
    emit_trace(state["thread_id"], state.get("session_id"), node, title, detail)


def prepare(state: InterviewState) -> InterviewState:
    mode = settings.model_mode
    index = build_index(__import__("pathlib").Path(state["repo_root"]))
    new_state = {
        "files": index["files"],
        "symbols": index["symbols"],
        "snippets": index["snippets"],
        "model_mode": mode,
        "topic_index": 0,
        "followup_count": 0,
        "turn_no": 1,
        "questions": [],
        "evaluations": [],
        "pending_followup": {},
    }
    merged = {**state, **new_state}
    _trace(merged, "prepare", "装载仓库索引，准备选题", {
        "fileCount": len(index["files"]),
        "symbolCount": len(index["symbols"]),
        "modelMode": mode,
    })
    return new_state


def plan(state: InterviewState) -> InterviewState:
    topics = pick_topics(state.get("gaps") or [], state.get("weak_points") or [], state.get("symbols") or [])
    _trace(state, "plan", f"选出 {len(topics)} 个面试主题", {"topics": [t.get("topic") for t in topics]})
    return {"topics": topics, "topic_index": 0}


def ask(state: InterviewState) -> InterviewState:
    topics = state.get("topics") or []
    index = int(state.get("topic_index") or 0)
    followup = state.get("pending_followup") or {}
    if followup.get("need_followup"):
        topic = topics[index] if index < len(topics) else {"topic": "追问", "code_ref": (state.get("current_question") or {}).get("code_refs", [{}])[0]}
        parent = state.get("current_question") or {}
        question = generate_question(
            topic, state.get("files") or [], state.get("symbols") or [], state.get("snippets") or {},
            followup_of=parent, last_answer=state.get("last_answer") or "",
            force_bad_first=bool(state.get("force_bad_cite")),
        )
        question["is_followup"] = True
        question["parent_turn"] = parent.get("turn_no")
        if followup.get("question") and not question.get("cite_fallback"):
            # 模型写出的追问仍沿用已校验过的代码引用。
            # 如果出题走了规则兜底，得分点是规则题的，换成模型追问会让题目和得分点对不上，评分会偏低。
            question["question"] = followup["question"]
    else:
        if index >= len(topics):
            return {"halt_reason": "没有更多主题"}
        topic = topics[index]
        question = generate_question(
            topic, state.get("files") or [], state.get("symbols") or [], state.get("snippets") or {},
            force_bad_first=bool(state.get("force_bad_cite")) and index == 0 and not state.get("questions"),
        )
        question["is_followup"] = False
    question["turn_no"] = int(state.get("turn_no") or 1)
    questions = list(state.get("questions") or [])
    # 恢复时节点会重跑：同一轮次只保留一份
    questions = [q for q in questions if q.get("turn_no") != question["turn_no"]]
    questions.append(_public_question_record(question))
    _trace(state, "ask", f"第 {question['turn_no']} 轮出题", {
        "topic": question.get("topic"),
        "refs": question.get("code_refs"),
        "citeAttempts": question.get("cite_attempts"),
    })
    return {"current_question": question, "questions": questions, "pending_followup": {}}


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
            # 得分点故意不放进暂停载荷，避免面试中途漏到前端
        },
        "rubric": {
            "must_points": question.get("must_points") or [],
            "good_points": question.get("good_points") or [],
            "red_flags": question.get("red_flags") or [],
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
    if isinstance(resumed, dict):
        answer = str(resumed.get("answerText") or resumed.get("answer") or "")
        got_turn = int(resumed.get("turnNo") or turn_no)
    elif isinstance(resumed, str):
        answer = resumed
    if got_turn != turn_no:
        return {"halt_reason": f"轮次不匹配，期望 {turn_no} 收到 {got_turn}", "last_answer": answer}
    return {"last_answer": answer}


def grade(state: InterviewState) -> InterviewState:
    if state.get("halt_reason"):
        return {}
    question = state.get("current_question") or {}
    answer = state.get("last_answer") or ""
    evaluation = evaluate_answer(question, answer, state.get("symbols") or [], state.get("snippets") or {})
    evaluation["turn_no"] = question.get("turn_no")
    evaluation["is_followup"] = bool(question.get("is_followup"))
    evaluations = [e for e in (state.get("evaluations") or []) if e.get("turn_no") != evaluation["turn_no"]]
    evaluations.append(evaluation)
    followup_count = int(state.get("followup_count") or 0)
    decision = decide_followup(question, answer, followup_count, evaluation)
    topic_index = int(state.get("topic_index") or 0)
    next_turn = int(state.get("turn_no") or 1) + 1
    update: Dict[str, Any] = {
        "evaluations": evaluations,
        "turn_no": next_turn,
        "last_answer": answer,
    }
    if decision.get("need_followup") and followup_count < 2:
        update["pending_followup"] = decision
        update["followup_count"] = followup_count + 1
    else:
        update["pending_followup"] = {}
        update["followup_count"] = 0
        update["topic_index"] = topic_index + 1
    _trace(state, "grade", f"第 {question.get('turn_no')} 轮已评分", {
        "status": evaluation.get("status"),
        "score": evaluation.get("score"),
        "followup": decision.get("need_followup"),
    })
    return update


def route_after_grade(state: InterviewState) -> str:
    if state.get("halt_reason"):
        return "report"
    if (state.get("pending_followup") or {}).get("need_followup"):
        return "ask"
    if int(state.get("topic_index") or 0) < len(state.get("topics") or []):
        return "ask"
    return "report"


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
    if incomplete and total is None:
        grade_text = "无法评分"
    elif total is None:
        grade_text = "无法评分"
    else:
        from app.score import grade_of
        grade_text = grade_of(total)
    weak = []
    questions = {q.get("turn_no"): q for q in (state.get("questions") or [])}
    for item in evaluations:
        question = questions.get(item.get("turn_no")) or {}
        for point in item.get("missed_points") or []:
            ref = dict((question.get("code_refs") or [{}])[0] or {})
            ref["question_kind"] = question.get("question_kind") or "code"
            ref["requirement"] = question.get("origin_topic") or question.get("topic")
            if question.get("compare_evidence"):
                ref["compare_evidence"] = question.get("compare_evidence")
            weak.append({
                "topic": question.get("origin_topic") or question.get("topic"),
                "point_text": point,
                "code_ref": ref,
            })
    report_obj = {
        "modelMode": state.get("model_mode"),
        "totalScore": total,
        "grade": grade_text,
        "totalRule": TOTAL_RULE,
        "incomplete": incomplete,
        "questions": state.get("questions") or [],
        "evaluations": evaluations,
        "weakPoints": weak,
        "haltReason": state.get("halt_reason"),
        "mockNotice": "当前为 mock 模式，题目、对照和评分由规则生成，不是真实模型结果。"
        if state.get("model_mode") == "mock" else "",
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
        "question": question.get("question"),
        "code_refs": question.get("code_refs"),
        "compare_evidence": question.get("compare_evidence"),
        "snippet": question.get("snippet"),
        "is_followup": question.get("is_followup"),
        "must_points": question.get("must_points"),
        "good_points": question.get("good_points"),
        "red_flags": question.get("red_flags"),
        "cite_attempts": question.get("cite_attempts"),
    }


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
    graph.add_edge("ask", "wait_answer")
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

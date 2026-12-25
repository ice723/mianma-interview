"""启动、恢复与查询一场面试。同一 thread 同时只跑一条执行路径。"""

from __future__ import annotations

import logging
import threading
from typing import Any, Dict

from langgraph.types import Command

from app.config import settings
from app.events import append_event, load_meta, save_meta
from app.graph import build_graph
from app.llm import FAILURE_MESSAGES, classify_failure

logger = logging.getLogger(__name__)
_locks: dict[str, threading.Lock] = {}
_guard = threading.Lock()


def _lock_for(thread_id: str) -> threading.Lock:
    with _guard:
        if thread_id not in _locks:
            _locks[thread_id] = threading.Lock()
        return _locks[thread_id]


def start_interview(payload: Dict[str, Any]) -> None:
    thread_id = payload["threadId"]
    existed = load_meta(thread_id) or {}
    if existed.get("status") in {"RUNNING", "WAITING_ANSWER", "FINISHED"}:
        logger.info("面试 %s 已存在，跳过重复启动", thread_id)
        return
    save_meta(thread_id, {**payload, "status": "RUNNING"})
    thread = threading.Thread(target=_execute, args=(thread_id, payload, None), daemon=True)
    thread.start()


def resume_interview(thread_id: str, answer: Dict[str, Any]) -> None:
    meta = load_meta(thread_id) or {"threadId": thread_id}
    if meta.get("status") == "FINISHED":
        logger.info("面试 %s 已结束，忽略恢复", thread_id)
        return
    save_meta(thread_id, {**meta, "status": "RUNNING"})
    thread = threading.Thread(target=_execute, args=(thread_id, None, answer), daemon=True)
    thread.start()


def snapshot(thread_id: str) -> Dict[str, Any]:
    graph = build_graph()
    config = {"configurable": {"thread_id": thread_id}}
    state = graph.get_state(config)
    values = dict(state.values or {})
    interrupts = []
    for task in state.tasks or []:
        for item in getattr(task, "interrupts", []) or []:
            interrupts.append(getattr(item, "value", item))
    status = "UNKNOWN"
    meta = load_meta(thread_id) or {}
    if values.get("report"):
        status = "FINISHED"
    elif interrupts:
        status = "WAITING_ANSWER"
    elif values:
        status = meta.get("status") or "RUNNING"
    # 快照给 Java 时去掉 snippets 和得分点，避免体积过大、也避免误传到前端
    safe_values = {
        "turn_no": values.get("turn_no"),
        "topic_index": values.get("topic_index"),
        "model_mode": values.get("model_mode"),
        "report": values.get("report"),
        "halt_reason": values.get("halt_reason"),
    }
    result = {
        "threadId": thread_id,
        "status": status,
        "values": safe_values,
        "interrupts": interrupts,
        "modelMode": "mock" if settings.use_mock else "openai",
        "meta": {"status": meta.get("status"), "sessionId": meta.get("sessionId")},
    }
    if meta.get("status") == "FAILED":
        kind = meta.get("error_kind") if meta.get("error_kind") in FAILURE_MESSAGES else "UNKNOWN"
        result["failure"] = {"kind": kind, "message": FAILURE_MESSAGES[kind]}
    return result


def _execute(thread_id: str, payload: Dict[str, Any] | None, resume: Dict[str, Any] | None) -> None:
    lock = _lock_for(thread_id)
    if not lock.acquire(blocking=False):
        logger.warning("面试 %s 已在执行，忽略重复请求", thread_id)
        return
    try:
        graph = build_graph()
        config = {"configurable": {"thread_id": thread_id}}
        if resume is not None:
            graph.invoke(Command(resume=resume), config)
        else:
            init = {
                "thread_id": thread_id,
                "session_id": payload["sessionId"],
                "repo_root": payload.get("repoRoot") or "",
                "jd_text": payload.get("jdText") or "",
                "resume_text": payload.get("resumeText") or "",
                "gaps": payload.get("gaps") or [],
                "weak_points": payload.get("weakPoints") or [],
                "force_bad_cite": bool(payload.get("forceBadCite")),
                "interview_type": payload.get("interviewType") or "",
                "difficulty": payload.get("difficulty") or "INTERN",
                "max_topics": payload.get("maxTopics") or 0,
                "max_turns": payload.get("maxTurns") or 0,
                "use_repo": bool(payload.get("useRepo")),
            }
            graph.invoke(init, config)
        snap = snapshot(thread_id)
        if snap["status"] == "WAITING_ANSWER":
            save_meta(thread_id, {**(load_meta(thread_id) or {}), "status": "WAITING_ANSWER"})
            append_event(thread_id, "paused", {"status": "WAITING_ANSWER", "interrupts": snap["interrupts"]})
            return
        save_meta(thread_id, {**(load_meta(thread_id) or {}), "status": snap["status"]})
    except Exception as exc:  # noqa: BLE001
        logger.exception("面试运行失败 %s", thread_id)
        meta = load_meta(thread_id) or {}
        kind = classify_failure(exc)
        # 只记原因分类和固定的中文说明，不把异常原文（可能含上游返回内容）交给页面
        save_meta(thread_id, {**meta, "status": "FAILED", "error_kind": kind,
                              "error": FAILURE_MESSAGES[kind], "error_type": type(exc).__name__})
        append_event(thread_id, "error", {"error_kind": kind, "error_type": type(exc).__name__})
    finally:
        lock.release()

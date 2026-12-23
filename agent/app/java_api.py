"""回调 Java 单体。只带内部令牌和 trace id。"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)
_trace_id = ""


def set_trace_id(trace_id: str) -> None:
    global _trace_id
    _trace_id = trace_id or ""


def _headers() -> Dict[str, str]:
    headers = {"X-Internal-Token": settings.internal_token, "Content-Type": "application/json"}
    if _trace_id:
        headers["X-Trace-Id"] = _trace_id
    return headers


def post(path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    url = settings.java_base_url.rstrip("/") + path
    resp = httpx.post(url, headers=_headers(), json=payload, timeout=20)
    resp.raise_for_status()
    return resp.json()


def get(path: str) -> Dict[str, Any]:
    url = settings.java_base_url.rstrip("/") + path
    resp = httpx.get(url, headers=_headers(), timeout=20)
    resp.raise_for_status()
    return resp.json()


def emit_trace(run_id: str, session_id: Optional[int], node: str, title: str, detail: Any) -> None:
    try:
        post("/internal/runs/trace", {
            "runId": run_id,
            "sessionId": session_id,
            "nodeName": node,
            "title": title,
            "detail": detail,
            "traceId": _trace_id,
        })
    except Exception as exc:  # noqa: BLE001
        logger.warning("回写轨迹失败：%s", exc)


def notify_waiting(session_id: int, payload: Dict[str, Any]) -> None:
    post(f"/internal/sessions/{session_id}/waiting", payload)


def notify_complete(session_id: int, payload: Dict[str, Any]) -> None:
    post(f"/internal/sessions/{session_id}/complete", payload)

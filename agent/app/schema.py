"""模型结构化输出的字段校验。缺字段就视为失败，交给调用方重试。"""

from __future__ import annotations

from typing import Any, Callable, Dict, Iterable


class SchemaError(ValueError):
    pass


def require_keys(payload: Dict[str, Any], keys: Iterable[str]) -> None:
    missing = [key for key in keys if key not in payload or payload.get(key) is None]
    if missing:
        raise SchemaError("结构化输出缺少字段：" + "、".join(missing))


def require_list(payload: Dict[str, Any], key: str) -> None:
    if not isinstance(payload.get(key), list):
        raise SchemaError(key + " 必须是列表")


def check_question(payload: Dict[str, Any]) -> None:
    # 代码引用由程序按选题结果决定，模型不需要返回 code_refs
    require_keys(payload, ("question", "must_points"))
    require_list(payload, "must_points")
    if not str(payload.get("question") or "").strip():
        raise SchemaError("question 不能为空")


def check_evaluation(payload: Dict[str, Any]) -> None:
    require_keys(payload, ("covered_points", "missed_points", "incorrect_claims"))
    require_list(payload, "covered_points")
    require_list(payload, "missed_points")
    require_list(payload, "incorrect_claims")


def check_followup(payload: Dict[str, Any]) -> None:
    require_keys(payload, ("need_followup",))


def check_gap(payload: Dict[str, Any]) -> None:
    require_keys(payload, ("resume_hit", "code_hit", "status"))
    if payload.get("status") not in {"COVERED", "CODE_ONLY", "RESUME_ONLY", "MISSING"}:
        raise SchemaError("status 不在允许范围内")


def check_jd(payload: Dict[str, Any]) -> None:
    require_keys(payload, ("requirements",))
    require_list(payload, "requirements")


def check_resume_profile(payload: Dict[str, Any]) -> None:
    require_keys(payload, ("skills", "projects"))
    require_list(payload, "skills")
    require_list(payload, "projects")


def check_resume_match(payload: Dict[str, Any]) -> None:
    require_keys(payload, ("items",))
    require_list(payload, "items")


Checker = Callable[[Dict[str, Any]], None]

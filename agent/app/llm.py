"""模型调用。OpenAI 兼容接口、JSON 容错解析；mock 模式由调用方自己走规则，不进这里。"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Dict, List, Optional

import httpx

from app.config import settings
from app.schema import Checker, SchemaError

logger = logging.getLogger(__name__)


class LlmError(RuntimeError):
    pass


# 失败原因分类，页面按它显示中文提示。只看异常类型和我们自己写的错误文字，不把上游返回的内容带到页面。
FAILURE_MESSAGES = {
    "BALANCE": "大模型账户余额不足，本场面试已停止。充值后可以重新开始一场面试。",
    "AUTH": "大模型 API Key 无效或没有权限，本场面试已停止。请检查服务端的模型配置后重新开始。",
    "TIMEOUT": "调用大模型超时，本场面试已停止。请稍后重新开始一场面试。",
    "RATE_LIMIT": "大模型服务限流（请求过于频繁），本场面试已停止。请稍后重新开始一场面试。",
    "BAD_OUTPUT": "大模型多次返回的内容不合格（格式不对、内容为空或被截断），本场面试已停止。请重新开始一场面试。",
    "UNAVAILABLE": "大模型服务暂时不可用或连接失败，本场面试已停止。请稍后重新开始一场面试。",
    "UNKNOWN": "面试过程中出现错误，本场面试已停止。请稍后重新开始一场面试。",
}


def _chain(exc: BaseException):
    seen = set()
    current = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        yield current
        current = current.__cause__ or current.__context__


def classify_failure(exc: BaseException) -> str:
    """把面试失败的异常归到 FAILURE_MESSAGES 里的一种原因。"""
    chain = list(_chain(exc))
    text = " ".join(str(e) for e in chain)
    if any(isinstance(e, httpx.TimeoutException) for e in chain) or "timed out" in text.lower() or "timeout" in text.lower():
        return "TIMEOUT"
    if "HTTP 402" in text:
        return "BALANCE"
    if "HTTP 401" in text or "HTTP 403" in text:
        return "AUTH"
    if "HTTP 429" in text:
        return "RATE_LIMIT"
    if any(k in text for k in ("合法 JSON", "空内容", "被截断", "缺少字段", "必须是列表", "不能为空", "结构化输出")):
        return "BAD_OUTPUT"
    if any(isinstance(e, httpx.TransportError) for e in chain) or "HTTP 5" in text or "暂时不可用" in text \
            or re.search(r"HTTP 4\d\d", text):
        return "UNAVAILABLE"
    if any(isinstance(e, LlmError) for e in chain):
        return "UNAVAILABLE"
    return "UNKNOWN"


class LlmFatalError(LlmError):
    """重试也不会成功的错误，例如余额不足（402）或 Key 无效（401），直接失败。"""
    pass


def is_deepseek(api_base: str) -> bool:
    return "deepseek.com" in (api_base or "").lower()


def thinking_style(api_base: str, configured: str = "auto") -> str:
    """返回 deepseek 或 siliconflow。显式配置优先，auto 时按域名判断。"""
    style = (configured or "auto").strip().lower()
    if style in {"deepseek", "siliconflow"}:
        return style
    return "deepseek" if is_deepseek(api_base) else "siliconflow"




def extract_json(text: str) -> Optional[Dict[str, Any]]:
    if not text:
        return None
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:]
        cleaned = cleaned.strip()
    try:
        value = json.loads(cleaned)
        return value if isinstance(value, dict) else None
    except ValueError:
        pass
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            value = json.loads(cleaned[start : end + 1])
            return value if isinstance(value, dict) else None
        except ValueError:
            return None
    return None


class Usage:
    def __init__(self) -> None:
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.calls = 0

    def add(self, prompt: int, completion: int) -> None:
        self.prompt_tokens += prompt
        self.completion_tokens += completion
        self.calls += 1

    @property
    def total(self) -> int:
        return self.prompt_tokens + self.completion_tokens


def chat_json(messages: List[Dict[str, str]], usage: Usage,
              checker: Optional[Checker] = None) -> Dict[str, Any]:
    """真实模型 JSON 调用。JSON 不合法或字段校验失败时有限重试。"""
    if settings.use_mock:
        raise LlmError("当前是 mock 模式，不应调用真实模型")
    payload = {
        "model": settings.llm_model,
        "temperature": settings.llm_temperature,
        "messages": messages,
        "response_format": {"type": "json_object"},
    }
    if thinking_style(settings.llm_api_base, settings.llm_thinking_style) == "deepseek":
        # DeepSeek 默认开启思考模式，按官方文档用 thinking.type 关闭
        payload["thinking"] = {"type": "enabled" if settings.llm_enable_thinking else "disabled"}
    elif not settings.llm_enable_thinking:
        # 硅基流动的写法
        payload["enable_thinking"] = False
    if settings.llm_max_tokens > 0:
        payload["max_tokens"] = settings.llm_max_tokens
    headers = {"Authorization": f"Bearer {settings.llm_api_key}", "Content-Type": "application/json"}
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            resp = httpx.post(
                settings.llm_api_base.rstrip("/") + "/chat/completions",
                headers=headers,
                json=payload,
                timeout=settings.llm_timeout_seconds,
            )
            if resp.status_code in {401, 402, 403}:
                raise LlmFatalError(f"模型调用被拒绝 HTTP {resp.status_code}（Key 无效、余额不足或无权限），不再重试")
            if resp.status_code in {429} or resp.status_code >= 500:
                raise LlmError(f"模型暂时不可用 HTTP {resp.status_code}")
            if resp.status_code >= 400:
                raise LlmError(f"模型调用失败 HTTP {resp.status_code}: {resp.text[:300]}")
            data = resp.json()
            usage_obj = data.get("usage") or {}
            usage.add(int(usage_obj.get("prompt_tokens") or 0), int(usage_obj.get("completion_tokens") or 0))
            choice = data["choices"][0]
            if choice.get("finish_reason") == "length":
                raise LlmError("模型输出达到 max_tokens 被截断")
            content = choice["message"].get("content")
            if not content or not str(content).strip():
                raise LlmError("模型返回了空内容")
            parsed = extract_json(content)
            if parsed is None:
                raise LlmError("模型没有返回合法 JSON")
            if checker is not None:
                try:
                    checker(parsed)
                except SchemaError as exc:
                    raise LlmError(str(exc)) from exc
            return parsed
        except LlmFatalError:
            raise
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            logger.warning("模型调用失败，准备重试：%s", exc)
            time.sleep(min(2 ** attempt, 4))
    raise LlmError(str(last_error))

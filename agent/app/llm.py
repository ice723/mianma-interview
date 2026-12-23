"""模型调用。OpenAI 兼容接口、JSON 容错解析；mock 模式由调用方自己走规则，不进这里。"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Dict, List, Optional

import httpx

from app.config import settings
from app.schema import Checker, SchemaError

logger = logging.getLogger(__name__)


class LlmError(RuntimeError):
    pass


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

"""不同平台的思考模式参数、max_tokens、余额不足不重试、超时按配置。全部用假响应，不访问真实接口。"""

import httpx

from app import config
from app.llm import LlmError, Usage, chat_json

OK = '{"covered_points":[],"missed_points":[],"incorrect_claims":[]}'


class _Resp:
    def __init__(self, content=OK, status=200):
        self.status_code = status
        self._content = content
        self.text = content

    def json(self):
        return {"choices": [{"message": {"content": self._content}}], "usage": {}}


def _setup(monkeypatch, base):
    monkeypatch.setattr(config.settings, "llm_mode", "openai")
    monkeypatch.setattr(config.settings, "llm_api_key", "test-key")
    monkeypatch.setattr(config.settings, "llm_api_base", base)
    monkeypatch.setattr(config.settings, "llm_enable_thinking", False)
    # 不受本机 .env 里 LLM_THINKING_STYLE 的影响，按域名自动判断
    monkeypatch.setattr(config.settings, "llm_thinking_style", "auto")
    monkeypatch.setattr("app.llm.time.sleep", lambda *_: None)


def _capture(monkeypatch, responses):
    seen = []

    def fake_post(url, **kwargs):
        seen.append({"url": url, **kwargs})
        item = responses[min(len(seen) - 1, len(responses) - 1)]
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr("app.llm.httpx.post", fake_post)
    return seen


def test_deepseek_disables_thinking_with_official_parameter(monkeypatch):
    _setup(monkeypatch, "https://api.deepseek.com")
    seen = _capture(monkeypatch, [_Resp()])
    chat_json([{"role": "user", "content": "x"}], Usage())
    body = seen[0]["json"]
    assert seen[0]["url"] == "https://api.deepseek.com/chat/completions"
    assert body["thinking"] == {"type": "disabled"}
    assert "enable_thinking" not in body
    assert body["max_tokens"] > 0


def test_siliconflow_keeps_enable_thinking(monkeypatch):
    _setup(monkeypatch, "https://api.siliconflow.cn/v1")
    seen = _capture(monkeypatch, [_Resp()])
    chat_json([{"role": "user", "content": "x"}], Usage())
    body = seen[0]["json"]
    assert body["enable_thinking"] is False
    assert "thinking" not in body


def test_insufficient_balance_402_is_not_retried(monkeypatch):
    _setup(monkeypatch, "https://api.deepseek.com")
    seen = _capture(monkeypatch, [_Resp("Insufficient Balance", 402)])
    try:
        chat_json([{"role": "user", "content": "x"}], Usage())
        assert False
    except LlmError as exc:
        assert "402" in str(exc)
    assert len(seen) == 1


def test_empty_content_is_retried_then_fails(monkeypatch):
    _setup(monkeypatch, "https://api.deepseek.com")
    seen = _capture(monkeypatch, [_Resp("")])
    try:
        chat_json([{"role": "user", "content": "x"}], Usage())
        assert False
    except LlmError as exc:
        assert "空内容" in str(exc)
    assert len(seen) == 3


def test_timeout_is_retried_then_fails(monkeypatch):
    _setup(monkeypatch, "https://api.deepseek.com")
    seen = _capture(monkeypatch, [httpx.ReadTimeout("timeout")])
    try:
        chat_json([{"role": "user", "content": "x"}], Usage())
        assert False
    except LlmError:
        pass
    assert len(seen) == 3
    assert seen[0]["timeout"] == 90


def test_explicit_thinking_style_overrides_proxy_url(monkeypatch):
    _setup(monkeypatch, "http://127.0.0.1:18091/v1")
    monkeypatch.setattr(config.settings, "llm_thinking_style", "deepseek")
    calls = _capture(monkeypatch, [_Resp()])
    chat_json([{"role": "user", "content": "hi"}], Usage())
    body = calls[0]["json"]
    assert body["thinking"] == {"type": "disabled"}
    assert "enable_thinking" not in body

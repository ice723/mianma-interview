"""结构化输出缺字段时要重试，不能把半截 JSON 交给后续流程。"""

from app import config
from app.llm import LlmError, Usage, chat_json
from app.schema import SchemaError, check_evaluation


class _Resp:
    def __init__(self, content: str):
        self.status_code = 200
        self._content = content
        self.text = content

    def json(self):
        return {"choices": [{"message": {"content": self._content}}], "usage": {}}


def test_schema_rejects_missing_evaluation_fields():
    try:
        check_evaluation({"covered_points": []})
        assert False
    except SchemaError as exc:
        assert "缺少字段" in str(exc)


def test_chat_json_retries_until_schema_passes(monkeypatch):
    monkeypatch.setattr(config.settings, "llm_mode", "openai")
    monkeypatch.setattr(config.settings, "llm_api_key", "test-key")
    monkeypatch.setattr(config.settings, "llm_api_base", "http://example.invalid/v1")
    monkeypatch.setattr(config.settings, "llm_model", "demo")
    calls = {"n": 0}

    def fake_post(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return _Resp('{"covered_points":["a"]}')
        return _Resp('{"covered_points":["a"],"missed_points":[],"incorrect_claims":[]}')

    monkeypatch.setattr("app.llm.httpx.post", fake_post)
    monkeypatch.setattr("app.llm.time.sleep", lambda *_: None)
    parsed = chat_json([{"role": "user", "content": "x"}], Usage(), checker=check_evaluation)
    assert parsed["missed_points"] == []
    assert calls["n"] == 2


def test_chat_json_fails_after_retries(monkeypatch):
    monkeypatch.setattr(config.settings, "llm_mode", "openai")
    monkeypatch.setattr(config.settings, "llm_api_key", "test-key")
    monkeypatch.setattr("app.llm.httpx.post", lambda *a, **k: _Resp('{"covered_points":[]}'))
    monkeypatch.setattr("app.llm.time.sleep", lambda *_: None)
    try:
        chat_json([{"role": "user", "content": "x"}], Usage(), checker=check_evaluation)
        assert False
    except LlmError as exc:
        assert "缺少字段" in str(exc)

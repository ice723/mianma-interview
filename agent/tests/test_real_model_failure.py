"""真实模型模式下，模型调用失败不能悄悄退回规则（mock 风格）结果。"""

import pytest

from app import config
from app import gap as gap_mod
from app import interview_logic
from app.llm import LlmError


def _boom(*args, **kwargs):
    raise LlmError("模型暂时不可用 HTTP 429")


def test_split_jd_does_not_fall_back_to_rules(monkeypatch):
    monkeypatch.setattr(config.settings, "llm_mode", "openai")
    monkeypatch.setattr(config.settings, "llm_api_key", "k")
    monkeypatch.setattr(gap_mod, "chat_json", _boom)
    with pytest.raises(LlmError):
        gap_mod.split_jd("1. 熟悉 Java\n2. 了解 Redis\n3. 了解 Kafka")


def test_gap_does_not_fall_back_to_rules(monkeypatch):
    monkeypatch.setattr(config.settings, "llm_mode", "openai")
    monkeypatch.setattr(config.settings, "llm_api_key", "k")
    monkeypatch.setattr(gap_mod, "chat_json", _boom)
    with pytest.raises(LlmError):
        gap_mod.analyze_gaps([{"text": "了解 Redis", "category": "技能"}], "简历", [], [], {})


def test_question_does_not_fall_back_to_rules(monkeypatch):
    monkeypatch.setattr(config.settings, "llm_mode", "openai")
    monkeypatch.setattr(config.settings, "llm_api_key", "k")
    monkeypatch.setattr(interview_logic, "chat_json", _boom)
    topic = {"topic": "了解 Redis", "origin_topic": "了解 Redis", "question_kind": "code",
             "code_ref": {"file": "a.py", "start": 1, "end": 5, "symbol": "f"}}
    files = [{"file_path": "a.py", "line_count": 10}]
    symbols = [{"file_path": "a.py", "symbol_kind": "方法", "symbol_name": "f", "start_line": 1, "end_line": 5}]
    with pytest.raises(LlmError):
        interview_logic.generate_question(topic, files, symbols, {"a.py": "def f():\n    pass\n"})

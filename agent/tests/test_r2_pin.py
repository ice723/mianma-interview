"""模型出题引用了主题以外的代码时，题目和引用要回到程序选好的代码；背景不同但题目相同算重复。"""
from app import interview_logic
from app.config import settings
from app import graph as _graph


def _norm(text):
    return getattr(_graph, "_norm", lambda t: "".join(str(t or "").split()))(text)
from tests.r2_helpers import load_repo


def _symbol(symbols, name):
    s = next(x for x in symbols if x["symbol_name"] == name)
    return {"file": s["file_path"], "start": s["start_line"], "end": s["end_line"], "symbol": s["symbol_name"],
            "owner": s.get("owner") or "", "kind": s.get("symbol_kind") or ""}


def _setup(monkeypatch, model_ref, text):
    monkeypatch.setattr(settings, "llm_mode", "openai")
    monkeypatch.setattr(settings, "llm_api_key", "fake", raising=False)

    def fake_draft(topic, snippets, followup_of, last_answer, hint, force_bad):
        return {"question": text, "topic": topic.get("topic"), "code_refs": [dict(model_ref)],
                "must_points": ["说明职责"], "good_points": [], "red_flags": []}
    monkeypatch.setattr(interview_logic, "_draft_question", fake_draft)


def test_model_refs_to_other_class_are_replaced(monkeypatch):
    index = load_repo()
    symbols, snippets = index["symbols"], index["snippets"]
    chosen = _symbol(symbols, "doFilterInternal")
    other = _symbol(symbols, "stream")
    _setup(monkeypatch, other, "请结合引用代码说明它负责什么，一次调用经过哪些步骤？")
    topic = {"topic": "了解 Redis 缓存", "origin_topic": "了解 Redis 缓存", "code_ref": chosen, "question_kind": "code"}
    q = interview_logic.generate_question(topic, index["files"], symbols, snippets)
    assert q["code_refs"][0]["symbol"] == "doFilterInternal"
    assert "doFilterInternal" in q["question"]


def test_model_refs_to_startup_class_are_replaced(monkeypatch):
    index = load_repo()
    symbols, snippets = index["symbols"], index["snippets"]
    chosen = _symbol(symbols, "stream")
    startup = _symbol(symbols, "ZhiqiApplication")
    _setup(monkeypatch, startup, "请讲解 ZhiqiApplication 负责什么？")
    topic = {"topic": "熟悉 Spring Boot", "origin_topic": "熟悉 Spring Boot", "code_ref": chosen, "question_kind": "code"}
    q = interview_logic.generate_question(topic, index["files"], symbols, snippets)
    assert q["code_refs"][0]["symbol"] == "stream"


def test_model_refs_in_same_class_are_kept(monkeypatch):
    index = load_repo()
    symbols, snippets = index["symbols"], index["snippets"]
    chosen = _symbol(symbols, "stream")
    _setup(monkeypatch, chosen, "请结合 stream 说明问答接口如何返回流式结果？")
    topic = {"topic": "熟悉 Spring Boot", "origin_topic": "熟悉 Spring Boot", "code_ref": chosen, "question_kind": "code"}
    q = interview_logic.generate_question(topic, index["files"], symbols, snippets)
    assert "流式结果" in q["question"]
    assert not q.get("cite_replaced")


def test_followup_has_no_context_prefix(monkeypatch):
    index = load_repo()
    symbols, snippets = index["symbols"], index["snippets"]
    chosen = _symbol(symbols, "stream")
    _setup(monkeypatch, chosen, "刚才的回答比较笼统，请结合 stream 说明关键步骤？")
    topic = {"topic": "熟悉 Spring Boot", "origin_topic": "熟悉 Spring Boot", "code_ref": chosen, "question_kind": "code"}
    parent = {"question": "主问题", "code_refs": [chosen]}
    q = interview_logic.generate_question(topic, index["files"], symbols, snippets, followup_of=parent)
    assert not q["question"].startswith("【")


def test_same_question_with_different_context_is_duplicate():
    a = "【JD 要求「了解 Redis」】请讲解 doFilterInternal。"
    b = "【JD 要求「了解 Kafka」｜简历：无】请讲解 doFilterInternal。"
    assert _norm(a) == _norm(b)

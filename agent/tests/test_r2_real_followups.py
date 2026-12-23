"""第二轮真实模型面试（会话 39）暴露的问题的回归测试。"""
import json

from app import interview_logic
from app.config import settings
from app import graph as _graph


def _similar_to_previous_followup(text, previous):
    fn = getattr(_graph, "_similar_to_previous_followup", None)
    return fn(text, previous) if fn else False
from app.interview_logic import pick_topics
from tests.r2_helpers import load_repo


def _ref(symbols, name, owner=None):
    s = next(x for x in symbols if x["symbol_name"] == name and (owner is None or (x.get("owner") or "") == owner))
    return {"file": s["file_path"], "start": s["start_line"], "end": s["end_line"], "symbol": s["symbol_name"],
            "owner": s.get("owner") or "", "kind": s.get("symbol_kind") or ""}


def _gaps(symbols):
    spring = "熟悉 Java 和 Spring Boot，能独立开发 REST 接口"
    return [
        {"requirement": spring, "status": "COVERED",
         "code_evidence": [_ref(symbols, "stream", "ChatController"), _ref(symbols, "login", "AuthController")], "compare_evidence": []},
        {"requirement": "熟悉 MySQL，了解索引优化", "status": "COVERED",
         "code_evidence": [_ref(symbols, "onMessage", "IngestConsumer")], "compare_evidence": []},
    ]


def test_review_matches_gap_when_requirement_wording_differs():
    index = load_repo()
    symbols = index["symbols"]
    weak = {"topic": "熟悉 Java、Spring Boot，能独立开发 REST 接口", "point_text": "指出 ZhiqiApplication 的职责",
            "status": "待复习", "code_ref": _ref(symbols, "ZhiqiApplication")}
    topics = pick_topics(_gaps(symbols), [weak], symbols, snippets=index["snippets"])
    review = [t for t in topics if t["topic"].startswith("复习：")]
    assert review and review[0]["code_ref"].get("symbol") == "stream"
    # 同一条要求换了措辞，不再作为新主题重复出现
    assert len([t for t in topics if "Spring Boot" in t["topic"]]) == 1


def test_tiny_accessor_is_not_topic_code():
    index = load_repo()
    symbols = index["symbols"]
    gaps = [{"requirement": "熟悉 Java、Spring Boot，能独立开发 REST 接口", "status": "COVERED",
             "code_evidence": [_ref(symbols, "set", "TraceContext"), _ref(symbols, "stream", "ChatController")],
             "compare_evidence": []}]
    topics = pick_topics(gaps, [], symbols, snippets=index["snippets"])
    assert topics[0]["code_ref"].get("symbol") == "stream"


def _fake(monkeypatch, text, ref):
    monkeypatch.setattr(settings, "llm_mode", "openai")
    monkeypatch.setattr(settings, "llm_api_key", "fake", raising=False)

    def fake_draft(topic, snippets, followup_of, last_answer, hint, force_bad):
        return {"question": text, "topic": topic.get("topic"), "code_refs": [dict(ref)] if ref else [],
                "must_points": [], "good_points": [], "red_flags": []}
    monkeypatch.setattr(interview_logic, "_draft_question", fake_draft)


def test_design_question_is_replaced_so_rubric_matches(monkeypatch):
    index = load_repo()
    symbols = index["symbols"]
    chosen = _ref(symbols, "doFilterInternal", "ApiAuthFilter")
    _fake(monkeypatch, "在 ApiAuthFilter.doFilterInternal 中，如果要把这里的限流改成基于 Redis 的方案，你会怎么设计 key？", chosen)
    topic = {"topic": "了解 Redis 缓存", "origin_topic": "了解 Redis 缓存", "code_ref": chosen, "question_kind": "code"}
    q = interview_logic.generate_question(topic, index["files"], symbols, index["snippets"])
    assert q.get("text_replaced")
    assert "怎么设计" not in q["question"]


def test_question_about_cited_code_is_kept(monkeypatch):
    index = load_repo()
    symbols = index["symbols"]
    chosen = _ref(symbols, "stream", "ChatController")
    _fake(monkeypatch, "请结合 ChatController.stream 说明问答接口如何返回流式结果？", chosen)
    topic = {"topic": "熟悉 Spring Boot", "origin_topic": "熟悉 Spring Boot", "code_ref": chosen, "question_kind": "code"}
    q = interview_logic.generate_question(topic, index["files"], symbols, index["snippets"])
    assert not q.get("text_replaced")
    assert "流式结果" in q["question"]


def test_followup_not_naming_cited_code_is_replaced(monkeypatch):
    index = load_repo()
    symbols = index["symbols"]
    chosen = _ref(symbols, "rabbitListenerContainerFactory")
    _fake(monkeypatch, "请直接说明：Kafka 这项经历具体做在哪里、做到什么程度？", chosen)
    topic = {"topic": "了解 Kafka", "origin_topic": "了解 Kafka", "code_ref": chosen, "question_kind": "missing_impl",
             "compare_evidence": [chosen]}
    parent = {"question": "主问题", "code_refs": [chosen], "question_kind": "code"}
    q = interview_logic.generate_question(topic, index["files"], symbols, index["snippets"], followup_of=parent)
    assert q.get("text_replaced")
    assert "rabbitListenerContainerFactory" in q["question"]


def test_near_duplicate_followup_is_detected():
    a = "你刚才没有回答 set 方法本身。请直接说明：TraceContext.java 第 13-15 行 set 方法的签名和参数类型是什么？方法体里对 traceId 具体做了什么？"
    b = "你刚才的回答没有提到 TraceContext.java 第 13-15 行的 set 方法本身。请具体说明：set 方法的签名和参数是什么？方法体里对 traceId 做了哪些操作？"
    assert _similar_to_previous_followup(a, [{"question": b, "is_followup": True}])
    c = "换个角度：如果 stream 收到异常输入，会发生什么？"
    assert not _similar_to_previous_followup(c, [{"question": b, "is_followup": True}])

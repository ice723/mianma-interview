"""收尾阶段的回归：题目和得分点同源、题目长度、追问规则、轮数上限、对比题、薄弱点一致。"""
import json
from pathlib import Path

import pytest
from langgraph.types import Command

from app import config, graph as graph_mod
from app import question_gen
from app.followup import build_followup, decide_followup
from app.gap import analyze_gaps
from app.question_gen import alignment_problem, generate_main_question
from app.topic_plan import pick_topics
from tests.r2_helpers import load_repo

JD = ["熟悉 Java、Spring Boot，能独立开发 REST 接口", "熟悉 MySQL，了解索引优化", "了解 RabbitMQ 消息队列",
      "了解 Redis 缓存", "了解 RAG 检索增强生成，向量检索", "了解 Kafka", "熟悉 Python、FastAPI"]
RESUME = "使用 Spring Boot 开发登录和问答接口，MySQL 存储知识库和文档信息，RabbitMQ 异步处理文档解析，使用向量检索实现 RAG 问答。"


def _repo_topics(monkeypatch, limit=10):
    monkeypatch.setattr(config.settings, "llm_mode", "mock")
    idx = load_repo()
    gaps = analyze_gaps([{"text": t, "category": "技能"} for t in JD], RESUME, idx["files"], idx["symbols"],
                        idx["snippets"], idx["aux_texts"])
    return idx, gaps, pick_topics(gaps, [], idx["symbols"], snippets=idx["snippets"], limit=limit)


def _ref(symbols, name):
    s = next(x for x in symbols if x["symbol_name"] == name)
    return {"file": s["file_path"], "start": s["start_line"], "end": s["end_line"], "symbol": s["symbol_name"],
            "owner": s.get("owner") or "", "kind": s.get("symbol_kind") or ""}


def _model(monkeypatch, outputs):
    """真实模型分支，但 chat_json 依次返回给定的输出。"""
    monkeypatch.setattr(config.settings, "llm_mode", "openai")
    monkeypatch.setattr(config.settings, "llm_api_key", "fake", raising=False)
    calls = []

    def fake(messages, usage, checker=None):
        calls.append(messages)
        return dict(outputs[min(len(calls) - 1, len(outputs) - 1)])
    monkeypatch.setattr(question_gen, "chat_json", fake)
    return calls


# ---------- 出题 ----------

def test_rule_questions_are_short_and_aligned(monkeypatch):
    idx, gaps, topics = _repo_topics(monkeypatch)
    for t in topics:
        q = generate_main_question(t, idx["files"], idx["symbols"], idx["snippets"])
        assert len(q["question"]) <= 120, q["question"]
        assert not q["question"].startswith("【")
        assert 2 <= len(q["must_points"]) <= 3
        ref = (q["code_refs"] or [{}])[0]
        assert alignment_problem(q["ask_kind"], q["question"], q["must_points"], ref, q["origin_topic"]) == ""
        assert q["context"]["requirement"] == t["origin_topic"]


def test_model_question_about_experience_with_code_rubric_is_retried(monkeypatch):
    idx = load_repo()
    chosen = _ref(idx["symbols"], "onMessage")
    calls = _model(monkeypatch, [
        {"question": "你简历里提到用 MySQL 存储知识库。请说明你对 kb_document 做过哪些索引设计或优化？",
         "must_points": ["说明 onMessage 的职责", "讲清 onMessage 的主要步骤"], "code_refs": [chosen]},
        {"question": "请结合 IngestConsumer.onMessage，说明消费入库任务时先做什么、失败时怎么处理？",
         "must_points": ["说明 onMessage 如何取出任务并校验", "说明 onMessage 失败时怎么处理"], "code_refs": []},
    ])
    topic = {"topic": "熟悉 MySQL，了解索引优化", "origin_topic": "熟悉 MySQL，了解索引优化", "code_ref": chosen,
             "question_kind": "code"}
    q = generate_main_question(topic, idx["files"], idx["symbols"], idx["snippets"])
    assert len(calls) == 2
    assert "索引设计" not in q["question"]
    assert q["must_points"][0] == "说明 onMessage 如何取出任务并校验"
    assert q["code_refs"][0]["symbol"] == "onMessage"


def test_model_design_question_and_other_refs_do_not_survive(monkeypatch):
    idx = load_repo()
    chosen = _ref(idx["symbols"], "doFilterInternal")
    other = _ref(idx["symbols"], "stream")
    _model(monkeypatch, [
        {"question": "在 doFilterInternal 中，如果要把限流改成 Redis 方案，你会怎么设计 key？",
         "must_points": ["说明 doFilterInternal 的职责", "讲清 doFilterInternal 的主要步骤"], "code_refs": [other]},
    ])
    topic = {"topic": "了解 Redis 缓存", "origin_topic": "了解 Redis 缓存", "code_ref": chosen, "question_kind": "code"}
    q = generate_main_question(topic, idx["files"], idx["symbols"], idx["snippets"])
    assert q["code_refs"][0]["symbol"] == "doFilterInternal"
    assert "怎么设计" not in q["question"]
    assert q.get("rule_question")
    assert len(q["rejected_reasons"]) == 3


def test_rubric_unrelated_to_question_is_rejected():
    ref = {"file": "a.java", "symbol": "onMessage", "owner": "IngestConsumer"}
    problem = alignment_problem("code", "请结合 onMessage 说明索引优化的效果如何验证？", ["说明登录接口的参数"], ref, "MySQL")
    assert problem


def test_long_model_question_is_rejected_then_rule_question_used(monkeypatch):
    idx = load_repo()
    chosen = _ref(idx["symbols"], "stream")
    _model(monkeypatch, [{"question": "请结合 stream 说明" + "细节" * 80, "must_points": ["说明 stream 的职责", "讲清 stream 的步骤"]}])
    topic = {"topic": "Spring Boot", "origin_topic": "Spring Boot", "code_ref": chosen, "question_kind": "code"}
    q = generate_main_question(topic, idx["files"], idx["symbols"], idx["snippets"])
    assert len(q["question"]) <= 120
    assert q.get("rule_question")


def test_model_failure_is_not_hidden(monkeypatch):
    from app.llm import LlmError
    idx = load_repo()
    monkeypatch.setattr(config.settings, "llm_mode", "openai")
    monkeypatch.setattr(config.settings, "llm_api_key", "fake", raising=False)

    def boom(*a, **k):
        raise LlmError("HTTP 429")
    monkeypatch.setattr(question_gen, "chat_json", boom)
    topic = {"topic": "Spring Boot", "origin_topic": "Spring Boot", "code_ref": _ref(idx["symbols"], "stream"),
             "question_kind": "code"}
    with pytest.raises(LlmError):
        generate_main_question(topic, idx["files"], idx["symbols"], idx["snippets"])


def test_kafka_asks_concept_and_comparison_not_rabbit_code(monkeypatch):
    idx, gaps, topics = _repo_topics(monkeypatch)
    t = [x for x in topics if "Kafka" in x["origin_topic"]][0]
    q = generate_main_question(t, idx["files"], idx["symbols"], idx["snippets"])
    assert q["ask_kind"] == "compare"
    assert "核心概念" in q["question"] and "区别" in q["question"]
    assert any("概念" in p for p in q["must_points"])
    assert any("区别" in p for p in q["must_points"])
    assert not any("步骤" in p for p in q["must_points"])


def test_model_compare_question_with_code_flow_rubric_is_rejected(monkeypatch):
    idx, gaps, topics = _repo_topics(monkeypatch)
    t = [x for x in topics if "Kafka" in x["origin_topic"]][0]
    _model(monkeypatch, [{"question": "请说明 Kafka 这项经历做在哪里？",
                          "must_points": ["说明 rabbitListenerContainerFactory 的职责", "讲清主要步骤"]}])
    q = generate_main_question(t, idx["files"], idx["symbols"], idx["snippets"])
    assert q.get("rule_question")
    assert any("区别" in p for p in q["must_points"])


# ---------- 追问 ----------

def _q(must, good=()):
    return {"question": "请结合 stream 说明", "must_points": list(must), "good_points": list(good),
            "code_refs": [{"file": "a.java", "start": 1, "end": 9, "symbol": "stream", "owner": "ChatController"}],
            "turn_no": 1, "topic": "Spring"}


def _ev(covered, grade="薄弱"):
    return {"status": "SCORED", "covered_points": covered, "missed_points": [], "grade": grade}


def test_followup_targets_missed_points_only():
    q = _q(["说明 stream 的职责", "讲清 stream 的主要步骤", "说明 stream 失败时怎么处理"])
    d = decide_followup(q, _ev(["说明 stream 的职责"], "基本掌握"), 0, [], 0)
    assert d["need_followup"]
    assert d["targets"] == ["讲清 stream 的主要步骤", "说明 stream 失败时怎么处理"]
    fu = build_followup(q, d["targets"], 1)
    assert fu["must_points"] == d["targets"]
    assert all(t in fu["question"] for t in d["targets"])
    assert len(fu["question"]) <= 120


def test_second_followup_changes_point_or_stops():
    q = _q(["说明 stream 的职责", "讲清 stream 的主要步骤"])
    asked = ["讲清 stream 的主要步骤"]
    # 上一次追问问的点仍然没讲到，没有新的得分点，不再追问
    d = decide_followup(q, _ev(["说明 stream 的职责"], "基本掌握"), 1, asked, 0)
    assert not d["need_followup"]
    # 追问只答到薄弱，并且漏了另一个没问过的点，第二次追问换到这个点
    d2 = decide_followup(q, _ev(["讲清 stream 的主要步骤"], "薄弱"), 1, asked, 0)
    assert d2["targets"] == ["说明 stream 的职责"]
    fu2 = build_followup(q, d2["targets"], 2)
    assert fu2["question"].startswith("再追问一次")


def test_no_followup_when_all_points_covered_or_limit_reached():
    q = _q(["说明 stream 的职责"])
    assert not decide_followup(q, _ev(["说明 stream 的职责"], "掌握"), 0, [], 0)["need_followup"]
    assert not decide_followup(q, _ev([], "未掌握"), 2, [], 0)["need_followup"]
    assert not decide_followup(q, _ev([], "未掌握"), 1, [], 2)["need_followup"]


# ---------- 整场流程（mock） ----------

def _mini_repo(root: Path) -> None:
    src = root / "src"
    src.mkdir(parents=True)
    (src / "Demo.java").write_text(
        "public class DemoService {\n"
        "    public String ingest(String name) {\n        if (name == null) {\n            return \"\";\n        }\n        return name;\n    }\n"
        "    public String query(String key) {\n        String v = key;\n        return v == null ? \"\" : v;\n    }\n}\n",
        encoding="utf-8")


def _run(tmp_path, monkeypatch, gaps, answer, max_turns=None):
    repo = tmp_path / "repo"
    _mini_repo(repo)
    monkeypatch.setattr(config.settings, "checkpoint_path", str(tmp_path / "ckpt.sqlite"))
    monkeypatch.setattr(config.settings, "event_path", str(tmp_path / "events.sqlite"))
    monkeypatch.setattr(config.settings, "llm_mode", "mock")
    if max_turns:
        monkeypatch.setattr(config.settings, "interview_max_turns", max_turns)
    monkeypatch.setattr(graph_mod, "notify_waiting", lambda *a, **k: None)
    monkeypatch.setattr(graph_mod, "notify_complete", lambda *a, **k: None)
    monkeypatch.setattr(graph_mod, "emit_trace", lambda *a, **k: None)
    graph_mod.reset_graph_for_tests()
    g = graph_mod.build_graph()
    cfg = {"configurable": {"thread_id": "t" + tmp_path.name}}
    g.invoke({"thread_id": "t" + tmp_path.name, "session_id": 1, "repo_root": str(repo), "jd_text": "x",
              "resume_text": "y", "gaps": gaps, "weak_points": []}, cfg)
    for _ in range(40):
        st = g.get_state(cfg)
        if st.values.get("report"):
            break
        turn = st.values["current_question"]["turn_no"]
        g.invoke(Command(resume={"turnNo": turn, "answerText": answer}), cfg)
    return g.get_state(cfg).values


GAPS = [
    {"requirement": "熟悉 Java", "status": "COVERED",
     "code_evidence": [{"file": "src/Demo.java", "start": 2, "end": 7, "symbol": "ingest", "kind": "方法"}]},
    {"requirement": "了解查询", "status": "COVERED",
     "code_evidence": [{"file": "src/Demo.java", "start": 8, "end": 11, "symbol": "query", "kind": "方法"}]},
]


def test_two_low_answers_move_to_next_topic(tmp_path, monkeypatch):
    values = _run(tmp_path, monkeypatch, GAPS, "不知道")
    report = values["report"]
    qs = report["questions"]
    assert len(qs) == 4, [q["question"] for q in qs]
    assert [bool(q["is_followup"]) for q in qs] == [False, True, False, True]
    assert len({q["question"] for q in qs if not q["is_followup"]}) == 2


def test_turn_limit_ends_session_normally(tmp_path, monkeypatch):
    values = _run(tmp_path, monkeypatch, GAPS, "不知道", max_turns=3)
    report = values["report"]
    assert len(report["questions"]) == 3
    assert "上限" in (report["haltReason"] or "")


def test_weak_points_keep_requirement_point_and_code_together(tmp_path, monkeypatch):
    values = _run(tmp_path, monkeypatch, GAPS, "不知道")
    report = values["report"]
    by_turn_topic = {}
    for q in report["questions"]:
        by_turn_topic.setdefault(q["origin_topic"], set()).add((q["code_refs"] or [{}])[0].get("symbol"))
    assert report["weakPoints"]
    for w in report["weakPoints"]:
        assert w["code_ref"]["requirement"] == w["topic"]
        assert w["code_ref"].get("symbol") in by_turn_topic[w["topic"]]
        assert "说明你会怎么处理" not in w["point_text"]


def test_second_followup_uses_topic_point_not_asked_before():
    main = _q(["说明 stream 的职责", "讲清 stream 的主要步骤", "说明 stream 失败时怎么处理"])
    topic_points = main["must_points"]
    d1 = decide_followup(main, _ev([], "薄弱"), 0, [], 0, topic_points, [])
    assert d1["targets"] == ["说明 stream 的职责", "讲清 stream 的主要步骤"]
    fu1 = build_followup(main, d1["targets"], 1)
    # 第一次追问只答到薄弱，主题里还有第三点没讲到，第二次追问换到第三点
    d2 = decide_followup(fu1, _ev([d1["targets"][0]], "薄弱"), 1, d1["targets"], 0, topic_points, [], topic_points)
    assert d2["need_followup"] and d2["targets"] == ["说明 stream 失败时怎么处理"]
    # 第一次追问已经答到掌握，不再追问
    assert not decide_followup(fu1, _ev(d1["targets"], "掌握"), 1, d1["targets"], 0, topic_points, [], topic_points)["need_followup"]
    fu2 = build_followup(fu1, d2["targets"], 2)
    assert fu2["question"] != fu1["question"] and "失败时怎么处理" in fu2["question"]
    # 第一次追问没答出它问的点，没有新的得分点可问时不再追问
    d3 = decide_followup(fu1, _ev(["说明 stream 失败时怎么处理"], "薄弱"), 1, d1["targets"], 0,
                         topic_points, ["说明 stream 失败时怎么处理"])
    assert not d3["need_followup"]


def test_rabbitmq_topic_uses_rabbit_code_not_document_list(monkeypatch):
    idx, gaps, topics = _repo_topics(monkeypatch)
    t = [x for x in topics if "RabbitMQ" in x["origin_topic"]][0]
    ref = t["code_ref"]
    text = idx["snippets"][ref["file"]].lower()
    assert "rabbit" in text or "rabbit" in ref["file"].lower(), ref
    assert ref["symbol"] != "list"


def test_redis_topic_still_uses_rate_limit_filter(monkeypatch):
    idx, gaps, topics = _repo_topics(monkeypatch)
    t = [x for x in topics if "Redis" in x["origin_topic"]][0]
    assert t["code_ref"]["symbol"] == "doFilterInternal"


def test_long_method_is_fully_given_to_scoring_model(monkeypatch):
    from app import interview_logic
    idx = load_repo()
    seen = {}

    def fake(messages, usage, checker=None):
        seen["user"] = messages[-1]["content"]
        return {"covered_points": [], "missed_points": [], "incorrect_claims": []}
    monkeypatch.setattr(config.settings, "llm_mode", "openai")
    monkeypatch.setattr(config.settings, "llm_api_key", "fake", raising=False)
    monkeypatch.setattr(interview_logic, "chat_json", fake)
    s = next(x for x in idx["symbols"] if x["symbol_name"] == "stream" and x.get("owner") == "ChatController")
    ref = {"file": s["file_path"], "start": s["start_line"], "end": s["end_line"], "symbol": "stream", "owner": "ChatController"}
    q = {"question": "stream 负责什么？", "code_refs": [ref], "must_points": ["说明 stream 的职责"], "good_points": [],
         "question_kind": "code"}
    interview_logic.evaluate_answer(q, "stream 返回 SseEmitter。", idx["symbols"], idx["snippets"])
    assert "completeWithError" in seen["user"]


def test_kafka_concept_words_are_not_unknown_identifiers():
    from app.identifiers import check_identifiers
    unknown = check_identifiers("Kafka 的 Topic 分成多个 Partition，Consumer Group 按 offset 消费。", [])["unknown"]
    assert unknown == [], unknown
    assert "KafkaProducerService" in check_identifiers("调用 KafkaProducerService 发送", [])["unknown"]


def test_rabbitmq_topic_avoids_document_list_when_consumer_used_by_review(monkeypatch):
    """复习主题先用了 IngestConsumer.onMessage 时，RabbitMQ 主题不能退到同文件里只列文档的 DocumentController.list。"""
    idx, gaps, _ = _repo_topics(monkeypatch)
    on_message = _ref(idx["symbols"], "onMessage")
    weak = [{"topic": "熟悉 MySQL，了解索引优化", "point_text": "讲清 onMessage 的关键步骤", "code_ref": on_message}]
    topics = pick_topics(gaps, weak, idx["symbols"], snippets=idx["snippets"], limit=10)
    t = [x for x in topics if "RabbitMQ" in x["origin_topic"]][0]
    assert t["code_ref"]["symbol"] != "list", t["code_ref"]
    assert t["code_ref"]["symbol"] == "onMessage", t["code_ref"]


def test_python_topic_does_not_pick_lifespan(monkeypatch):
    """FastAPI 的 lifespan 只在启动时建目录，Python 主题应选有业务逻辑的方法。"""
    idx, gaps, topics = _repo_topics(monkeypatch)
    picked = [x for x in topics if "Python" in x["origin_topic"]]
    if picked:
        assert picked[0]["code_ref"].get("symbol") != "lifespan"
    from app.topic_plan import is_flow_suitable
    life = [s for s in idx["symbols"] if s["symbol_name"] == "lifespan"]
    if life:
        assert not is_flow_suitable(_ref(idx["symbols"], "lifespan"), idx["symbols"], idx["snippets"])


def test_two_topics_on_same_code_do_not_drop_the_second(tmp_path, monkeypatch):
    """两个主题引用同一段代码、规则题文字相同时，第二个主题改用本主题要求的问法，不能被当成重复题跳过。"""
    same = [
        {"requirement": "熟悉 Java", "status": "COVERED",
         "code_evidence": [{"file": "src/Demo.java", "start": 2, "end": 7, "symbol": "ingest", "kind": "方法"}]},
        {"requirement": "了解消息处理", "status": "COVERED",
         "code_evidence": [{"file": "src/Demo.java", "start": 2, "end": 7, "symbol": "ingest", "kind": "方法"}]},
    ]
    values = _run(tmp_path, monkeypatch, same, "不知道")
    mains = [q for q in values["report"]["questions"] if not q["is_followup"]]
    assert len(mains) == 2, [q["question"] for q in mains]
    assert mains[0]["question"] != mains[1]["question"]
    assert "消息处理" in mains[1]["question"]
    assert len(mains[1]["question"]) <= 120

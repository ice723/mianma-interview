"""选题回归：不拿启动类出流程题；复习只占一部分；不重复凑题；同一场不重复同一题。"""
from app import config
from app.gap import analyze_gaps
from app.interview_logic import generate_question, pick_topics
from tests.r2_helpers import load_repo

JD = ["熟悉 Java、Spring Boot，能独立开发 REST 接口", "熟悉 MySQL，了解索引优化", "了解 RabbitMQ 消息队列",
      "了解 Redis 缓存", "了解 RAG 检索增强生成，向量检索", "了解 Kafka", "熟悉 Python、FastAPI"]
RESUME = "使用 Spring Boot 开发登录和问答接口，MySQL 存储知识库和文档信息，RabbitMQ 异步处理文档解析，使用向量检索实现 RAG 问答。"


def _setup(monkeypatch):
    monkeypatch.setattr(config.settings, "llm_mode", "mock")
    idx = load_repo()
    gaps = analyze_gaps([{"text": t, "category": "技能"} for t in JD], RESUME, idx["files"], idx["symbols"],
                        idx["snippets"], idx["aux_texts"])
    return idx, gaps


def _refs(topics):
    return [t.get("code_ref") or {} for t in topics]


def test_first_session_covers_requirements_without_startup_class(monkeypatch):
    idx, gaps = _setup(monkeypatch)
    topics = pick_topics(gaps, [], idx["symbols"], snippets=idx["snippets"])
    assert len(topics) == len(JD)
    assert len({t["origin_topic"] for t in topics}) == len(topics)
    for ref in _refs(topics):
        assert "ZhiqiApplication" not in (ref.get("file") or ""), topics
    for t in topics:
        q = generate_question(t, idx["files"], idx["symbols"], idx["snippets"])
        assert "ZhiqiApplication" not in q["question"], q["question"]
        assert t["origin_topic"] in q["question"] or t["origin_topic"][:6] in q["question"], q["question"]


def test_review_topics_take_only_part_and_do_not_repeat_class(monkeypatch):
    idx, gaps = _setup(monkeypatch)
    spring = "熟悉 Java、Spring Boot，能独立开发 REST 接口"
    old = {"file": "backend/src/main/java/cn/zhiqi/ZhiqiApplication.java", "start": 15, "end": 24,
           "symbol": "ZhiqiApplication", "owner": "", "question_kind": "code", "requirement": spring}
    weaks = [{"topic": spring, "point_text": p, "status": "待复习", "code_ref": old}
             for p in ["说明 ZhiqiApplication 的职责", "结合引用行号讲清主要步骤", "指出 ZhiqiApplication 的职责",
                       "结合引用代码说明关键步骤", "说明对比代码的职责"]]
    topics = pick_topics(gaps, weaks, idx["symbols"], snippets=idx["snippets"])
    reviews = [t for t in topics if t["topic"].startswith("复习")]
    assert len(reviews) <= 2, topics
    others = [t for t in topics if not t["topic"].startswith("复习")]
    assert len(others) >= 3, topics
    for ref in _refs(topics):
        assert "ZhiqiApplication" not in (ref.get("file") or ""), topics
    assert len({t["origin_topic"] for t in topics}) == len(topics)


def test_no_padding_when_few_requirements(monkeypatch):
    idx, gaps = _setup(monkeypatch)
    topics = pick_topics(gaps[:2], [], idx["symbols"], snippets=idx["snippets"])
    assert len(topics) == 2, topics


def test_question_shows_jd_resume_and_code_relation(monkeypatch):
    idx, gaps = _setup(monkeypatch)
    for g in gaps:
        g["resume_evidence"] = "简历提到相关经历" if g["resume_hit"] else "简历中没有找到对应表述"
    topics = pick_topics(gaps, [], idx["symbols"], snippets=idx["snippets"])
    t = [x for x in topics if x["origin_topic"].startswith("熟悉 MySQL")][0]
    q = generate_question(t, idx["files"], idx["symbols"], idx["snippets"])
    assert "JD 要求「熟悉 MySQL，了解索引优化」" in q["question"], q["question"]
    assert "简历：" in q["question"], q["question"]
    assert "IngestConsumer.java" in q["question"] or (q["code_refs"] and q["code_refs"][0]["file"].endswith(".java"))


def test_rubric_is_short_and_matches_followup(monkeypatch):
    from app.interview_logic import normalize_rubric, rubric_for
    d = normalize_rubric({"must_points": ["明确说明索引优化经历的真实载体：具体项目/业务场景，而不是泛泛而谈", "a", "a", "b", "c"],
                          "good_points": ["x" * 80], "red_flags": []})
    assert len(d["must_points"]) <= 3 and len(set(d["must_points"])) == len(d["must_points"])
    assert all(len(p) <= 40 for p in d["must_points"] + d["good_points"])
    fu = rubric_for({"is_followup": True, "question_kind": "code", "question": "请继续结合 stream 说明",
                     "code_refs": [{"file": "a.java", "start": 1, "end": 9, "symbol": "stream"}]})
    assert fu["must_points"] == ["说明 stream 的职责", "结合引用代码说明关键步骤"]


def test_mock_second_followup_uses_another_angle(monkeypatch):
    idx, gaps = _setup(monkeypatch)
    topics = pick_topics(gaps, [], idx["symbols"], snippets=idx["snippets"])
    t = [x for x in topics if x["origin_topic"].startswith("熟悉 MySQL")][0]
    first = generate_question(t, idx["files"], idx["symbols"], idx["snippets"])
    f1 = generate_question(t, idx["files"], idx["symbols"], idx["snippets"], followup_of={**first, "_followup_reason": "请把刚才没讲清的步骤补上"})
    f2 = generate_question(t, idx["files"], idx["symbols"], idx["snippets"], followup_of={**first, "_followup_reason": "换个角度问失败处理和边界"})
    assert f1["question"] != f2["question"]

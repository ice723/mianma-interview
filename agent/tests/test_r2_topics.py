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
    # 一场默认最多 6 个主题
    assert len(topics) == 6
    assert len({t["origin_topic"] for t in topics}) == len(topics)
    for ref in _refs(topics):
        assert "ZhiqiApplication" not in (ref.get("file") or ""), topics
    for t in topics:
        q = generate_question(t, idx["files"], idx["symbols"], idx["snippets"])
        assert "ZhiqiApplication" not in q["question"], q["question"]
        # 要求原文放在单独的背景信息里
        assert q["context"]["requirement"] == t["origin_topic"], q["context"]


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
    # JD、简历、对照结论改为单独的背景信息，不写进题目正文
    assert "JD 要求" not in q["question"]
    assert q["context"]["requirement"] == "熟悉 MySQL，了解索引优化", q["context"]
    assert q["context"]["resume"].startswith("简历提到"), q["context"]
    assert q["context"].get("compare"), q["context"]
    assert "IngestConsumer.java" in q["question"] or (q["code_refs"] and q["code_refs"][0]["file"].endswith(".java"))


def test_rubric_is_short_and_matches_followup(monkeypatch):
    from app.question_gen import clean_points
    must = clean_points(["明确说明索引优化经历的真实载体：具体项目/业务场景，而不是泛泛而谈", "a", "a", "b", "c"], 3)
    assert len(must) <= 3 and len(set(must)) == len(must)
    assert all(len(p) <= 40 for p in must + clean_points(["x" * 80], 2))



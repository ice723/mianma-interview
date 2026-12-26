"""真实模型复测发现问题的回归：叙述题评分、追问措辞、简历主题名、薄弱点归属。

简历 fixture 全部用虚构联系方式，不使用任何真实个人信息。
"""

from app.answer_guard import answer_is_thin, enforce_answer_evidence
from app.followup import build_followup
from app.graph import weak_points_of
from app.interview_logic import evaluate_answer
from app.regular_interview import _project_topic_name, _resume_bits, plan_regular_topics
from app.resume_profile import analyze_resume

INTRO_QUESTION = {
    "question": "请做一个一分钟左右的自我介绍，包括背景、技能和求职方向。",
    "topic": "自我介绍",
    "stage": "INTRO",
    "question_kind": "regular",
    "code_refs": [],
    "must_points": ["说明自己的背景或身份", "提到与岗位相关的技能或项目"],
    "good_points": ["表达有顺序，先背景后方向"],
}

INTRO_ANSWER = (
    "我是测试大学软件工程专业的大三学生张测试。"
    "我熟悉 Java 和 Spring Boot，也用 Python 和 FastAPI 做过 RAG 检索服务，"
    "独立完成过知识库和模拟面试两个项目。"
    "我希望应聘 AI 应用开发实习生，把后端和 AI 链路结合起来做实际产品。"
)


def test_narrative_intro_is_not_thin():
    assert not answer_is_thin(INTRO_QUESTION, INTRO_ANSWER)


def test_intro_full_coverage_keeps_model_points():
    raw = {
        "covered_points": list(INTRO_QUESTION["must_points"]),
        "missed_points": [],
        "incorrect_claims": [],
        "comment": "回答完整覆盖了所有得分点",
    }
    checked = enforce_answer_evidence(INTRO_QUESTION, INTRO_ANSWER, raw)
    assert checked["covered_points"] == INTRO_QUESTION["must_points"]


def test_intro_mock_scoring_not_zero():
    result = evaluate_answer(INTRO_QUESTION, INTRO_ANSWER, [], {}, code_check=False)
    assert result["status"] == "SCORED"
    assert result["score"] >= 6


def test_empty_intro_still_zero():
    result = evaluate_answer(INTRO_QUESTION, "这块我了解过，整体思路都清楚。", [], {}, code_check=False)
    assert result["score"] < 4


def test_regular_followup_does_not_read_points_verbatim():
    parent = {**INTRO_QUESTION, "turn_no": 1}
    fu = build_followup(parent, ["说明自己的背景或身份"], 1)
    assert "说明自己的背景或身份" not in fu["question"]
    assert len(fu["question"]) <= 120
    assert fu["must_points"] == ["说明自己的背景或身份"]
    assert fu["question_kind"] == "regular"


def test_regular_followup_no_mid_sentence_truncation():
    parent = {**INTRO_QUESTION, "turn_no": 1}
    targets = ["说明自己的背景或身份，包括学校、专业、年级和实习经历，以及求职方向"] * 2
    fu = build_followup(parent, targets, 1)
    assert not fu["question"].endswith("…")
    assert len(fu["question"]) <= 120


RESUME_WITH_CONTACT = """张测试
电话：13800000000
邮箱：test@example.com
求职意向：AI 全栈实习生
教育经历
测试大学 软件工程 本科
项目经历
智企知识库 · 企业多用户 RAG 问答系统 二次开发
▪项目背景：把单机 RAG 项目改成多用户知识库。
▪服务拆分：Java 负责登录权限，Python 负责检索生成。
面码 · 对照代码的 AI 模拟面试 个人项目
"""


def test_resume_bits_skip_contact_and_detail_lines():
    bits = _resume_bits(RESUME_WITH_CONTACT)
    assert bits
    for line in bits:
        assert "13800000000" not in line
        assert "邮箱" not in line
        assert "求职意向" not in line
        assert not line.startswith("项目背景")
        assert not line.startswith("服务拆分")
    assert any("智企知识库" in b for b in bits)
    assert any("面码" in b for b in bits)


def test_project_topic_name_is_short_and_clean():
    assert _project_topic_name("智企知识库 · 企业多用户 RAG 问答系统 二次开发") == "智企知识库"
    assert _project_topic_name("做过知识库项目，使用 Spring Boot。") == "做过知识库项目"


def test_plan_project_topics_use_clean_names():
    topics = plan_regular_topics(
        "COMPREHENSIVE", "INTERN", 8,
        "熟悉 Java 和 Spring Boot。",
        RESUME_WITH_CONTACT,
        [{"requirement": "熟悉 Java", "status": "COVERED"}],
        [], [], {}, False,
    )
    project_topics = [t["topic"] for t in topics if t.get("stage") == "PROJECT"]
    assert project_topics
    for name in project_topics:
        assert "13800000000" not in name
        assert "张测试" not in name
        assert "项目背景" not in name


def test_code_weak_point_stays_under_project_topic():
    questions = [{
        "turn_no": 1,
        "topic": "项目深挖：了解 RabbitMQ",
        "origin_topic": "了解 RabbitMQ",
        "question_kind": "code",
        "stage": "PROJECT",
        "code_refs": [{"file": "src/Mq.java", "start": 1, "end": 20, "symbol": "send"}],
        "must_points": ["说明 send 的职责"],
        "good_points": [],
    }]
    evaluations = [{
        "turn_no": 1,
        "status": "SCORED",
        "score": 2.0,
        "covered_points": [],
        "missed_points": ["说明 send 的职责"],
        "missed_rubric_points": ["说明 send 的职责"],
    }]
    weak = weak_points_of(questions, evaluations)
    assert weak
    assert weak[0]["topic"] == "项目深挖：了解 RabbitMQ"
    assert weak[0]["code_ref"]["question_kind"] == "code"


def test_code_weak_point_practice_inserts_code_topic():
    weak = [{"topic": "项目深挖：了解 RabbitMQ", "point_text": "说明 send 的职责",
             "code_ref": {"file": "src/Mq.java", "start": 1, "end": 20, "symbol": "send",
                          "question_kind": "code", "requirement": "了解 RabbitMQ"}}]
    symbols = [{"file_path": "src/Mq.java", "symbol_name": "send", "symbol_kind": "方法",
                "start_line": 1, "end_line": 20}]
    topics = plan_regular_topics(
        "COMPREHENSIVE", "INTERN", 8,
        "熟悉 Java。", "做过知识库项目，使用 Spring Boot。",
        [], weak, symbols, {"src/Mq.java": "public void send() {\n// line\n" * 10}, True,
    )
    review = [t for t in topics if str(t.get("topic") or "").startswith("复习：")]
    assert review
    assert review[0]["question_kind"] == "code"
    assert review[0]["stage"] == "PROJECT"
    assert review[0]["code_ref"]["file"] == "src/Mq.java"


def test_resume_match_rules_only_in_mock():
    result = analyze_resume(
        "做过知识库项目，使用 Spring Boot、JWT 登录，了解 RabbitMQ 的死信和重试。",
        "熟悉 Java 和 Spring Boot。了解消息队列。",
    )
    assert result["match"]["score"] is not None
    # mock 走关键词规则；真实模式由模型逐条判断
    assert result["modelMode"] == "mock"


def test_repo_default_six_topics_keep_code_and_hr():
    symbols = [{"file_path": "src/Mq.java", "symbol_name": "send", "symbol_kind": "方法",
                "start_line": 1, "end_line": 20}]
    snippets = {"src/Mq.java": "public void send() {\n// line\n" * 10}
    gaps = [
        {"requirement": "了解 RabbitMQ", "status": "COVERED",
         "code_evidence": [{"file": "src/Mq.java", "start": 1, "end": 20,
                            "symbol": "send", "kind": "方法"}]},
        {"requirement": "熟悉 Redis 缓存", "status": "MISSING"},
    ]
    topics = plan_regular_topics(
        "COMPREHENSIVE", "INTERN", 6,
        "熟悉 Java 和 Spring Boot。了解消息队列。",
        "做过知识库项目，使用 Spring Boot。\n做过面试平台项目，使用 Redis。",
        gaps, [], symbols, snippets, True,
    )
    # 前端默认 maxTopics=6：代码对照题和 HR 环节都要轮到，且保持原有先后顺序
    assert len(topics) == 6
    code = [t for t in topics if t.get("question_kind") == "code"]
    assert code
    assert all(t.get("stage") == "PROJECT" for t in code)
    assert len([t for t in topics if t.get("stage") == "HR"]) == 2
    assert topics[0]["stage"] == "INTRO"
    assert topics[-1]["stage"] == "HR"


def test_no_repo_default_six_topics_keep_hr():
    topics = plan_regular_topics(
        "COMPREHENSIVE", "INTERN", 6,
        "熟悉 Java 和 Spring Boot。了解消息队列。",
        "做过知识库项目，使用 Spring Boot。\n做过面试平台项目，使用 Redis。",
        [], [], [], {}, False,
    )
    assert len(topics) == 6
    assert len([t for t in topics if t.get("stage") == "HR"]) == 2


def test_code_topic_with_real_refs_wins_over_evidence_less_gap():
    symbols = [{"file_path": "src/Mq.java", "symbol_name": "send", "symbol_kind": "方法",
                "start_line": 1, "end_line": 20}]
    snippets = {"src/Mq.java": "public void send() {\n// line\n" * 10}
    gaps = [
        # RESUME_ONLY 且没有代码证据的要求在 pick_topics 里排最前，不能占掉代码对照题名额
        {"requirement": "有良好的文档习惯", "status": "RESUME_ONLY"},
        {"requirement": "了解 RabbitMQ", "status": "COVERED",
         "code_evidence": [{"file": "src/Mq.java", "start": 1, "end": 20,
                            "symbol": "send", "kind": "方法"}]},
    ]
    topics = plan_regular_topics(
        "COMPREHENSIVE", "INTERN", 6,
        "熟悉 Java。了解消息队列。",
        "做过知识库项目，使用 Spring Boot。\n做过面试平台项目，使用 Redis。",
        gaps, [], symbols, snippets, True,
    )
    code = [t for t in topics if t.get("question_kind") == "code"]
    assert code
    assert (code[0].get("code_ref") or {}).get("file") == "src/Mq.java"


def _budget_state(max_turns):
    question = {"turn_no": 1, "question": "请介绍你的技能。",
                "question_kind": "regular", "stage": "INTRO",
                "must_points": ["熟悉 Java", "说明项目分工"], "good_points": []}
    return {
        "thread_id": "t-budget-test", "session_id": 0,
        "interview_type": "COMPREHENSIVE",
        "current_question": question,
        "last_answer": "我熟悉 Java 和 Spring Boot，写过登录和文档管理接口，平时也用 MySQL 和 Redis。",
        "topics": [{"topic": "自我介绍"}, {"topic": "技术基础：Java"},
                   {"topic": "项目深挖：代码对照", "question_kind": "code"},
                   {"topic": "HR / 行为"}],
        "topic_index": 0, "turn_no": 1, "max_turns": max_turns,
    }


def test_followup_yields_turns_to_remaining_topics(monkeypatch):
    from app import graph
    monkeypatch.setattr(graph, "_trace", lambda *a, **k: None)
    # 4 轮 4 主题：第 1 轮答漏了得分点也不追问，把轮次留给后面的代码题和 HR
    update = graph.grade(_budget_state(4))
    assert not update.get("pending_followup")
    assert update.get("topic_index") == 1


def test_followup_allowed_when_turns_are_ample(monkeypatch):
    from app import graph
    monkeypatch.setattr(graph, "_trace", lambda *a, **k: None)
    update = graph.grade(_budget_state(10))
    assert update.get("pending_followup", {}).get("need_followup")


def test_no_code_review_without_repo_or_in_hr():
    weak = [{"topic": "项目深挖：事务", "point_text": "说明 rollback",
             "code_ref": {"file": "Db.java", "question_kind": "code"}}]
    for mode, repo in [("HR", True), ("COMPREHENSIVE", False)]:
        topics = plan_regular_topics(mode, "CAMPUS", 8, "了解数据库事务", "项目经历：预约系统",
                                     [], weak, [{"file_path": "Db.java"}], {"Db.java": "class Db {}"}, repo)
        assert not any(t["topic"].startswith("复习：") or t["question_kind"] == "code" for t in topics)
        if mode == "HR":
            assert all(t["stage"] in {"INTRO", "HR"} for t in topics)


def test_missing_evidence_not_a_code_question():
    topics = plan_regular_topics("PROJECT", "INTERN", 6, "了解数据库事务", "课程预约系统",
                                 [{"requirement": "文档习惯", "status": "RESUME_ONLY"}], [],
                                 [{"file_path": "Db.java"}], {}, True)
    assert not any(t["question_kind"] == "code" for t in topics)


def test_dimensions_never_invent_unassessed_skills():
    from app.regular_interview import dimension_scores
    questions = [{"turn_no": 1, "stage": "HR"}]
    result = dimension_scores(questions, [{"turn_no": 1, "score": 8, "status": "SCORED",
                                            "comment": "这是一段很长很长的面试官点评"}])
    assert all(result[k] is None for k in ("expression", "technical", "project", "jobMatch"))


def test_expression_is_independent_of_content_and_comment_length():
    from app.regular_interview import dimension_scores
    result = dimension_scores([{"turn_no": 1, "stage": "TECH"}, {"turn_no": 2, "stage": "HR"}],
                              [{"turn_no": 1, "status": "SCORED", "score": 6, "expression_score": 9},
                               {"turn_no": 2, "status": "SCORED", "score": 2, "expression_score": 7}])
    assert result["expression"] == 8
    assert result["technical"] == result["jobMatch"] == 6
    assert result["project"] is None


def test_four_turn_comprehensive_preserves_hr_and_code():
    weak = [{"topic": "项目深挖：事务", "point_text": "回滚", "code_ref":
             {"file": "Db.java", "question_kind": "code", "start": 1, "end": 3}}]
    topics = plan_regular_topics("COMPREHENSIVE", "INTERN", 4, "了解数据库事务", "课程预约系统",
                                 [], weak, [{"file_path": "Db.java"}], {"Db.java": "class Db {}"}, True)
    assert [t["stage"] for t in topics] == ["INTRO", "TECH", "PROJECT", "HR"]
    assert topics[2]["question_kind"] == "code"

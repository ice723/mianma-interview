"""常规面试流程：无仓库、设置、跳过和提前结束。测试环境使用内部规则路径。"""

from langgraph.types import Command

from app import config, graph as graph_mod
from app.regular_interview import plan_regular_topics
from app.resume_profile import analyze_resume


def test_resume_profile_has_skills_and_match():
    result = analyze_resume(
        "做过知识库项目，使用 Spring Boot、JWT 登录，并用 Python 做检索服务。",
        "熟悉 Java 和 Spring Boot。了解权限设计。",
    )
    assert result["profile"]["skills"]
    assert result["match"]["score"] is not None
    assert result["suggestions"]


def test_regular_plan_without_repo_has_intro_and_hr():
    topics = plan_regular_topics(
        "COMPREHENSIVE", "INTERN", 6,
        "熟悉 Java 和 Spring Boot。了解权限设计。",
        "做过知识库项目，使用 Spring Boot。",
        [{"requirement": "熟悉 Java", "status": "COVERED"}],
        [], [], {}, False,
    )
    stages = [t.get("stage") for t in topics]
    assert "INTRO" in stages
    assert "TECH" in stages
    assert "HR" in stages
    assert all(t.get("question_kind") != "code" for t in topics)


def test_regular_interview_skip_and_finish(tmp_path, monkeypatch):
    monkeypatch.setattr(config.settings, "checkpoint_path", str(tmp_path / "ckpt.sqlite"))
    monkeypatch.setattr(config.settings, "event_path", str(tmp_path / "events.sqlite"))
    monkeypatch.setattr(config.settings, "llm_mode", "mock")
    monkeypatch.setattr(graph_mod, "notify_waiting", lambda *a, **k: None)
    monkeypatch.setattr(graph_mod, "notify_complete", lambda *a, **k: None)
    monkeypatch.setattr(graph_mod, "emit_trace", lambda *a, **k: None)
    graph_mod.reset_graph_for_tests()
    compiled = graph_mod.build_graph()
    cfg = {"configurable": {"thread_id": "iv-regular-1"}}
    compiled.invoke({
        "thread_id": "iv-regular-1",
        "session_id": 11,
        "repo_root": "",
        "jd_text": "熟悉 Java 和 Spring Boot，了解接口设计",
        "resume_text": "做过知识库项目，使用 Java 和 Spring Boot。",
        "gaps": [{"requirement": "熟悉 Java", "status": "COVERED"}],
        "weak_points": [],
        "interview_type": "COMPREHENSIVE",
        "difficulty": "INTERN",
        "max_topics": 4,
        "max_turns": 4,
        "use_repo": False,
    }, cfg)
    state = compiled.get_state(cfg)
    assert state.values.get("current_question")
    compiled.invoke(Command(resume={"turnNo": 1, "answerText": "", "action": "skip"}), cfg)
    compiled.invoke(Command(resume={"turnNo": 2, "answerText": "（提前结束）", "action": "finish"}), cfg)
    final = compiled.get_state(cfg)
    report = final.values.get("report") or {}
    assert report.get("dimensions")
    assert report.get("haltReason")
    assert report.get("useRepo") is False

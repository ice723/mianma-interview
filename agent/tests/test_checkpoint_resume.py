"""一场面试多次暂停，重建图模拟进程重启，再按轮次恢复。"""

from pathlib import Path

from langgraph.types import Command

from app import config, graph as graph_mod


def _mini_repo(root: Path) -> None:
    src = root / "src"
    src.mkdir(parents=True)
    (src / "Demo.java").write_text(
        """
public class DemoService {
    public String ingest(String name) {
        return name;
    }
    public String health() {
        return "UP";
    }
}
""".strip()
        + "\n",
        encoding="utf-8",
    )
    (src / "query.py").write_text(
        "class QueryGraph:\n    def run(self):\n        return 1\n",
        encoding="utf-8",
    )


def test_multi_pause_and_rebuild(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    _mini_repo(repo)
    monkeypatch.setattr(config.settings, "checkpoint_path", str(tmp_path / "ckpt.sqlite"))
    monkeypatch.setattr(config.settings, "event_path", str(tmp_path / "events.sqlite"))
    monkeypatch.setattr(config.settings, "llm_mode", "mock")
    monkeypatch.setattr(graph_mod, "notify_waiting", lambda *a, **k: None)
    monkeypatch.setattr(graph_mod, "notify_complete", lambda *a, **k: None)
    monkeypatch.setattr(graph_mod, "emit_trace", lambda *a, **k: None)
    graph_mod.reset_graph_for_tests()

    compiled = graph_mod.build_graph()
    cfg = {"configurable": {"thread_id": "iv-resume-1"}}
    first = compiled.invoke({
        "thread_id": "iv-resume-1",
        "session_id": 1,
        "repo_root": str(repo),
        "jd_text": "熟悉 Java 和 Spring Boot，了解接口设计",
        "resume_text": "做过知识库项目，使用 Java。",
        "gaps": [{
            "requirement": "熟悉 Java",
            "status": "COVERED",
            "code_evidence": [{"file": "src/Demo.java", "start": 2, "end": 4, "symbol": "ingest"}],
        }],
        "weak_points": [],
    }, cfg)
    assert first.get("__interrupt__") or first.get("report") is None
    state = compiled.get_state(cfg)
    assert state.next

    # 第一次恢复
    resumed = compiled.invoke(Command(resume={"turnNo": 1, "answerText": "ingest 负责接收名称并返回。"}), cfg)
    # 可能继续追问或下一题，总之还应能再次暂停或结束
    snap = compiled.get_state(cfg)
    assert snap.values.get("evaluations")

    # 模拟进程重启
    graph_mod.reset_graph_for_tests()
    rebuilt = graph_mod.build_graph()
    state2 = rebuilt.get_state(cfg)
    if state2.values.get("report"):
        assert state2.values["report"]["modelMode"] == "mock"
        return

    # 继续把后续轮次答完，期间再重启一次
    guard = 0
    current = rebuilt
    while guard < 20:
        guard += 1
        st = current.get_state(cfg)
        if st.values.get("report"):
            break
        interrupts = []
        for task in st.tasks or []:
            interrupts.extend(getattr(task, "interrupts", []) or [])
        assert interrupts, "应该停在等待回答"
        turn = interrupts[0].value["turnNo"]
        if guard == 2:
            graph_mod.reset_graph_for_tests()
            current = graph_mod.build_graph()
        current.invoke(Command(resume={
            "turnNo": turn,
            "answerText": "DemoService 的 ingest 和 health 分别处理写入和健康检查，失败时返回错误。",
        }), cfg)
    final = current.get_state(cfg)
    assert final.values.get("report")
    assert final.values["report"]["modelMode"] == "mock"
    assert Path(tmp_path / "ckpt.sqlite").exists()
    # 至少经历了多次暂停：题目数应不少于 4 个主题里已问出的部分
    assert len(final.values.get("questions") or []) >= 2

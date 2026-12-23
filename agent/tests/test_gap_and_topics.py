"""对照检索按词匹配，下一场先考未掌握的薄弱点。"""

from app.gap import analyze_gaps
from app.interview_logic import generate_question, pick_topics


SYMBOLS = [
    {"file_path": "ai-engine/processor/import_processor/exceptions.py", "symbol_kind": "类",
     "symbol_name": "ImportProcessError", "start_line": 8, "end_line": 23, "language": "python"},
    {"file_path": "ai-engine/utils/sse_utils.py", "symbol_kind": "类",
     "symbol_name": "SSEEvent", "start_line": 8, "end_line": 14, "language": "python"},
    {"file_path": "ai-engine/tests/test_core.py", "symbol_kind": "方法",
     "symbol_name": "test_acl_expr_requires_scope", "start_line": 158, "end_line": 168, "language": "python"},
    {"file_path": "ai-engine/utils/vector_store.py", "symbol_kind": "方法",
     "symbol_name": "build_acl_expr", "start_line": 51, "end_line": 75, "language": "python"},
    {"file_path": "backend/src/main/java/cn/zhiqi/kb/RabbitConfig.java", "symbol_kind": "类",
     "symbol_name": "RabbitConfig", "start_line": 10, "end_line": 40, "language": "java"},
]


def test_sse_does_not_match_process_error():
    gaps = analyze_gaps(
        [{"text": "了解 SSE 或流式输出", "category": "技能"}],
        "做过知识库项目。",
        [],
        SYMBOLS,
        {},
    )
    assert gaps[0]["status"] == "CODE_ONLY"
    files = [item["file"] for item in gaps[0]["code_evidence"]]
    assert files[0].endswith("sse_utils.py")
    assert all("exceptions.py" not in path for path in files)


def test_permission_skips_test_files():
    gaps = analyze_gaps(
        [{"text": "了解权限设计和接口调用", "category": "技能"}],
        "做过权限隔离。",
        [],
        SYMBOLS,
        {},
    )
    files = [item["file"] for item in gaps[0]["code_evidence"]]
    assert files
    assert all("/tests/" not in path for path in files)
    assert any(item["symbol"] == "build_acl_expr" for item in gaps[0]["code_evidence"])


def test_resume_claim_without_code_is_resume_only():
    gaps = analyze_gaps(
        [{"text": "熟悉 Kafka 消息队列", "category": "技能"}],
        "使用 Kafka 做异步入库。",
        [],
        SYMBOLS,
        {},
    )
    # 仓库只有 Rabbit，不能因为“消息队列”就把 Kafka 算成代码已实现
    assert gaps[0]["resume_hit"] is True
    assert gaps[0]["code_hit"] is False
    assert gaps[0]["status"] == "RESUME_ONLY"


def test_next_session_asks_weak_points_first():
    topics = pick_topics(
        [{"requirement": "了解 SSE 或流式输出", "status": "CODE_ONLY",
          "code_evidence": [{"file": "ai-engine/utils/sse_utils.py", "start": 8, "end": 14, "symbol": "SSEEvent"}]}],
        [{"topic": "了解 SSE 或流式输出", "point_text": "说明 SSEEvent 的职责",
          "status": "待复习",
          "code_ref": {"file": "ai-engine/utils/sse_utils.py", "start": 8, "end": 14, "symbol": "SSEEvent"}}],
        SYMBOLS,
    )
    assert topics[0]["topic"].startswith("复习：")
    assert topics[0]["weak_point"] == "说明 SSEEvent 的职责"
    # 第二轮改为：没有新主题时不再用无关代码补题，所以这里只有一个复习主题
    assert all(t["origin_topic"] == "了解 SSE 或流式输出" for t in topics)
    assert len({t["topic"] for t in topics}) == len(topics)


def test_resume_only_question_says_code_was_not_found():
    topics = pick_topics(
        [{"requirement": "熟悉 Kafka 消息队列", "status": "RESUME_ONLY", "code_evidence": []}],
        [],
        SYMBOLS,
    )
    assert topics[0]["missing_code"] is True
    files = [{"file_path": item["file_path"], "line_count": item["end_line"], "language": item["language"]} for item in SYMBOLS]
    snippets = {item["file_path"]: "\n".join(["// line"] * item["end_line"]) for item in SYMBOLS}
    question = generate_question(topics[0], files, SYMBOLS, snippets)
    assert "没有找到" in question["question"]
    assert "Kafka" in question["question"]
    assert question["code_refs"] == []
    assert "_load_env" not in question["question"]

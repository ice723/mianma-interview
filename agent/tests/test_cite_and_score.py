"""引用校验失败要带着合法范围重试；标识符核对；缺字段不能变成 0 分。"""

from app.cite import CiteError, validate_refs
from app.identifiers import check_identifiers
from app.interview_logic import generate_question
from app.score import IncompleteEvaluation, incomplete_result, score_answer, session_total


FILES = [{"file_path": "src/RagClient.java", "line_count": 40, "language": "java"}]
SYMBOLS = [
    {"file_path": "src/RagClient.java", "symbol_kind": "类", "symbol_name": "RagClient",
     "start_line": 5, "end_line": 40, "annotations": [], "language": "java"},
    {"file_path": "src/RagClient.java", "symbol_kind": "方法", "symbol_name": "ingest",
     "start_line": 10, "end_line": 20, "annotations": [], "language": "java"},
]


def test_citation_rejects_unknown_file_and_returns_ranges():
    try:
        validate_refs(
            [{"file": "nope.java", "start": 1, "end": 2}],
            FILES, SYMBOLS, "请讲解 RagClient",
        )
        assert False, "should fail"
    except CiteError as exc:
        assert exc.valid_ranges
        assert any(item["symbol"] == "RagClient" for item in exc.valid_ranges)


def test_citation_rejects_bad_lines():
    try:
        validate_refs(
            [{"file": "src/RagClient.java", "start": 1, "end": 99}],
            FILES, SYMBOLS, "请讲解 ingest",
        )
        assert False
    except CiteError as exc:
        assert "行号" in str(exc)


def test_citation_retry_then_fallback():
    snippets = {"src/RagClient.java": "\n".join(["// line"] * 40)}
    topic = {"topic": "入库", "code_ref": {"file": "src/RagClient.java", "start": 10, "end": 20, "symbol": "ingest"}}
    question = generate_question(topic, FILES, SYMBOLS, snippets, force_bad_first=True)
    assert question["code_refs"][0]["file"] == "src/RagClient.java"
    assert question["cite_attempts"] >= 2
    validate_refs(question["code_refs"], FILES, SYMBOLS, question["question"])


def test_identifier_check_marks_unknown():
    result = check_identifiers("我在 FakeCache 里调用了 ingest()，也用了 RagClient。", ["RagClient", "ingest"])
    assert "RagClient" in result["known"]
    assert "ingest" in result["known"]
    assert "FakeCache" in result["unknown"]


def test_identifier_seen_in_source_is_not_unknown():
    from app.interview_logic import evaluate_answer
    question = {
        "question": "请讲解 sse_generator。",
        "code_refs": [{"file": "sse_utils.py", "start": 1, "end": 3, "symbol": "sse_generator"}],
        "must_points": ["说明 sse_generator 的职责"],
        "good_points": [],
        "question_kind": "code",
    }
    snippets = {"sse_utils.py": "def sse_generator():\n    return StreamingResponse\n"}
    result = evaluate_answer(
        question,
        "sse_generator 负责生成推送，最后返回 StreamingResponse。",
        [{"symbol_name": "sse_generator"}],
        snippets,
    )
    assert "StreamingResponse" not in (result.get("unknown_identifiers") or [])


def test_missing_fields_do_not_become_zero():
    try:
        score_answer({"must_points": ["说明职责"]}, {"covered_points": ["说明职责"]}, [])
        assert False
    except IncompleteEvaluation as exc:
        assert "缺少字段" in str(exc)
    result = incomplete_result("缺少字段")
    assert result["score"] is None
    assert result["status"] == "INCOMPLETE"
    assert result["grade"] == "无法评分"


def test_score_rules_and_session_total():
    rubric = {"must_points": ["说明职责", "讲清步骤"], "good_points": ["提到失败处理"]}
    scored = score_answer(rubric, {
        "covered_points": ["说明职责", "讲清步骤"],
        "missed_points": ["提到失败处理"],
        "incorrect_claims": [],
    }, [])
    assert scored["score"] == 8.0
    assert scored["grade"] == "掌握"
    total = session_total([(8.0, False), (4.0, True)])
    assert total == 6.7

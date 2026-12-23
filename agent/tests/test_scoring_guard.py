"""抄题、抄题加空话、只点名符号的空泛回答都不能判为掌握；针对代码的具体回答可以得分。"""

from app.answer_guard import enforce_answer_evidence
from app.interview_logic import evaluate_answer
from app.score import TOTAL_RULE, session_total


QUESTION = {
    "question": "请打开 `src/Sse.java` 第 10-20 行，讲解 `sse_generator` 在项目里负责什么，一次调用会经过哪些步骤。",
    "topic": "了解 SSE 或流式输出",
    "code_refs": [{"file": "src/Sse.java", "start": 10, "end": 20, "symbol": "sse_generator"}],
    "must_points": ["说明 sse_generator 的职责", "结合引用行号讲清主要步骤"],
    "good_points": ["提到失败处理或边界情况"],
}
SYMBOLS = [
    {"file_path": "src/Sse.java", "symbol_kind": "方法", "symbol_name": "sse_generator",
     "start_line": 10, "end_line": 20, "language": "java"},
]
SNIPPETS = {"src/Sse.java": "\n".join(["// line"] * 20)}


def _grade(answer: str):
    return evaluate_answer(QUESTION, answer, SYMBOLS, SNIPPETS)


def test_copying_the_question_is_not_mastery():
    result = _grade(QUESTION["question"])
    assert result["grade"] != "掌握"
    assert result["score"] < 8


def test_copying_question_plus_empty_talk_is_not_mastery():
    result = _grade(QUESTION["question"] + " 这个符号负责对应步骤，先校验再调用，失败时返回错误。")
    assert result["grade"] != "掌握"
    assert result["score"] < 8


def test_vague_answer_is_not_mastery():
    result = _grade("sse_generator 这块我了解过，整体思路都清楚，细节暂时记不太清。")
    assert result["grade"] != "掌握"
    assert result["score"] < 8


def test_specific_code_answer_can_score():
    answer = (
        "sse_generator 负责把队列里的事件逐条写成 SSE 推送。"
        "调用时先取出事件，再组装类型和数据，然后写到输出流。"
        "如果队列为空就等待，发送失败则结束这次推送。"
    )
    result = _grade(answer)
    assert result["status"] == "SCORED"
    assert result["score"] >= 6
    assert result["covered_points"]


def test_model_covered_points_are_rejected_when_answer_only_repeats_question():
    raw = {
        "covered_points": ["说明 sse_generator 的职责", "结合引用行号讲清主要步骤"],
        "missed_points": [],
        "incorrect_claims": [],
    }
    checked = enforce_answer_evidence(QUESTION, QUESTION["question"], raw)
    assert checked["covered_points"] == []
    assert "说明 sse_generator 的职责" in checked["missed_points"]


def test_session_total_weights_followup_as_half():
    # 普通题 8 分权重 1，追问 4 分权重 0.5：(8*1 + 4*0.5) / 1.5 = 6.7
    assert session_total([(8.0, False), (4.0, True)]) == 6.7
    assert "0.5" in TOTAL_RULE
    assert "加权平均" in TOTAL_RULE

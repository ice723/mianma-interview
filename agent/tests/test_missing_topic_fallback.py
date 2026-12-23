"""简历写了、模型判断代码里没有证据的要求（RESUME_ONLY），按“索引里没有实现”出题。
但 related_symbols 会把同语言的普通方法也算作“相关”，导致规则兜底题被判为“索引里其实有相关实现”，
异常没有被接住，整场面试失败。"""
from app import interview_logic
from app.interview_logic import generate_question

SYMBOLS = [
    {"file_path": "backend/src/main/java/demo/AuthController.java", "symbol_name": "login", "symbol_kind": "方法",
     "start_line": 20, "end_line": 40, "language": "java", "owner": "AuthController"},
    {"file_path": "backend/src/main/java/demo/AuthService.java", "symbol_name": "checkPassword", "symbol_kind": "方法",
     "start_line": 10, "end_line": 30, "language": "java", "owner": "AuthService"},
]
FILES = [
    {"file_path": "backend/src/main/java/demo/AuthController.java", "line_count": 60},
    {"file_path": "backend/src/main/java/demo/AuthService.java", "line_count": 50},
]
SNIPPETS = {
    "backend/src/main/java/demo/AuthController.java": "\n".join(f"// line {i}" for i in range(1, 61)),
    "backend/src/main/java/demo/AuthService.java": "\n".join(f"// line {i}" for i in range(1, 51)),
}
TOPIC = {
    "topic": "熟悉 Java、Spring Boot，能独立开发 REST 接口",
    "origin_topic": "熟悉 Java、Spring Boot，能独立开发 REST 接口",
    "reason": "RESUME_ONLY",
    "code_ref": {},
    "compare_evidence": [],
    "missing_code": True,
    "question_kind": "missing_impl",
}


def test_resume_only_topic_falls_back_without_crashing(monkeypatch):
    monkeypatch.setattr(interview_logic.settings, "llm_mode", "mock")
    q = generate_question(TOPIC, FILES, SYMBOLS, SNIPPETS)
    assert q["question"]
    # 索引里能找到相关符号时，改成引用该符号的代码题
    assert q["question_kind"] == "code"
    assert q["code_refs"] and q["code_refs"][0]["symbol"] in {"login", "checkPassword"}
    assert "没有找到" not in q["question"]
    interview_logic._validate_question(q, {**TOPIC, "question_kind": "code"}, FILES, SYMBOLS)


def test_followup_reuses_parent_refs_when_topic_has_no_code(monkeypatch):
    monkeypatch.setattr(interview_logic.settings, "llm_mode", "mock")
    parent = generate_question(TOPIC, FILES, SYMBOLS, SNIPPETS)
    parent["turn_no"] = 1
    q = generate_question(TOPIC, FILES, SYMBOLS, SNIPPETS, followup_of=parent, last_answer="不知道")
    assert q["code_refs"], q
    assert q["code_refs"][0]["file"] == parent["code_refs"][0]["file"]
    interview_logic._validate_question(q, {**TOPIC, "question_kind": "code"}, FILES, SYMBOLS)


def test_followup_after_code_fallback_uses_code_rubric(monkeypatch):
    monkeypatch.setattr(interview_logic.settings, "llm_mode", "mock")
    parent = generate_question(TOPIC, FILES, SYMBOLS, SNIPPETS)
    assert parent["question_kind"] == "code"
    parent["turn_no"] = 1
    q = generate_question(TOPIC, FILES, SYMBOLS, SNIPPETS, followup_of=parent, last_answer="不知道")
    assert q["question_kind"] == "code"
    assert "对比" not in "".join(q["must_points"]), q["must_points"]
    assert "对比代码" not in q["question"]


def test_framework_names_are_not_unknown_identifiers():
    from app.identifiers import check_identifiers
    answer = "@SpringBootApplication 包含 @EnableAutoConfiguration 和 @ComponentScan，SpringApplication.run 返回 ConfigurableApplicationContext。"
    assert check_identifiers(answer, [])["unknown"] == []
    assert "KafkaProducerService" in check_identifiers("这里调用 KafkaProducerService 发送", [])["unknown"]

CREATE TABLE IF NOT EXISTS sys_user (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    username VARCHAR(64) NOT NULL UNIQUE,
    password_hash VARCHAR(100) NOT NULL,
    display_name VARCHAR(64) NOT NULL,
    role VARCHAR(32) NOT NULL,
    enabled TINYINT NOT NULL DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
MERGE INTO sys_user (id, username, password_hash, display_name, role, enabled) KEY (id) VALUES
(1, 'student', '$2b$10$IMl845/RBwXUHiHe8/n7sOn8W8PSEs1wmsYAjlwio1YO1HmYq5m5G', '练习同学', 'STUDENT', 1),
(2, 'peer', '$2b$10$LNsEG1xFPJqnv7xi.FAahuhOpxwjfd0hOzlITDts6pRPgWernrOE2', '另一位同学', 'STUDENT', 1);

CREATE TABLE IF NOT EXISTS job_target (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    user_id BIGINT NOT NULL,
    title VARCHAR(200) NOT NULL,
    jd_text CLOB NOT NULL,
    status VARCHAR(32) NOT NULL,
    error_message VARCHAR(500),
    model_mode VARCHAR(16),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS resume (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    user_id BIGINT NOT NULL,
    job_target_id BIGINT NOT NULL,
    content_text CLOB NOT NULL,
    file_name VARCHAR(255),
    title VARCHAR(200),
    analysis_json CLOB,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS resume_library (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    user_id BIGINT NOT NULL,
    title VARCHAR(200) NOT NULL,
    content_text CLOB NOT NULL,
    file_name VARCHAR(255),
    analysis_json CLOB,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS repo_source (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    user_id BIGINT NOT NULL,
    job_target_id BIGINT NOT NULL,
    repo_url VARCHAR(500),
    zip_path VARCHAR(500),
    commit_sha VARCHAR(64),
    branch_name VARCHAR(128),
    local_root VARCHAR(500),
    status VARCHAR(32) NOT NULL,
    file_count INT NOT NULL DEFAULT 0,
    error_message VARCHAR(500),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS code_file (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    repo_id BIGINT NOT NULL,
    file_path VARCHAR(500) NOT NULL,
    language VARCHAR(32) NOT NULL,
    line_count INT NOT NULL
);
CREATE TABLE IF NOT EXISTS code_symbol (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    repo_id BIGINT NOT NULL,
    file_path VARCHAR(500) NOT NULL,
    symbol_kind VARCHAR(32) NOT NULL,
    symbol_name VARCHAR(200) NOT NULL,
    start_line INT NOT NULL,
    end_line INT NOT NULL,
    annotations VARCHAR(500),
    language VARCHAR(32) NOT NULL
);
CREATE TABLE IF NOT EXISTS jd_requirement (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    job_target_id BIGINT NOT NULL,
    text VARCHAR(500) NOT NULL,
    category VARCHAR(32) NOT NULL
);
CREATE TABLE IF NOT EXISTS gap_item (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    job_target_id BIGINT NOT NULL,
    requirement_id BIGINT,
    requirement_text VARCHAR(500) NOT NULL,
    resume_evidence VARCHAR(1000),
    code_evidence CLOB,
    status VARCHAR(32) NOT NULL,
    note VARCHAR(500)
);
CREATE TABLE IF NOT EXISTS interview_session (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    user_id BIGINT NOT NULL,
    job_target_id BIGINT NOT NULL,
    repo_id BIGINT,
    thread_id VARCHAR(64) NOT NULL UNIQUE,
    status VARCHAR(32) NOT NULL,
    current_turn INT NOT NULL DEFAULT 0,
    model_mode VARCHAR(16) NOT NULL,
    report_json CLOB,
    total_score DECIMAL(4,1),
    grade VARCHAR(32),
    error_message VARCHAR(500),
    interview_type VARCHAR(32),
    difficulty VARCHAR(16),
    max_turns INT,
    use_repo TINYINT NOT NULL DEFAULT 0,
    settings_json CLOB,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS interview_question (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    session_id BIGINT NOT NULL,
    turn_no INT NOT NULL,
    parent_turn INT,
    question_text CLOB NOT NULL,
    code_refs CLOB,
    snippet CLOB,
    rubric_json CLOB NOT NULL,
    topic VARCHAR(200),
    is_followup TINYINT NOT NULL DEFAULT 0,
    question_kind VARCHAR(32),
    stage VARCHAR(32),
    UNIQUE (session_id, turn_no)
);
CREATE TABLE IF NOT EXISTS interview_turn (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    session_id BIGINT NOT NULL,
    question_id BIGINT,
    turn_no INT NOT NULL,
    answer_text CLOB NOT NULL,
    submitted_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (session_id, turn_no)
);
CREATE TABLE IF NOT EXISTS answer_evaluation (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    turn_id BIGINT NOT NULL,
    status VARCHAR(32) NOT NULL,
    score DECIMAL(4,1),
    grade VARCHAR(32),
    covered_points CLOB,
    missed_points CLOB,
    incorrect_claims CLOB,
    unknown_identifiers CLOB,
    comment_text VARCHAR(1000),
    reference_answer VARCHAR(1000),
    improvement VARCHAR(1000),
    question_kind VARCHAR(32)
);
CREATE TABLE IF NOT EXISTS weak_point (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    user_id BIGINT NOT NULL,
    repo_id BIGINT NOT NULL,
    topic VARCHAR(200),
    point_text VARCHAR(500) NOT NULL,
    code_ref CLOB,
    miss_count INT NOT NULL DEFAULT 1,
    status VARCHAR(16) NOT NULL,
    last_seen_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    job_target_id BIGINT,
    practice_count INT NOT NULL DEFAULT 0,
    last_practice_score DECIMAL(4,1)
);
CREATE TABLE IF NOT EXISTS weak_practice (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    user_id BIGINT NOT NULL,
    weak_point_id BIGINT NOT NULL,
    answer_text CLOB NOT NULL,
    score DECIMAL(4,1),
    grade VARCHAR(32),
    mastered TINYINT NOT NULL DEFAULT 0,
    comment_text VARCHAR(1000),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS run_trace (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    run_id VARCHAR(64) NOT NULL,
    session_id BIGINT,
    seq INT NOT NULL,
    node_name VARCHAR(64) NOT NULL,
    title VARCHAR(200) NOT NULL,
    detail_json CLOB,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

MERGE INTO job_target (id, user_id, title, jd_text, status) KEY (id) VALUES (1, 1, 'Java 实习', '熟悉 Java', 'READY');
MERGE INTO interview_session (id, user_id, job_target_id, repo_id, thread_id, status, current_turn, model_mode) KEY (id)
VALUES (1, 1, 1, 1, 'iv-test', 'WAITING_ANSWER', 1, 'mock');
INSERT INTO interview_question (session_id, turn_no, question_text, rubric_json, topic, is_followup)
SELECT 1, 1, '请讲解 ingest', '{"must_points":["说明职责"]}', '入库', 0
WHERE NOT EXISTS (SELECT 1 FROM interview_question WHERE session_id = 1 AND turn_no = 1);

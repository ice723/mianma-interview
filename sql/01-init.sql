-- 面码本地库。登录需要用户名、密码和验证码。演示密码以实际部署为准，不要把真实密码写进仓库。
SET NAMES utf8mb4;

CREATE DATABASE IF NOT EXISTS mianma DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
-- 应用用户 mianma 由 MySQL 镜像根据 MYSQL_USER / MYSQL_PASSWORD（即 .env 的 MYSQL_APP_PASSWORD）创建，
-- 这里不再写死密码，避免和 .env 里的随机密码不一致导致 Access denied。
GRANT ALL PRIVILEGES ON mianma.* TO 'mianma'@'%';
FLUSH PRIVILEGES;

USE mianma;

CREATE TABLE sys_user (
    id            BIGINT PRIMARY KEY AUTO_INCREMENT,
    username      VARCHAR(64)  NOT NULL UNIQUE,
    password_hash VARCHAR(100) NOT NULL,
    display_name  VARCHAR(64)  NOT NULL,
    role          VARCHAR(32)  NOT NULL,
    enabled       TINYINT      NOT NULL DEFAULT 1,
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO sys_user (username, password_hash, display_name, role) VALUES
('student', '$2b$10$IMl845/RBwXUHiHe8/n7sOn8W8PSEs1wmsYAjlwio1YO1HmYq5m5G', '练习同学', 'STUDENT'),
('peer',    '$2b$10$LNsEG1xFPJqnv7xi.FAahuhOpxwjfd0hOzlITDts6pRPgWernrOE2', '另一位同学', 'STUDENT');

CREATE TABLE job_target (
    id          BIGINT PRIMARY KEY AUTO_INCREMENT,
    user_id     BIGINT       NOT NULL,
    title       VARCHAR(200) NOT NULL,
    jd_text     MEDIUMTEXT   NOT NULL,
    status      VARCHAR(32)  NOT NULL,
    error_message VARCHAR(500) NULL,
    model_mode  VARCHAR(16)  NULL,
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    KEY idx_user (user_id)
);

CREATE TABLE resume (
    id           BIGINT PRIMARY KEY AUTO_INCREMENT,
    user_id      BIGINT       NOT NULL,
    job_target_id BIGINT      NOT NULL,
    content_text MEDIUMTEXT   NOT NULL,
    file_name    VARCHAR(255) NULL,
    title        VARCHAR(200) NULL,
    analysis_json JSON        NULL,
    created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY idx_target (job_target_id)
);

CREATE TABLE resume_library (
    id            BIGINT PRIMARY KEY AUTO_INCREMENT,
    user_id       BIGINT       NOT NULL,
    title         VARCHAR(200) NOT NULL,
    content_text  MEDIUMTEXT   NOT NULL,
    file_name     VARCHAR(255) NULL,
    analysis_json JSON         NULL,
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    KEY idx_user (user_id)
);

CREATE TABLE repo_source (
    id           BIGINT PRIMARY KEY AUTO_INCREMENT,
    user_id      BIGINT       NOT NULL,
    job_target_id BIGINT      NOT NULL,
    repo_url     VARCHAR(500) NULL,
    zip_path     VARCHAR(500) NULL,
    commit_sha   VARCHAR(64)  NULL,
    branch_name  VARCHAR(128) NULL,
    local_root   VARCHAR(500) NULL,
    status       VARCHAR(32)  NOT NULL,
    file_count   INT          NOT NULL DEFAULT 0,
    error_message VARCHAR(500) NULL,
    created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY idx_target (job_target_id)
);

CREATE TABLE code_file (
    id          BIGINT PRIMARY KEY AUTO_INCREMENT,
    repo_id     BIGINT       NOT NULL,
    file_path   VARCHAR(500) NOT NULL,
    language    VARCHAR(32)  NOT NULL,
    line_count  INT          NOT NULL,
    KEY idx_repo (repo_id)
);

CREATE TABLE code_symbol (
    id           BIGINT PRIMARY KEY AUTO_INCREMENT,
    repo_id      BIGINT       NOT NULL,
    file_path    VARCHAR(500) NOT NULL,
    symbol_kind  VARCHAR(32)  NOT NULL,
    symbol_name  VARCHAR(200) NOT NULL,
    start_line   INT          NOT NULL,
    end_line     INT          NOT NULL,
    annotations  VARCHAR(500) NULL,
    language     VARCHAR(32)  NOT NULL,
    KEY idx_repo_name (repo_id, symbol_name)
);

CREATE TABLE jd_requirement (
    id            BIGINT PRIMARY KEY AUTO_INCREMENT,
    job_target_id BIGINT       NOT NULL,
    text          VARCHAR(500) NOT NULL,
    category      VARCHAR(32)  NOT NULL,
    KEY idx_target (job_target_id)
);

CREATE TABLE gap_item (
    id              BIGINT PRIMARY KEY AUTO_INCREMENT,
    job_target_id   BIGINT       NOT NULL,
    requirement_id  BIGINT       NULL,
    requirement_text VARCHAR(500) NOT NULL,
    resume_evidence VARCHAR(1000) NULL,
    code_evidence   JSON         NULL,
    status          VARCHAR(32)  NOT NULL,
    note            VARCHAR(500) NULL,
    KEY idx_target (job_target_id)
);

CREATE TABLE interview_session (
    id             BIGINT PRIMARY KEY AUTO_INCREMENT,
    user_id        BIGINT       NOT NULL,
    job_target_id  BIGINT       NOT NULL,
    repo_id        BIGINT       NULL,
    thread_id      VARCHAR(64)  NOT NULL UNIQUE,
    status         VARCHAR(32)  NOT NULL,
    current_turn   INT          NOT NULL DEFAULT 0,
    model_mode     VARCHAR(16)  NOT NULL,
    report_json    JSON         NULL,
    total_score    DECIMAL(4,1) NULL,
    grade          VARCHAR(32)  NULL,
    error_message  VARCHAR(500) NULL,
    interview_type VARCHAR(32)  NULL,
    difficulty     VARCHAR(16)  NULL,
    max_turns      INT          NULL,
    use_repo       TINYINT      NOT NULL DEFAULT 0,
    settings_json  JSON         NULL,
    created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    KEY idx_user (user_id)
);

CREATE TABLE interview_question (
    id             BIGINT PRIMARY KEY AUTO_INCREMENT,
    session_id     BIGINT       NOT NULL,
    turn_no        INT          NOT NULL,
    parent_turn    INT          NULL,
    question_text  TEXT         NOT NULL,
    code_refs      JSON         NULL,
    snippet        MEDIUMTEXT   NULL,
    rubric_json    JSON         NOT NULL,
    topic          VARCHAR(200) NULL,
    is_followup    TINYINT      NOT NULL DEFAULT 0,
    question_kind  VARCHAR(32)  NULL,
    stage          VARCHAR(32)  NULL,
    UNIQUE KEY uk_session_turn (session_id, turn_no)
);

CREATE TABLE interview_turn (
    id             BIGINT PRIMARY KEY AUTO_INCREMENT,
    session_id     BIGINT       NOT NULL,
    question_id    BIGINT       NULL,
    turn_no        INT          NOT NULL,
    answer_text    MEDIUMTEXT   NOT NULL,
    submitted_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uk_session_turn (session_id, turn_no)
);

CREATE TABLE answer_evaluation (
    id                   BIGINT PRIMARY KEY AUTO_INCREMENT,
    turn_id              BIGINT       NOT NULL,
    status               VARCHAR(32)  NOT NULL,
    score                DECIMAL(4,1) NULL,
    grade                VARCHAR(32)  NULL,
    covered_points       JSON         NULL,
    missed_points        JSON         NULL,
    incorrect_claims     JSON         NULL,
    unknown_identifiers  JSON         NULL,
    comment_text         VARCHAR(1000) NULL,
    reference_answer     VARCHAR(1000) NULL,
    improvement          VARCHAR(1000) NULL,
    question_kind        VARCHAR(32)  NULL
);

CREATE TABLE weak_point (
    id           BIGINT PRIMARY KEY AUTO_INCREMENT,
    user_id      BIGINT       NOT NULL,
    repo_id      BIGINT       NOT NULL,
    topic        VARCHAR(200) NULL,
    point_text   VARCHAR(500) NOT NULL,
    code_ref     JSON         NULL,
    miss_count   INT          NOT NULL DEFAULT 1,
    status       VARCHAR(16)  NOT NULL,
    last_seen_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    job_target_id BIGINT      NULL,
    practice_count INT        NOT NULL DEFAULT 0,
    last_practice_score DECIMAL(4,1) NULL,
    KEY idx_user_repo (user_id, repo_id, status)
);

CREATE TABLE weak_practice (
    id            BIGINT PRIMARY KEY AUTO_INCREMENT,
    user_id       BIGINT       NOT NULL,
    weak_point_id BIGINT       NOT NULL,
    answer_text   MEDIUMTEXT   NOT NULL,
    score         DECIMAL(4,1) NULL,
    grade         VARCHAR(32)  NULL,
    mastered      TINYINT      NOT NULL DEFAULT 0,
    comment_text  VARCHAR(1000) NULL,
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY idx_weak (weak_point_id),
    KEY idx_user (user_id)
);

CREATE TABLE run_trace (
    id          BIGINT PRIMARY KEY AUTO_INCREMENT,
    run_id      VARCHAR(64)  NOT NULL,
    session_id  BIGINT       NULL,
    seq         INT          NOT NULL,
    node_name   VARCHAR(64)  NOT NULL,
    title       VARCHAR(200) NOT NULL,
    detail_json JSON         NULL,
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY idx_run_seq (run_id, seq)
);

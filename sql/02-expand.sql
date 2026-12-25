-- 功能扩充：简历库、面试设置、历史回放、薄弱点练习。可在已有库上重复执行前先确认列是否已存在。
USE mianma;

ALTER TABLE resume
    ADD COLUMN title VARCHAR(200) NULL,
    ADD COLUMN analysis_json JSON NULL;

ALTER TABLE interview_session
    MODIFY repo_id BIGINT NULL,
    ADD COLUMN interview_type VARCHAR(32) NULL,
    ADD COLUMN difficulty VARCHAR(16) NULL,
    ADD COLUMN max_turns INT NULL,
    ADD COLUMN use_repo TINYINT NOT NULL DEFAULT 0,
    ADD COLUMN settings_json JSON NULL;

ALTER TABLE interview_question
    ADD COLUMN question_kind VARCHAR(32) NULL,
    ADD COLUMN stage VARCHAR(32) NULL;

ALTER TABLE answer_evaluation
    ADD COLUMN reference_answer VARCHAR(1000) NULL,
    ADD COLUMN improvement VARCHAR(1000) NULL,
    ADD COLUMN question_kind VARCHAR(32) NULL;

ALTER TABLE weak_point
    ADD COLUMN job_target_id BIGINT NULL,
    ADD COLUMN practice_count INT NOT NULL DEFAULT 0,
    ADD COLUMN last_practice_score DECIMAL(4,1) NULL;

CREATE TABLE IF NOT EXISTS resume_library (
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

CREATE TABLE IF NOT EXISTS weak_practice (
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

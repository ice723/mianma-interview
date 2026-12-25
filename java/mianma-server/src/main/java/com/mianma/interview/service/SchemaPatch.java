package com.mianma.interview.service;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.core.annotation.Order;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

/**
 * 已有库升级：补上简历库、面试设置和练习记录。新建库走 sql/01-init.sql。
 * 列已存在时忽略错误，避免重复启动失败。
 */
@Component
@Order(0)
public class SchemaPatch implements ApplicationRunner {
    private static final Logger log = LoggerFactory.getLogger(SchemaPatch.class);
    private final JdbcTemplate jdbc;

    public SchemaPatch(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    @Override
    public void run(ApplicationArguments args) {
        exec("ALTER TABLE resume ADD COLUMN title VARCHAR(200) NULL");
        exec("ALTER TABLE resume ADD COLUMN analysis_json JSON NULL");
        exec("ALTER TABLE interview_session MODIFY repo_id BIGINT NULL");
        exec("ALTER TABLE interview_session ADD COLUMN interview_type VARCHAR(32) NULL");
        exec("ALTER TABLE interview_session ADD COLUMN difficulty VARCHAR(16) NULL");
        exec("ALTER TABLE interview_session ADD COLUMN max_turns INT NULL");
        exec("ALTER TABLE interview_session ADD COLUMN use_repo TINYINT NOT NULL DEFAULT 0");
        exec("ALTER TABLE interview_session ADD COLUMN settings_json JSON NULL");
        exec("ALTER TABLE interview_question ADD COLUMN question_kind VARCHAR(32) NULL");
        exec("ALTER TABLE interview_question ADD COLUMN stage VARCHAR(32) NULL");
        exec("ALTER TABLE answer_evaluation ADD COLUMN reference_answer VARCHAR(1000) NULL");
        exec("ALTER TABLE answer_evaluation ADD COLUMN improvement VARCHAR(1000) NULL");
        exec("ALTER TABLE answer_evaluation ADD COLUMN question_kind VARCHAR(32) NULL");
        exec("ALTER TABLE weak_point ADD COLUMN job_target_id BIGINT NULL");
        exec("ALTER TABLE weak_point ADD COLUMN practice_count INT NOT NULL DEFAULT 0");
        exec("ALTER TABLE weak_point ADD COLUMN last_practice_score DECIMAL(4,1) NULL");
        exec("""
                CREATE TABLE IF NOT EXISTS resume_library (
                    id BIGINT PRIMARY KEY AUTO_INCREMENT,
                    user_id BIGINT NOT NULL,
                    title VARCHAR(200) NOT NULL,
                    content_text MEDIUMTEXT NOT NULL,
                    file_name VARCHAR(255) NULL,
                    analysis_json JSON NULL,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """);
        exec("""
                CREATE TABLE IF NOT EXISTS weak_practice (
                    id BIGINT PRIMARY KEY AUTO_INCREMENT,
                    user_id BIGINT NOT NULL,
                    weak_point_id BIGINT NOT NULL,
                    answer_text MEDIUMTEXT NOT NULL,
                    score DECIMAL(4,1) NULL,
                    grade VARCHAR(32) NULL,
                    mastered TINYINT NOT NULL DEFAULT 0,
                    comment_text VARCHAR(1000) NULL,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """);
    }

    private void exec(String sql) {
        try {
            jdbc.execute(sql);
        } catch (Exception ex) {
            log.debug("结构升级语句已跳过：{}", ex.getMessage());
        }
    }
}

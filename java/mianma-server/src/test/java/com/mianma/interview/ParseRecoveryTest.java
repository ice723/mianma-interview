package com.mianma.interview;

import com.mianma.interview.service.ParseRecovery;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

@SpringBootTest
class ParseRecoveryTest {

    @Autowired
    ParseRecovery recovery;

    @Autowired
    JdbcTemplate jdbcTemplate;

    @Test
    void interruptedParseIsMarkedFailedOnRestart() {
        jdbcTemplate.update("INSERT INTO job_target (id, user_id, title, jd_text, status) VALUES (9, 1, '中断岗位', '熟悉 Java', 'PARSING')");
        jdbcTemplate.update("INSERT INTO repo_source (id, user_id, job_target_id, status, file_count) VALUES (9, 1, 9, 'PARSING', 0)");
        jdbcTemplate.update("INSERT INTO interview_session (id, user_id, job_target_id, repo_id, thread_id, status, current_turn, model_mode) VALUES (9, 1, 9, 9, 'iv-recover', 'SCORING', 1, 'mock')");

        int changed = recovery.recover();
        assertTrue(changed >= 3);
        assertEquals("FAILED", jdbcTemplate.queryForObject("SELECT status FROM job_target WHERE id=9", String.class));
        assertEquals(ParseRecovery.PARSE_INTERRUPTED,
                jdbcTemplate.queryForObject("SELECT error_message FROM job_target WHERE id=9", String.class));
        assertEquals("FAILED", jdbcTemplate.queryForObject("SELECT status FROM repo_source WHERE id=9", String.class));
        assertEquals("FAILED", jdbcTemplate.queryForObject("SELECT status FROM interview_session WHERE id=9", String.class));
        assertEquals(ParseRecovery.INTERVIEW_INTERRUPTED,
                jdbcTemplate.queryForObject("SELECT error_message FROM interview_session WHERE id=9", String.class));
    }
}

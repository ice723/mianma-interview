package com.mianma.interview;

import com.mianma.interview.client.AgentClient;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.springframework.http.MediaType;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;

/**
 * 回答提交后，LangGraph 恢复时会重跑 wait_answer 节点，并再次通知“第 N 轮等待回答”。
 * 这次通知不能把正在评分的场次改回“等待回答”，否则后面出题失败时页面看不出失败。
 */
@SpringBootTest
@AutoConfigureMockMvc
class ScoringResumeWaitingTest {

    @Autowired
    MockMvc mockMvc;

    @Autowired
    JdbcTemplate jdbcTemplate;

    @MockBean
    AgentClient agentClient;

    private void waiting(long id, int turn) throws Exception {
        mockMvc.perform(post("/internal/sessions/" + id + "/waiting")
                .header("X-Internal-Token", "change-me-internal-token")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"turnNo\":" + turn + ",\"question\":{\"questionText\":\"题目" + turn + "\"},\"modelMode\":\"openai\"}"))
                .andReturn();
    }

    private String status(long id) {
        return jdbcTemplate.queryForObject("SELECT status FROM interview_session WHERE id = " + id, String.class);
    }

    @Test
    void resumeRenotifyDoesNotResetScoringToWaiting() throws Exception {
        jdbcTemplate.update("MERGE INTO interview_session (id, user_id, job_target_id, repo_id, thread_id, status, current_turn, model_mode) KEY (id) VALUES (60, 1, 1, 1, 'iv-resume', 'SCORING', 1, 'openai')");
        waiting(60, 1);
        assertEquals("SCORING", status(60));

        // 评分后下一题出题失败：Python 记为失败，查询场次时应同步为失败
        when(agentClient.getInterview(anyString())).thenReturn(Map.of("status", "RUNNING", "meta", Map.of("status", "FAILED")));
        MvcResult login = mockMvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                .content("{\"username\":\"student\",\"password\":\"Student@123\"}")).andReturn();
        String body = login.getResponse().getContentAsString();
        int start = body.indexOf("\"token\":\"") + 9;
        String token = body.substring(start, body.indexOf("\"", start));
        mockMvc.perform(get("/api/interviews/60").header("Authorization", "Bearer " + token)).andReturn();
        assertEquals("FAILED", status(60));
    }

    @Test
    void nextTurnWaitingIsStillAcceptedWhileScoring() throws Exception {
        jdbcTemplate.update("MERGE INTO interview_session (id, user_id, job_target_id, repo_id, thread_id, status, current_turn, model_mode) KEY (id) VALUES (61, 1, 1, 1, 'iv-next', 'SCORING', 1, 'openai')");
        waiting(61, 2);
        assertEquals("WAITING_ANSWER", status(61));
        assertEquals(2, jdbcTemplate.queryForObject("SELECT current_turn FROM interview_session WHERE id = 61", Integer.class));
    }
}

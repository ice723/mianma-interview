package com.mianma.interview;

import com.mianma.interview.client.AgentClient;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;

/** Python 不可用或后台失败时，面试场次不能一直停在“正在开始”或“评分中”。 */
@SpringBootTest
@AutoConfigureMockMvc
class AgentFailureStateTest {

    @Autowired
    MockMvc mockMvc;

    @Autowired
    JdbcTemplate jdbcTemplate;

    @MockBean
    AgentClient agentClient;

    @Test
    void startFailureMarksSessionFailed() throws Exception {
        jdbcTemplate.update("MERGE INTO repo_source (id, user_id, job_target_id, status, file_count, local_root) KEY (id) VALUES (1, 1, 1, 'READY', 1, '/tmp/repo')");
        jdbcTemplate.update("MERGE INTO resume (id, user_id, job_target_id, content_text) KEY (id) VALUES (1, 1, 1, '简历')");
        doThrow(new IllegalStateException("智能体服务暂时不可用")).when(agentClient).startInterview(any());
        String token = login();
        mockMvc.perform(post("/api/targets/1/interviews").header("Authorization", "Bearer " + token)
                .contentType(MediaType.APPLICATION_JSON)).andReturn();
        String status = jdbcTemplate.queryForObject(
                "SELECT status FROM interview_session WHERE thread_id <> 'iv-test' ORDER BY id DESC LIMIT 1", String.class);
        assertEquals("FAILED", status);
    }

    @Test
    void agentSideFailureIsSyncedWhenViewing() throws Exception {
        jdbcTemplate.update("MERGE INTO interview_session (id, user_id, job_target_id, repo_id, thread_id, status, current_turn, model_mode) KEY (id) VALUES (50, 1, 1, 1, 'iv-sync', 'SCORING', 1, 'openai')");
        when(agentClient.getInterview(anyString())).thenReturn(Map.of("status", "RUNNING", "meta", Map.of("status", "FAILED")));
        String token = login();
        MvcResult view = mockMvc.perform(get("/api/interviews/50").header("Authorization", "Bearer " + token)).andReturn();
        assertTrue(view.getResponse().getContentAsString().contains("FAILED"));
        String status = jdbcTemplate.queryForObject("SELECT status FROM interview_session WHERE id = 50", String.class);
        assertEquals("FAILED", status);
    }

    private String login() throws Exception {
        MvcResult result = mockMvc.perform(post("/api/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"username\":\"student\",\"password\":\"Student@123\"}"))
                .andReturn();
        String body = result.getResponse().getContentAsString();
        int start = body.indexOf("\"token\":\"") + 9;
        return body.substring(start, body.indexOf("\"", start));
    }
}

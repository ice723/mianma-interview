package com.mianma.interview;

import com.mianma.interview.service.IdentifierCheck;
import com.mianma.interview.service.RepoUrlGuard;
import com.mianma.interview.service.TurnGuard;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

import java.nio.charset.StandardCharsets;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
class TurnAndIsolationTest {

    @Autowired
    MockMvc mockMvc;

    @Autowired
    JdbcTemplate jdbcTemplate;

    @Test
    void duplicateAndOutOfOrderTurns() {
        assertEquals(TurnGuard.Result.ACCEPT, TurnGuard.check(1, 1, false));
        assertEquals(TurnGuard.Result.DUPLICATE, TurnGuard.check(1, 1, true));
        assertEquals(TurnGuard.Result.OUT_OF_ORDER, TurnGuard.check(1, 2, false));
        assertEquals(TurnGuard.Result.DUPLICATE, TurnGuard.check(2, 1, true));
    }

    @Test
    void identifierCheckMarksUnknownNames() {
        var unknown = IdentifierCheck.unknown("我改了 FakeCache，并调用 ingest()", Set.of("ingest", "RagClient"));
        assertTrue(unknown.contains("FakeCache"));
        assertFalse(unknown.contains("ingest"));
    }

    @Test
    void repoUrlOnlyAllowsGithubAndGitee() {
        RepoUrlGuard.check("https://github.com/ice723/zhiqi-kb-pro");
        assertThrows(IllegalArgumentException.class, () -> RepoUrlGuard.check("https://example.com/a/b"));
        assertThrows(IllegalArgumentException.class, () -> RepoUrlGuard.check("http://github.com/a/b"));
    }

    @Test
    void userCannotReadOthersInterview() throws Exception {
        String student = login("student", "Student@123");
        String peer = login("peer", "Peer@123");

        mockMvc.perform(get("/api/interviews/1").header("Authorization", "Bearer " + student))
                .andExpect(status().isOk())
                .andExpect(result -> assertTrue(utf8(result).contains("\"code\":0")));

        MvcResult denied = mockMvc.perform(get("/api/interviews/1").header("Authorization", "Bearer " + peer))
                .andExpect(status().isOk())
                .andReturn();
        String body = utf8(denied);
        assertTrue(body.contains("面试场次不存在") || body.contains("\"code\":400"));

        MvcResult targetDenied = mockMvc.perform(get("/api/targets/1").header("Authorization", "Bearer " + peer))
                .andReturn();
        assertTrue(utf8(targetDenied).contains("目标岗位不存在"));
    }

    @Test
    void duplicateSubmitIsAcceptedOnce() throws Exception {
        String student = login("student", "Student@123");
        MvcResult outOfOrder = mockMvc.perform(post("/api/interviews/1/answers")
                        .header("Authorization", "Bearer " + student)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"turnNo\":9,\"answerText\":\"乱序\"}"))
                .andReturn();
        assertTrue(utf8(outOfOrder).contains("轮次不匹配"));

        jdbcTemplate.update("INSERT INTO interview_turn(session_id, question_id, turn_no, answer_text) VALUES (1, 1, 1, '已经交过')");
        MvcResult duplicate = mockMvc.perform(post("/api/interviews/1/answers")
                        .header("Authorization", "Bearer " + student)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"turnNo\":1,\"answerText\":\"再交一次\"}"))
                .andReturn();
        String dupBody = utf8(duplicate);
        assertTrue(dupBody.contains("\"duplicate\":true") || dupBody.contains("\"code\":0"));
        Integer count = jdbcTemplate.queryForObject("SELECT COUNT(*) FROM interview_turn WHERE session_id=1 AND turn_no=1", Integer.class);
        assertEquals(1, count);
    }

    private String utf8(MvcResult result) throws Exception {
        return result.getResponse().getContentAsString(StandardCharsets.UTF_8);
    }

    private String login(String username, String password) throws Exception {
        MvcResult result = mockMvc.perform(post("/api/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"username\":\"" + username + "\",\"password\":\"" + password + "\"}"))
                .andReturn();
        String body = result.getResponse().getContentAsString();
        int start = body.indexOf("\"token\":\"") + 9;
        int end = body.indexOf("\"", start);
        return body.substring(start, end);
    }
}

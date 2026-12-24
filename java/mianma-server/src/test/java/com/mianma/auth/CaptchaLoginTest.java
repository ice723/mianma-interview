package com.mianma.auth;

import com.mianma.auth.service.CaptchaService;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

import java.nio.charset.StandardCharsets;

import static org.junit.jupiter.api.Assertions.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
class CaptchaLoginTest {

    @Autowired
    MockMvc mockMvc;

    @Autowired
    CaptchaService captchaService;

    @Test
    void captchaEndpointIsPublicAndDoesNotReturnAnswer() throws Exception {
        MvcResult result = mockMvc.perform(get("/api/auth/captcha"))
                .andExpect(status().isOk())
                .andReturn();
        String body = utf8(result);
        assertTrue(body.contains("\"code\":0"));
        assertTrue(body.contains("\"captchaId\":"));
        assertTrue(body.contains("\"image\":"));
        assertFalse(body.contains("\"captchaCode\""));
        assertFalse(body.toLowerCase().contains("\"code\":\""));
    }

    @Test
    void refreshIssuesADifferentCaptcha() throws Exception {
        String first = utf8(mockMvc.perform(get("/api/auth/captcha")).andReturn());
        String second = utf8(mockMvc.perform(get("/api/auth/captcha")).andReturn());
        assertNotEquals(captchaId(first), captchaId(second));
    }

    @Test
    void loginSucceedsWhenUsernamePasswordAndCaptchaMatch() throws Exception {
        CaptchaService.Issued issued = captchaService.issue();
        MvcResult result = mockMvc.perform(post("/api/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(loginJson("student", "Student@123", issued.captchaId(), issued.code())))
                .andExpect(status().isOk())
                .andReturn();
        String body = utf8(result);
        assertTrue(body.contains("\"code\":0"));
        assertTrue(body.contains("\"token\":"));
        assertTrue(body.contains("\"username\":\"student\""));
    }

    @Test
    void wrongCaptchaCannotLogin() throws Exception {
        CaptchaService.Issued issued = captchaService.issue();
        MvcResult result = mockMvc.perform(post("/api/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(loginJson("student", "Student@123", issued.captchaId(), "XXXX")))
                .andReturn();
        String body = utf8(result);
        assertTrue(body.contains("验证码错误或已过期"));
        assertFalse(body.contains("\"token\":"));
    }

    @Test
    void missingCaptchaCannotLogin() throws Exception {
        MvcResult result = mockMvc.perform(post("/api/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"username\":\"student\",\"password\":\"Student@123\"}"))
                .andReturn();
        String body = utf8(result);
        assertTrue(body.contains("验证码错误或已过期"));
        assertFalse(body.contains("\"token\":"));
    }

    @Test
    void reusedCaptchaCannotLogin() throws Exception {
        CaptchaService.Issued issued = captchaService.issue();
        mockMvc.perform(post("/api/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(loginJson("student", "Student@123", issued.captchaId(), issued.code())))
                .andReturn();
        MvcResult reused = mockMvc.perform(post("/api/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(loginJson("student", "Student@123", issued.captchaId(), issued.code())))
                .andReturn();
        String body = utf8(reused);
        assertTrue(body.contains("验证码错误或已过期"));
        assertFalse(body.contains("\"token\":"));
    }

    @Test
    void wrongPasswordConsumesCaptchaAndCannotLogin() throws Exception {
        CaptchaService.Issued issued = captchaService.issue();
        MvcResult wrong = mockMvc.perform(post("/api/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(loginJson("student", "wrong-password", issued.captchaId(), issued.code())))
                .andReturn();
        String wrongBody = utf8(wrong);
        assertTrue(wrongBody.contains("用户名或密码错误"));
        assertFalse(wrongBody.contains("\"token\":"));

        MvcResult reused = mockMvc.perform(post("/api/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(loginJson("student", "Student@123", issued.captchaId(), issued.code())))
                .andReturn();
        assertTrue(utf8(reused).contains("验证码错误或已过期"));
    }

    private String loginJson(String username, String password, String captchaId, String captchaCode) {
        return "{\"username\":\"" + username + "\",\"password\":\"" + password
                + "\",\"captchaId\":\"" + captchaId + "\",\"captchaCode\":\"" + captchaCode + "\"}";
    }

    private String captchaId(String body) {
        int start = body.indexOf("\"captchaId\":\"") + 13;
        return body.substring(start, body.indexOf("\"", start));
    }

    private String utf8(MvcResult result) throws Exception {
        return result.getResponse().getContentAsString(StandardCharsets.UTF_8);
    }
}

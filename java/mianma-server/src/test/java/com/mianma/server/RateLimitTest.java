package com.mianma.server;

import com.mianma.auth.LoginTestSupport;
import com.mianma.auth.service.CaptchaService;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

import java.nio.charset.StandardCharsets;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
@TestPropertySource(properties = {
        "mianma.login-rate-limit-per-minute=2",
        "mianma.model-rate-limit-per-minute=30",
        "mianma.rate-limit-per-minute=180",
        "spring.datasource.url=jdbc:h2:mem:mianma_login_limit;MODE=MySQL;DATABASE_TO_LOWER=TRUE;CASE_INSENSITIVE_IDENTIFIERS=TRUE;DB_CLOSE_DELAY=-1"
})
class RateLimitTest {

    @Autowired
    MockMvc mockMvc;

    @Autowired
    CaptchaService captchaService;

    @Test
    void loginIsLimitedByIp() throws Exception {
        mockMvc.perform(login()).andExpect(status().isOk());
        mockMvc.perform(login()).andExpect(status().isOk());
        MvcResult blocked = mockMvc.perform(login()).andExpect(status().isTooManyRequests()).andReturn();
        assertTrue(blocked.getResponse().getContentAsString(StandardCharsets.UTF_8).contains("登录过于频繁"));
    }

    @Test
    void limiterCountsSeparately() {
        UserRateLimiter limiter = new UserRateLimiter();
        assertTrue(limiter.tryAcquire("login", "ip:1", 1));
        assertFalse(limiter.tryAcquire("login", "ip:1", 1));
        assertTrue(limiter.tryAcquire("login", "ip:2", 1));
        assertEquals(true, limiter.tryAcquire("model", "u:1", 1));
    }

    private org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder login() {
        return post("/api/auth/login")
                .contentType(MediaType.APPLICATION_JSON)
                .content(LoginTestSupport.loginBody(captchaService, "student", "Student@123"));
    }
}

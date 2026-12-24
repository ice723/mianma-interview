package com.mianma.server;

import com.mianma.auth.LoginTestSupport;
import com.mianma.auth.service.CaptchaService;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

import java.nio.charset.StandardCharsets;

import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
@TestPropertySource(properties = {
        "mianma.login-rate-limit-per-minute=20",
        "mianma.model-rate-limit-per-minute=2",
        "mianma.rate-limit-per-minute=180",
        "spring.datasource.url=jdbc:h2:mem:mianma_model_limit;MODE=MySQL;DATABASE_TO_LOWER=TRUE;CASE_INSENSITIVE_IDENTIFIERS=TRUE;DB_CLOSE_DELAY=-1"
})
class ModelRateLimitTest {

    @Autowired
    MockMvc mockMvc;

    @Autowired
    CaptchaService captchaService;

    @Test
    void modelEndpointIsLimitedByUser() throws Exception {
        String token = LoginTestSupport.login(mockMvc, captchaService, "student", "Student@123");

        mockMvc.perform(post("/api/targets").header("Authorization", "Bearer " + token));
        mockMvc.perform(post("/api/targets").header("Authorization", "Bearer " + token));
        MvcResult blocked = mockMvc.perform(post("/api/targets").header("Authorization", "Bearer " + token))
                .andExpect(status().isTooManyRequests())
                .andReturn();
        assertTrue(blocked.getResponse().getContentAsString(StandardCharsets.UTF_8).contains("过于频繁"));
    }
}

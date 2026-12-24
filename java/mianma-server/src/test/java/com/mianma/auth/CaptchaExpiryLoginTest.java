package com.mianma.auth;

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

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;

@SpringBootTest
@AutoConfigureMockMvc
@TestPropertySource(properties = {
        "mianma.captcha-ttl-seconds=1",
        "spring.datasource.url=jdbc:h2:mem:mianma_captcha_ttl;MODE=MySQL;DATABASE_TO_LOWER=TRUE;CASE_INSENSITIVE_IDENTIFIERS=TRUE;DB_CLOSE_DELAY=-1"
})
class CaptchaExpiryLoginTest {

    @Autowired
    MockMvc mockMvc;

    @Autowired
    CaptchaService captchaService;

    @Test
    void expiredCaptchaCannotLogin() throws Exception {
        CaptchaService.Issued issued = captchaService.issue();
        Thread.sleep(1200);
        MvcResult result = mockMvc.perform(post("/api/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"username\":\"student\",\"password\":\"Student@123\",\"captchaId\":\""
                                + issued.captchaId() + "\",\"captchaCode\":\"" + issued.code() + "\"}"))
                .andReturn();
        String body = result.getResponse().getContentAsString(StandardCharsets.UTF_8);
        assertTrue(body.contains("验证码错误或已过期"));
        assertFalse(body.contains("\"token\":"));
    }
}

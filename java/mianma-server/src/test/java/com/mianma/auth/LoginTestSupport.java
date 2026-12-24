package com.mianma.auth;

import com.mianma.auth.service.CaptchaService;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;

/** 测试里走真实登录接口：先向 CaptchaService 取验证码，再提交。生产接口不会返回验证码原文。 */
public final class LoginTestSupport {
    private LoginTestSupport() {
    }

    public static String loginBody(CaptchaService captchaService, String username, String password) {
        CaptchaService.Issued issued = captchaService.issue();
        return "{\"username\":\"" + username + "\",\"password\":\"" + password
                + "\",\"captchaId\":\"" + issued.captchaId()
                + "\",\"captchaCode\":\"" + issued.code() + "\"}";
    }

    public static String login(MockMvc mockMvc, CaptchaService captchaService, String username, String password)
            throws Exception {
        MvcResult result = mockMvc.perform(post("/api/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(loginBody(captchaService, username, password)))
                .andReturn();
        String body = result.getResponse().getContentAsString();
        int start = body.indexOf("\"token\":\"");
        if (start < 0) {
            throw new IllegalStateException("login failed: " + body);
        }
        start += 9;
        return body.substring(start, body.indexOf("\"", start));
    }
}

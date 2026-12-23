package com.mianma.auth.controller;

import com.mianma.auth.service.AuthService;
import com.mianma.common.api.ApiResponse;
import com.mianma.common.security.LoginUser;
import jakarta.validation.constraints.NotBlank;
import org.springframework.web.bind.annotation.*;

import java.util.Map;

@RestController
public class AuthController {
    private final AuthService authService;

    public AuthController(AuthService authService) {
        this.authService = authService;
    }

    @PostMapping("/api/auth/login")
    public ApiResponse<Map<String, Object>> login(@RequestBody LoginRequest request) {
        try {
            return ApiResponse.ok(authService.login(request.username, request.password));
        } catch (IllegalArgumentException ex) {
            return ApiResponse.fail(401, ex.getMessage());
        }
    }

    @GetMapping("/api/auth/me")
    public ApiResponse<Map<String, Object>> me(@RequestHeader(value = "Authorization", required = false) String authorization) {
        try {
            LoginUser user = authService.parse(strip(authorization));
            return ApiResponse.ok(authService.publicUser(user));
        } catch (Exception ex) {
            return ApiResponse.fail(401, "未登录或令牌无效");
        }
    }

    private String strip(String authorization) {
        if (authorization == null || !authorization.startsWith("Bearer ")) {
            throw new IllegalArgumentException("missing token");
        }
        return authorization.substring(7);
    }

    public static class LoginRequest {
        @NotBlank
        public String username;
        @NotBlank
        public String password;
    }
}

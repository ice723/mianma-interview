package com.mianma.server;

import com.mianma.common.jwt.JwtSupport;
import com.mianma.common.security.LoginUser;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.UUID;

/** 单体入口自己做 JWT 校验和内存限流，V1 不引入 Redis。 */
@Component
public class AuthRateLimitFilter extends OncePerRequestFilter {
    private final JwtSupport jwtSupport;
    private final UserRateLimiter limiter;
    private final int limitPerMinute;
    private final int loginLimitPerMinute;
    private final int modelLimitPerMinute;

    public AuthRateLimitFilter(@Value("${mianma.jwt-secret}") String secret,
                               UserRateLimiter limiter,
                               @Value("${mianma.rate-limit-per-minute:180}") int limitPerMinute,
                               @Value("${mianma.login-rate-limit-per-minute:10}") int loginLimitPerMinute,
                               @Value("${mianma.model-rate-limit-per-minute:30}") int modelLimitPerMinute) {
        this.jwtSupport = new JwtSupport(secret, 86400);
        this.limiter = limiter;
        this.limitPerMinute = limitPerMinute;
        this.loginLimitPerMinute = loginLimitPerMinute;
        this.modelLimitPerMinute = modelLimitPerMinute;
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        String path = request.getRequestURI();
        return path.startsWith("/actuator") || path.startsWith("/internal/");
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        String traceId = request.getHeader(TraceContext.HEADER);
        if (traceId == null || traceId.isBlank()) {
            traceId = UUID.randomUUID().toString().replace("-", "");
        }
        TraceContext.set(traceId);
        response.setHeader(TraceContext.HEADER, traceId);
        try {
            String path = request.getRequestURI();
            boolean login = "/api/auth/login".equals(path);
            boolean captcha = "/api/auth/captcha".equals(path) && "GET".equalsIgnoreCase(request.getMethod());
            String identity;
            HttpServletRequest effective = request;
            if (!login && !captcha) {
                String auth = request.getHeader("Authorization");
                if (auth == null || !auth.startsWith("Bearer ")) {
                    write(response, 401, "未登录");
                    return;
                }
                try {
                    LoginUser user = jwtSupport.parse(auth.substring(7));
                    identity = "u:" + user.getId();
                    effective = new UserHeaderRequest(request, user);
                } catch (Exception ex) {
                    write(response, 401, "令牌无效");
                    return;
                }
            } else {
                identity = "ip:" + request.getRemoteAddr();
            }
            if (!limiter.tryAcquire("all", identity, limitPerMinute)) {
                write(response, 429, "请求过于频繁，请稍后再试");
                return;
            }
            if (login && !limiter.tryAcquire("login", identity, loginLimitPerMinute)) {
                write(response, 429, "登录过于频繁，请稍后再试");
                return;
            }
            if (triggersModel(request) && !limiter.tryAcquire("model", identity, modelLimitPerMinute)) {
                write(response, 429, "出题或解析请求过于频繁，请稍后再试");
                return;
            }
            chain.doFilter(effective, response);
        } finally {
            TraceContext.clear();
        }
    }

    /** 这些接口会拉仓库、对照或推进面试，从而触发模型或长时间解析。 */
    static boolean triggersModel(HttpServletRequest request) {
        if (!"POST".equalsIgnoreCase(request.getMethod())) {
            return false;
        }
        String path = request.getRequestURI();
        if ("/api/targets".equals(path)) {
            return true;
        }
        if (path.startsWith("/api/targets/") && path.endsWith("/interviews")) {
            return true;
        }
        if ("/api/resumes".equals(path) || path.startsWith("/api/resumes/")) {
            return true;
        }
        if (path.startsWith("/api/weak-points/") && path.endsWith("/practice")) {
            return true;
        }
        return path.startsWith("/api/interviews/") && path.endsWith("/answers");
    }

    private void write(HttpServletResponse response, int status, String message) throws IOException {
        response.setStatus(status);
        response.setContentType(MediaType.APPLICATION_JSON_VALUE);
        response.setCharacterEncoding(StandardCharsets.UTF_8.name());
        response.getWriter().write("{\"code\":" + status + ",\"message\":\"" + message + "\"}");
    }
}

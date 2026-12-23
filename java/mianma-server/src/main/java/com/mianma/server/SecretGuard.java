package com.mianma.server;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.stereotype.Component;

/**
 * 占位密钥检查。
 * JWT_SECRET 或 INTERNAL_TOKEN 仍是 change-me 开头的占位值时：
 * - 只监听本机（127.0.0.1 / localhost / ::1）：打印警告，允许启动，方便本地演示；
 * - 监听其他地址（例如 Docker Compose 里的 0.0.0.0）：拒绝启动，避免占位密钥被外部使用。
 */
@Component
public class SecretGuard implements ApplicationRunner {
    private static final Logger log = LoggerFactory.getLogger(SecretGuard.class);

    private final String address;
    private final String jwtSecret;
    private final String internalToken;

    public SecretGuard(@Value("${server.address:127.0.0.1}") String address,
                       @Value("${mianma.jwt-secret}") String jwtSecret,
                       @Value("${mianma.internal-token}") String internalToken) {
        this.address = address;
        this.jwtSecret = jwtSecret;
        this.internalToken = internalToken;
    }

    static boolean isPlaceholder(String value) {
        return value == null || value.isBlank() || value.trim().startsWith("change-me");
    }

    static boolean isLoopback(String address) {
        if (address == null || address.isBlank()) {
            return false;
        }
        String a = address.trim();
        return a.equals("127.0.0.1") || a.equalsIgnoreCase("localhost") || a.equals("::1") || a.startsWith("127.");
    }

    static String problem(String address, String jwtSecret, String internalToken) {
        StringBuilder names = new StringBuilder();
        if (isPlaceholder(jwtSecret)) {
            names.append("JWT_SECRET");
        }
        if (isPlaceholder(internalToken)) {
            names.append(names.length() > 0 ? "、" : "").append("INTERNAL_TOKEN");
        }
        if (names.length() == 0) {
            return "";
        }
        return names + " 仍是 change-me 占位值";
    }

    @Override
    public void run(ApplicationArguments args) {
        String problem = problem(address, jwtSecret, internalToken);
        if (problem.isEmpty()) {
            return;
        }
        if (isLoopback(address)) {
            log.warn("{}。当前只监听本机地址 {}，允许继续；对外提供服务前请在 .env 里换成随机值。", problem, address);
            return;
        }
        throw new IllegalStateException(problem + "，且监听地址 " + address + " 不是本机地址，拒绝启动。请在 .env 里设置随机的 JWT_SECRET 和 INTERNAL_TOKEN。");
    }
}

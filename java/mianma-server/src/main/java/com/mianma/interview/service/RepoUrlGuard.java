package com.mianma.interview.service;

import java.net.URI;
import java.util.Locale;
import java.util.Set;

/** 仓库地址只允许 github.com / gitee.com，避免被当成任意 URL 去请求。 */
public final class RepoUrlGuard {
    private static final Set<String> HOSTS = Set.of("github.com", "www.github.com", "gitee.com", "www.gitee.com");

    private RepoUrlGuard() {}

    public static void check(String url) {
        if (url == null || url.isBlank()) {
            throw new IllegalArgumentException("请填写仓库地址或上传 zip");
        }
        URI uri;
        try {
            uri = URI.create(url.trim());
        } catch (Exception ex) {
            throw new IllegalArgumentException("仓库地址格式不正确");
        }
        if (!"https".equalsIgnoreCase(uri.getScheme())) {
            throw new IllegalArgumentException("仓库地址必须是 https");
        }
        String host = uri.getHost() == null ? "" : uri.getHost().toLowerCase(Locale.ROOT);
        if (!HOSTS.contains(host)) {
            throw new IllegalArgumentException("只允许 github.com 或 gitee.com 的公开仓库");
        }
        if (uri.getUserInfo() != null || uri.getPort() != -1) {
            throw new IllegalArgumentException("仓库地址不能带账号或自定义端口");
        }
    }
}

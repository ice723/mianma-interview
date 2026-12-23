package com.mianma.server;

import com.mianma.common.security.LoginUser;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletRequestWrapper;

import java.util.Collections;
import java.util.Enumeration;
import java.util.LinkedHashMap;
import java.util.Map;

/** 用 JWT 解析结果覆盖用户头，避免浏览器自己伪造身份。 */
public class UserHeaderRequest extends HttpServletRequestWrapper {
    private final Map<String, String> extra = new LinkedHashMap<>();

    public UserHeaderRequest(HttpServletRequest request, LoginUser user) {
        super(request);
        extra.put("X-User-Id", String.valueOf(user.getId()));
        extra.put("X-Username", user.getUsername());
        extra.put("X-Display-Name", user.getDisplayName() == null ? "" : user.getDisplayName());
        extra.put("X-User-Role", user.getRole());
    }

    @Override
    public String getHeader(String name) {
        String value = extra.get(name);
        return value != null ? value : super.getHeader(name);
    }

    @Override
    public Enumeration<String> getHeaders(String name) {
        if (extra.containsKey(name)) {
            return Collections.enumeration(Collections.singletonList(extra.get(name)));
        }
        return super.getHeaders(name);
    }
}

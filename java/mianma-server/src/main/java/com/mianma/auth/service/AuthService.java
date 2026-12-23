package com.mianma.auth.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.mianma.auth.entity.SysUser;
import com.mianma.auth.mapper.SysUserMapper;
import com.mianma.common.jwt.JwtSupport;
import com.mianma.common.security.LoginUser;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.stereotype.Service;

import java.util.LinkedHashMap;
import java.util.Map;

@Service
public class AuthService {
    private final SysUserMapper userMapper;
    private final JwtSupport jwtSupport;
    private final BCryptPasswordEncoder encoder = new BCryptPasswordEncoder();

    public AuthService(SysUserMapper userMapper,
                       @Value("${mianma.jwt-secret}") String secret,
                       @Value("${mianma.jwt-ttl-seconds:86400}") long ttl) {
        this.userMapper = userMapper;
        this.jwtSupport = new JwtSupport(secret, ttl);
    }

    public Map<String, Object> login(String username, String password) {
        SysUser user = userMapper.selectOne(new LambdaQueryWrapper<SysUser>().eq(SysUser::getUsername, username));
        if (user == null || user.getEnabled() == null || user.getEnabled() != 1
                || !encoder.matches(password, user.getPasswordHash())) {
            throw new IllegalArgumentException("用户名或密码错误");
        }
        LoginUser loginUser = toLoginUser(user);
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("token", jwtSupport.issue(loginUser));
        data.put("user", publicUser(loginUser));
        return data;
    }

    public LoginUser parse(String token) {
        return jwtSupport.parse(token);
    }

    public Map<String, Object> publicUser(LoginUser user) {
        Map<String, Object> map = new LinkedHashMap<>();
        map.put("id", user.getId());
        map.put("username", user.getUsername());
        map.put("displayName", user.getDisplayName());
        map.put("role", user.getRole());
        return map;
    }

    private LoginUser toLoginUser(SysUser user) {
        LoginUser loginUser = new LoginUser();
        loginUser.setId(user.getId());
        loginUser.setUsername(user.getUsername());
        loginUser.setDisplayName(user.getDisplayName());
        loginUser.setRole(user.getRole());
        return loginUser;
    }
}

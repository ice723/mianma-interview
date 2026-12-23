package com.mianma.auth;

import com.mianma.auth.entity.SysUser;
import com.mianma.auth.mapper.SysUserMapper;
import com.mianma.auth.service.AuthService;
import com.mianma.common.security.LoginUser;
import org.junit.jupiter.api.Test;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class AuthServiceTest {
    @Test
    void loginIssuesTokenForCorrectPassword() {
        SysUserMapper mapper = mock(SysUserMapper.class);
        SysUser user = new SysUser();
        user.setId(1L);
        user.setUsername("student");
        user.setDisplayName("练习同学");
        user.setRole("STUDENT");
        user.setEnabled(1);
        user.setPasswordHash(new BCryptPasswordEncoder().encode("Student@123"));
        when(mapper.selectOne(any())).thenReturn(user);

        AuthService service = new AuthService(mapper, "change-me-jwt-secret-at-least-32-bytes!!", 3600);
        Map<String, Object> result = service.login("student", "Student@123");
        assertNotNull(result.get("token"));
        LoginUser parsed = service.parse((String) result.get("token"));
        assertEquals("STUDENT", parsed.getRole());
    }
}

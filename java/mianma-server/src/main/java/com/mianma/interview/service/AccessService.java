package com.mianma.interview.service;

import com.mianma.interview.entity.InterviewSession;
import com.mianma.interview.entity.JobTarget;
import com.mianma.interview.mapper.InterviewSessionMapper;
import com.mianma.interview.mapper.JobTargetMapper;
import org.springframework.stereotype.Service;

/** 所有业务查询都先核对该记录属于当前用户。 */
@Service
public class AccessService {
    private final JobTargetMapper targetMapper;
    private final InterviewSessionMapper sessionMapper;

    public AccessService(JobTargetMapper targetMapper, InterviewSessionMapper sessionMapper) {
        this.targetMapper = targetMapper;
        this.sessionMapper = sessionMapper;
    }

    public JobTarget requireTarget(Long userId, Long targetId) {
        JobTarget target = targetMapper.selectById(targetId);
        if (target == null || !userId.equals(target.getUserId())) {
            throw new IllegalArgumentException("目标岗位不存在");
        }
        return target;
    }

    public InterviewSession requireSession(Long userId, Long sessionId) {
        InterviewSession session = sessionMapper.selectById(sessionId);
        if (session == null || !userId.equals(session.getUserId())) {
            throw new IllegalArgumentException("面试场次不存在");
        }
        return session;
    }
}

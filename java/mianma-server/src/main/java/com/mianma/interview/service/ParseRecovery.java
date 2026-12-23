package com.mianma.interview.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.mianma.interview.entity.InterviewSession;
import com.mianma.interview.entity.JobTarget;
import com.mianma.interview.entity.RepoSource;
import com.mianma.interview.mapper.InterviewSessionMapper;
import com.mianma.interview.mapper.JobTargetMapper;
import com.mianma.interview.mapper.RepoSourceMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.stereotype.Component;

import java.time.LocalDateTime;
import java.util.List;

/**
 * 后台解析线程不会在进程重启后自动续跑。
 * 启动时把仍停在 PARSING / STARTING / SCORING 的记录标成失败，并写明原因，避免页面一直转圈。
 */
@Component
public class ParseRecovery implements ApplicationRunner {
    private static final Logger log = LoggerFactory.getLogger(ParseRecovery.class);
    public static final String PARSE_INTERRUPTED = "服务重启时仓库解析尚未完成，请重新提交该岗位";
    public static final String INTERVIEW_INTERRUPTED = "服务重启时本轮出题或评分尚未完成，请重新开始一场面试";

    private final JobTargetMapper targetMapper;
    private final RepoSourceMapper repoMapper;
    private final InterviewSessionMapper sessionMapper;

    public ParseRecovery(JobTargetMapper targetMapper, RepoSourceMapper repoMapper,
                         InterviewSessionMapper sessionMapper) {
        this.targetMapper = targetMapper;
        this.repoMapper = repoMapper;
        this.sessionMapper = sessionMapper;
    }

    @Override
    public void run(ApplicationArguments args) {
        int changed = recover();
        if (changed > 0) {
            log.warn("启动时处理了 {} 条中断任务", changed);
        }
    }

    public int recover() {
        int changed = 0;
        List<JobTarget> targets = targetMapper.selectList(new LambdaQueryWrapper<JobTarget>()
                .eq(JobTarget::getStatus, "PARSING"));
        for (JobTarget target : targets) {
            target.setStatus("FAILED");
            target.setErrorMessage(PARSE_INTERRUPTED);
            target.setUpdatedAt(LocalDateTime.now());
            targetMapper.updateById(target);
            changed++;
        }
        List<RepoSource> repos = repoMapper.selectList(new LambdaQueryWrapper<RepoSource>()
                .in(RepoSource::getStatus, "PENDING", "PARSING"));
        for (RepoSource repo : repos) {
            repo.setStatus("FAILED");
            repo.setErrorMessage(PARSE_INTERRUPTED);
            repoMapper.updateById(repo);
            changed++;
        }
        List<InterviewSession> sessions = sessionMapper.selectList(new LambdaQueryWrapper<InterviewSession>()
                .in(InterviewSession::getStatus, "STARTING", "SCORING"));
        for (InterviewSession session : sessions) {
            session.setStatus("FAILED");
            session.setErrorMessage(INTERVIEW_INTERRUPTED);
            session.setUpdatedAt(LocalDateTime.now());
            sessionMapper.updateById(session);
            changed++;
        }
        return changed;
    }
}

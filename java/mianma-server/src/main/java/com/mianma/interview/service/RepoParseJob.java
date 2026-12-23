package com.mianma.interview.service;

import org.springframework.scheduling.annotation.Async;
import org.springframework.stereotype.Service;

/** 仓库解析放到后台线程。单独成类，避免同类内部调用让 @Async 失效。 */
@Service
public class RepoParseJob {
    private final TargetService targetService;

    public RepoParseJob(TargetService targetService) {
        this.targetService = targetService;
    }

    @Async
    public void run(Long targetId) {
        targetService.parseNow(targetId);
    }
}

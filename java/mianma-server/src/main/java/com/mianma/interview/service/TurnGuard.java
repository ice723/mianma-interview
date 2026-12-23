package com.mianma.interview.service;

/**
 * 提交回答的轮次规则。
 * 同一轮重复提交：视为已经处理过。
 * 轮次对不上：拒绝，避免跳题或乱序。
 */
public final class TurnGuard {
    private TurnGuard() {}

    public enum Result { ACCEPT, DUPLICATE, OUT_OF_ORDER }

    public static Result check(int currentTurn, Integer submittedTurn, boolean alreadySaved) {
        if (submittedTurn == null || submittedTurn <= 0) {
            return Result.OUT_OF_ORDER;
        }
        if (alreadySaved && submittedTurn <= currentTurn) {
            return Result.DUPLICATE;
        }
        if (submittedTurn != currentTurn) {
            return Result.OUT_OF_ORDER;
        }
        if (alreadySaved) {
            return Result.DUPLICATE;
        }
        return Result.ACCEPT;
    }
}

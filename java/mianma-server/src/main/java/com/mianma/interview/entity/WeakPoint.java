package com.mianma.interview.entity;

import java.time.LocalDateTime;
import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;

@TableName("weak_point")
public class WeakPoint {
    @TableId(type = IdType.AUTO)
    private Long id;
    private Long userId;
    private Long repoId;
    private String topic;
    private String pointText;
    private String codeRef;
    private Integer missCount;
    private String status;
    private java.time.LocalDateTime lastSeenAt;
    private Long jobTargetId;
    private Integer practiceCount;
    private java.math.BigDecimal lastPracticeScore;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }
    public Long getUserId() { return userId; }
    public void setUserId(Long userId) { this.userId = userId; }
    public Long getRepoId() { return repoId; }
    public void setRepoId(Long repoId) { this.repoId = repoId; }
    public String getTopic() { return topic; }
    public void setTopic(String topic) { this.topic = topic; }
    public String getPointText() { return pointText; }
    public void setPointText(String pointText) { this.pointText = pointText; }
    public String getCodeRef() { return codeRef; }
    public void setCodeRef(String codeRef) { this.codeRef = codeRef; }
    public Integer getMissCount() { return missCount; }
    public void setMissCount(Integer missCount) { this.missCount = missCount; }
    public String getStatus() { return status; }
    public void setStatus(String status) { this.status = status; }
    public LocalDateTime getLastSeenAt() { return lastSeenAt; }
    public void setLastSeenAt(LocalDateTime lastSeenAt) { this.lastSeenAt = lastSeenAt; }
    public Long getJobTargetId() { return jobTargetId; }
    public void setJobTargetId(Long jobTargetId) { this.jobTargetId = jobTargetId; }
    public Integer getPracticeCount() { return practiceCount; }
    public void setPracticeCount(Integer practiceCount) { this.practiceCount = practiceCount; }
    public java.math.BigDecimal getLastPracticeScore() { return lastPracticeScore; }
    public void setLastPracticeScore(java.math.BigDecimal lastPracticeScore) { this.lastPracticeScore = lastPracticeScore; }
}

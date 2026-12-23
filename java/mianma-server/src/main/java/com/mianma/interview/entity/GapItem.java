package com.mianma.interview.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;

@TableName("gap_item")
public class GapItem {
    @TableId(type = IdType.AUTO)
    private Long id;
    private Long jobTargetId;
    private Long requirementId;
    private String requirementText;
    private String resumeEvidence;
    private String codeEvidence;
    private String status;
    private String note;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }
    public Long getJobTargetId() { return jobTargetId; }
    public void setJobTargetId(Long jobTargetId) { this.jobTargetId = jobTargetId; }
    public Long getRequirementId() { return requirementId; }
    public void setRequirementId(Long requirementId) { this.requirementId = requirementId; }
    public String getRequirementText() { return requirementText; }
    public void setRequirementText(String requirementText) { this.requirementText = requirementText; }
    public String getResumeEvidence() { return resumeEvidence; }
    public void setResumeEvidence(String resumeEvidence) { this.resumeEvidence = resumeEvidence; }
    public String getCodeEvidence() { return codeEvidence; }
    public void setCodeEvidence(String codeEvidence) { this.codeEvidence = codeEvidence; }
    public String getStatus() { return status; }
    public void setStatus(String status) { this.status = status; }
    public String getNote() { return note; }
    public void setNote(String note) { this.note = note; }
}

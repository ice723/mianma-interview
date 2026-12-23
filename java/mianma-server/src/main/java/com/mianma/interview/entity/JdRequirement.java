package com.mianma.interview.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;

@TableName("jd_requirement")
public class JdRequirement {
    @TableId(type = IdType.AUTO)
    private Long id;
    private Long jobTargetId;
    private String text;
    private String category;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }
    public Long getJobTargetId() { return jobTargetId; }
    public void setJobTargetId(Long jobTargetId) { this.jobTargetId = jobTargetId; }
    public String getText() { return text; }
    public void setText(String text) { this.text = text; }
    public String getCategory() { return category; }
    public void setCategory(String category) { this.category = category; }
}

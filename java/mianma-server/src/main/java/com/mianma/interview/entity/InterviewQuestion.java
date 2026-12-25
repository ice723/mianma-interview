package com.mianma.interview.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;

@TableName("interview_question")
public class InterviewQuestion {
    @TableId(type = IdType.AUTO)
    private Long id;
    private Long sessionId;
    private Integer turnNo;
    private Integer parentTurn;
    private String questionText;
    private String codeRefs;
    private String snippet;
    private String rubricJson;
    private String topic;
    private Integer isFollowup;
    private String questionKind;
    private String stage;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }
    public Long getSessionId() { return sessionId; }
    public void setSessionId(Long sessionId) { this.sessionId = sessionId; }
    public Integer getTurnNo() { return turnNo; }
    public void setTurnNo(Integer turnNo) { this.turnNo = turnNo; }
    public Integer getParentTurn() { return parentTurn; }
    public void setParentTurn(Integer parentTurn) { this.parentTurn = parentTurn; }
    public String getQuestionText() { return questionText; }
    public void setQuestionText(String questionText) { this.questionText = questionText; }
    public String getCodeRefs() { return codeRefs; }
    public void setCodeRefs(String codeRefs) { this.codeRefs = codeRefs; }
    public String getSnippet() { return snippet; }
    public void setSnippet(String snippet) { this.snippet = snippet; }
    public String getRubricJson() { return rubricJson; }
    public void setRubricJson(String rubricJson) { this.rubricJson = rubricJson; }
    public String getTopic() { return topic; }
    public void setTopic(String topic) { this.topic = topic; }
    public Integer getIsFollowup() { return isFollowup; }
    public void setIsFollowup(Integer isFollowup) { this.isFollowup = isFollowup; }
    public String getQuestionKind() { return questionKind; }
    public void setQuestionKind(String questionKind) { this.questionKind = questionKind; }
    public String getStage() { return stage; }
    public void setStage(String stage) { this.stage = stage; }
}

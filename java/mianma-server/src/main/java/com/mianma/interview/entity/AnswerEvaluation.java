package com.mianma.interview.entity;

import java.math.BigDecimal;
import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;

@TableName("answer_evaluation")
public class AnswerEvaluation {
    @TableId(type = IdType.AUTO)
    private Long id;
    private Long turnId;
    private String status;
    private java.math.BigDecimal score;
    private String grade;
    private String coveredPoints;
    private String missedPoints;
    private String incorrectClaims;
    private String unknownIdentifiers;
    private String commentText;
    private String referenceAnswer;
    private String improvement;
    private String questionKind;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }
    public Long getTurnId() { return turnId; }
    public void setTurnId(Long turnId) { this.turnId = turnId; }
    public String getStatus() { return status; }
    public void setStatus(String status) { this.status = status; }
    public BigDecimal getScore() { return score; }
    public void setScore(BigDecimal score) { this.score = score; }
    public String getGrade() { return grade; }
    public void setGrade(String grade) { this.grade = grade; }
    public String getCoveredPoints() { return coveredPoints; }
    public void setCoveredPoints(String coveredPoints) { this.coveredPoints = coveredPoints; }
    public String getMissedPoints() { return missedPoints; }
    public void setMissedPoints(String missedPoints) { this.missedPoints = missedPoints; }
    public String getIncorrectClaims() { return incorrectClaims; }
    public void setIncorrectClaims(String incorrectClaims) { this.incorrectClaims = incorrectClaims; }
    public String getUnknownIdentifiers() { return unknownIdentifiers; }
    public void setUnknownIdentifiers(String unknownIdentifiers) { this.unknownIdentifiers = unknownIdentifiers; }
    public String getCommentText() { return commentText; }
    public void setCommentText(String commentText) { this.commentText = commentText; }
    public String getReferenceAnswer() { return referenceAnswer; }
    public void setReferenceAnswer(String referenceAnswer) { this.referenceAnswer = referenceAnswer; }
    public String getImprovement() { return improvement; }
    public void setImprovement(String improvement) { this.improvement = improvement; }
    public String getQuestionKind() { return questionKind; }
    public void setQuestionKind(String questionKind) { this.questionKind = questionKind; }
}

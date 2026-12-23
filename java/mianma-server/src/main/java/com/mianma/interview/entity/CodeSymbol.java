package com.mianma.interview.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;

@TableName("code_symbol")
public class CodeSymbol {
    @TableId(type = IdType.AUTO)
    private Long id;
    private Long repoId;
    private String filePath;
    private String symbolKind;
    private String symbolName;
    private Integer startLine;
    private Integer endLine;
    private String annotations;
    private String language;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }
    public Long getRepoId() { return repoId; }
    public void setRepoId(Long repoId) { this.repoId = repoId; }
    public String getFilePath() { return filePath; }
    public void setFilePath(String filePath) { this.filePath = filePath; }
    public String getSymbolKind() { return symbolKind; }
    public void setSymbolKind(String symbolKind) { this.symbolKind = symbolKind; }
    public String getSymbolName() { return symbolName; }
    public void setSymbolName(String symbolName) { this.symbolName = symbolName; }
    public Integer getStartLine() { return startLine; }
    public void setStartLine(Integer startLine) { this.startLine = startLine; }
    public Integer getEndLine() { return endLine; }
    public void setEndLine(Integer endLine) { this.endLine = endLine; }
    public String getAnnotations() { return annotations; }
    public void setAnnotations(String annotations) { this.annotations = annotations; }
    public String getLanguage() { return language; }
    public void setLanguage(String language) { this.language = language; }
}

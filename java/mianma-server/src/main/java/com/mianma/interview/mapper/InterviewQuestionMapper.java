package com.mianma.interview.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.mianma.interview.entity.InterviewQuestion;
import org.apache.ibatis.annotations.Mapper;

@Mapper
public interface InterviewQuestionMapper extends BaseMapper<InterviewQuestion> {
}

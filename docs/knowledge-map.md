# 考点对照

这份表按当前代码整理，用来准备面试问答。路径和名称以仓库里的实现为准。

## LangGraph 状态流转与暂停恢复

- 对应代码：`agent/app/graph.py` 的 `build_graph`、`ask`、`wait_answer`、`grade`、`route_after_grade`；`agent/app/runtime.py` 的 `start_interview`、`resume_interview`、`_execute`
- 为什么这样做：一场面试要在每道题后停下来等回答。`interrupt()` 把状态写入 SQLite checkpoint。恢复时用 `Command(resume=...)` 把回答交回去。
- 已知局限：`interrupt` 恢复时，当前节点会从头执行，所以暂停前的写库必须按轮次做成幂等。checkpoint 在本机 SQLite，没有做多实例共享。

## 幻觉控制

- 对应代码：`agent/app/cite.py` 的 `validate_refs`、`validate_missing_topic`；`agent/app/interview_logic.py` 的 `generate_question`；`agent/app/answer_guard.py` 的 `enforce_answer_evidence`；`agent/app/identifiers.py` 的 `check_identifiers`；`java/mianma-server/src/main/java/com/mianma/interview/service/IdentifierCheck.java`
- 为什么这样做：模型可能引用不存在的文件、行号或类名。程序按索引核对，不通过就不把题目发给用户。索引里没有的主题不能拿无关代码充数。评分时再检查回答里的类名和方法名，并排除只复述题目的回答。
- 已知局限：索引本身是语法解析结果，解析失败的文件会提示，但其中漏掉的符号仍会被当成不存在。普通英文单词不会被当成伪造类名。

## 结构化输出校验与重试

- 对应代码：`agent/app/schema.py` 的 `check_question`、`check_evaluation`、`check_followup`、`check_gap`、`check_jd`；`agent/app/llm.py` 的 `chat_json`、`extract_json`
- 为什么这样做：模型即使返回了 JSON，也可能缺字段。缺字段就重试，最多 3 次，避免半截结果进入出题或评分。
- 已知局限：mock 模式不走真实模型，这条校验只在真实模型路径上生效。重试仍失败时，真实模型模式下 JD 拆条和对照会直接报错，目标标记为失败；面试中出题失败会让本场面试标记为失败，不会悄悄换成规则结果。评分失败时该轮记为无法评分，不计 0 分。只有题目引用的文件、行号校验多次不通过时，才由程序按索引里的真实符号出题。

## 幂等与并发控制

- 对应代码：`java/mianma-server/src/main/java/com/mianma/interview/service/TurnGuard.java`；`InterviewService.submit`、`InterviewService.onWaiting`；`sql/01-init.sql` 里 `interview_turn` 和 `interview_question` 的 `uk_session_turn`；`agent/app/runtime.py` 的按 `thread_id` 加锁
- 为什么这样做：用户可能双击提交，刷新后再交一次，或者交错轮次。同一轮只保存一次，轮次不对就拒绝。Python 侧同一场面试同时只跑一条执行路径。
- 已知局限：Java 的轮次判断和插入之间仍靠数据库唯一约束兜底。Python 锁只在单个 Agent 进程内有效。

## 异步任务

- 对应代码：`java/mianma-server/src/main/java/com/mianma/interview/service/RepoParseJob.java` 的 `run`；`TargetService.create`、`TargetService.parseNow`；`ParseRecovery.java` 的 `recover`
- 为什么这样做：拉仓库和建索引比较慢，创建岗位后立刻返回，状态先记为 PARSING。V1 不用消息队列，用后台线程即可。
- 已知局限：进程重启后，原来的后台线程不会自动续跑。`ParseRecovery` 会把仍为 PARSING、STARTING、SCORING 的记录标成 FAILED，并写明原因，需要用户重新提交或重新开始。等待回答中的面试不走这条失败标记，仍靠 checkpoint 恢复。

## 登录验证码

- 对应代码：`java/mianma-server/src/main/java/com/mianma/auth/service/CaptchaService.java` 的 `issue`、`consume`；`AuthController.java` 的 `captcha`、`login`；`frontend/src/views/LoginView.vue`
- 为什么这样做：验证码由后端生成图片并保存，登录时先校验再比对密码。校验后立刻作废，默认 120 秒过期。接口只返回编号和图片，不返回验证码原文。
- 已知局限：验证码存在单个 Java 进程内，重启后失效，需要重新获取。

## 限流

- 对应代码：`java/mianma-server/src/main/java/com/mianma/server/UserRateLimiter.java` 的 `tryAcquire`；`AuthRateLimitFilter.java` 的 `doFilterInternal`、`triggersModel`
- 为什么这样做：登录按 IP 限制，避免反复撞库。创建岗位、开始面试、提交回答会触发解析或模型调用，按用户限制。单机内存计数，不引入 Redis。
- 已知局限：计数在单个 Java 进程内，重启后清零。固定窗口在分钟交界处可能放过接近两倍的请求。

## 超时与熔断降级

- 对应代码：`java/mianma-server/src/main/java/com/mianma/interview/client/AgentGuard.java` 的 `read`、`write`；`AgentClient.java` 的 `health`、`parseRepo`、`resume`、`connectionFailed`；`application.yml` 里 Feign 的 `connectTimeout` 和 `readTimeout`
- 为什么这样做：Python 解析和评分可能较慢，所以读超时放宽到 180 秒，连接超时 3 秒。连续失败后熔断，避免继续打到已经不可用的服务。健康检查和查询面试快照属于读操作，失败可以重试。解析、开始面试、提交回答属于写操作，不重试；只有连接根本没建立时，才改走同一地址的兜底 HTTP。
- 已知局限：熔断状态在单个 Java 进程内。超时后如果 Python 其实已经收到写请求，Java 不会自动再发一次，调用方会看到失败，需要按页面状态决定是否重试。

## 用户数据隔离

- 对应代码：`java/mianma-server/src/main/java/com/mianma/interview/service/AccessService.java` 的 `requireTarget`、`requireSession`；`InterviewService.view`、`TargetService.detail`
- 为什么这样做：岗位、面试和报告都带 `user_id`。查询前核对当前登录用户，对不上就当作不存在。
- 已知局限：V1 只有登录用户这一种角色，没有做多租户 RBAC。内部回调接口靠内部令牌，不走用户 JWT。

## 结构索引

- 对应代码：`agent/app/index_java.py` 的 `parse_java_file`；`agent/app/index_python.py` 的 `parse_python`；`agent/app/index_build.py` 的 `build_index`
- 为什么这样做：题目和评分都依赖准确行号。Java 用 tree-sitter 语法树，Python 用标准库 `ast`。解析失败的文件记入 `parse_errors`，对照页提示。
- 已知局限：这不是完整编译器，也不做类型检查。语法错误的文件只能保留已经识别到的部分。

## 评分和总分

- 对应代码：`agent/app/answer_guard.py` 的 `residual_answer`、`enforce_answer_evidence`；`agent/app/score.py` 的 `score_answer`、`session_total`、`TOTAL_RULE`
- 为什么这样做：复述题目不能算讲清代码。总分是各轮得分的加权平均，普通题权重 1，追问权重 0.5。
- 已知局限：规则检查能挡住抄题和空话，但不能代替人工判断一段具体说明是否真的讲对了代码。

## 没有放进本项目的考点

向量检索、重排、多租户 RBAC 由另一个项目承担。这里用结构化索引定位代码，不引入向量库。

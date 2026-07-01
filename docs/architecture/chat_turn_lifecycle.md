# Chat turn 生命周期

本文档记录当前聊天请求从 API 进入到返回结果的应用层生命周期，用于指导后续拆分 `ChatService`。

## 非流式请求

```text
API
  -> ChatService.send_message
  -> ChatTurnPreparer.prepare(commit_after_prepare=False)
      -> build_execution_request
      -> ensure_session
      -> persist_user_message
  -> NonStreamTurnOrchestrator.run
      -> ConversationGraph.run_turn
      -> SessionRepository.update_timestamp
      -> db_session.commit
      -> save_checkpoint_safely
      -> OpenAICompatService.build_chat_completion_response
```

事务边界：

- 准备阶段不提交。
- Graph 成功后统一提交用户消息和会话更新时间。
- Graph 或提交过程失败时 rollback。
- checkpoint 在数据库事务提交后保存，失败只记录日志，不影响主响应。

## 流式请求

```text
API
  -> ChatService.stream_message
  -> ChatTurnPreparer.prepare(commit_after_prepare=True)
      -> build_execution_request
      -> ensure_session
      -> persist_user_message
      -> db_session.commit
  -> ChatService._consume_graph_events
      -> ConversationGraph.stream_events
      -> stream chunk builder
      -> final_result tail补发
      -> final DONE
  -> SessionRepository.update_timestamp
  -> db_session.commit
  -> save_checkpoint_safely
```

事务边界：

- 准备阶段会先提交用户消息。
- 流式 Graph 成功后再次提交会话更新时间。
- 流式过程中如果首个 payload 前失败，异常继续向外抛出。
- 流式过程中如果已输出 payload 后失败，返回 SSE 错误 payload 和 `[DONE]`。

## 当前已拆出的边界

`ChatTurnPreparer` 已经从 `ChatService` 中拆出，负责：

- request id 生成。
- OpenAI-compatible 请求到 `ChatExecutionRequest` 的转换。
- session 解析或创建。
- 用户消息持久化。
- 准备阶段事务提交策略。

`ChatResultCommitter` 已经从 `ChatService` 中拆出，负责：

- 成功 turn 的 session timestamp 更新。
- 数据库事务提交。
- 返回提交阶段耗时，供调用方记录日志。

`NonStreamTurnOrchestrator` 已经从 `ChatService` 中拆出，负责：

- 非流式 `ConversationGraph.run_turn` 调用。
- 成功 turn 的 commit / checkpoint 编排。
- 非流式完成日志。
- 最终 OpenAI-compatible 响应构建。

`ChatTurnObserver` 已经从两个 orchestrator 中抽出，负责：

- 统一 turn 完成日志字段。
- 收敛 non-stream / stream 共同的 request/session/duration/finish_reason 观测项。
- 为后续 metrics / tracing 保留稳定落点。

`StreamResponseBuilder` 已经从 `ChatService` 中拆出，负责：

- 维护流式输出状态。
- 处理 graph node enter / exit。
- 过滤 tool_node 推理文本，只保留必要 tool_calls。
- 将 `AIMessageChunk` 转换为 OpenAI-compatible SSE payload。
- 从 root graph output 中提取 `final_result` 和 `checkpoint_payload`。
- 在流结束时补发 `final_result` 中尚未输出的尾部内容。

`AgentRunner` 已经从 `ChatService` 中拆出，负责：

- 非流式 `ConversationGraph.run_turn` 调用。
- 流式 `ConversationGraph.stream_events` 调用。
- checkpoint 保存调用。

当前 `AgentRunner` 是无状态边界，调用时显式传入 `conversation_graph`。
这样可以保持现有测试中替换 `service._conversation_graph` 的兼容性。

checkpoint 保存暂时仍保留在 `ChatService._save_checkpoint_safely`，因为它依赖当前
`ConversationGraph` 实例，后续可在拆 `AgentRunner` 或 checkpoint adapter 时继续迁移。

`ChatService` 暂时继续保留兼容委托方法：

- `_prepare_chat_execution`
- `_build_execution_request`
- `_ensure_session`
- `_persist_user_message`
- `_generate_identifier`

这些方法用于保护现有单测和调用方式，后续可以在完成外部调用迁移后删除。

## 下一批建议拆分边界

1. checkpoint adapter
   - 从 `ChatService._save_checkpoint_safely` 继续下沉。
   - 避免 checkpoint 保存仍挂在 service facade 上。

2. `AgentState` contract
   - 固化节点状态字段写入方、读取方和生命周期。

3. turn metrics / tracing
   - 基于 `ChatTurnObserver` 接入更稳定的计数、耗时和 trace 边界。

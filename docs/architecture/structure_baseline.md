# 结构治理基线

本文档记录当前项目进入结构重构前的事实基线，用于后续按阶段拆分时对照。

目标不是证明当前结构合理，而是先让系统“可观察、可验证、可拆”：

- 可观察：明确大文件、核心调用链、模块职责和耦合热点。
- 可验证：用测试保护现有入口和节点契约，避免重构时行为失控。
- 可拆：优先识别可以抽成 facade、policy、domain service、adapter 的位置。

## 当前核心链路

当前主链路可以概括为：

```text
FastAPI API
  -> ChatService
  -> ConversationGraph
  -> PlannerNode
  -> ArgumentNode
  -> SchedulerNode
  -> RouterNode
  -> 业务执行节点
  -> AnswerNode
  -> MemoryNode
  -> ChatService 持久化 / streaming 返回
```

主要入口：

- `app/main.py`：创建 FastAPI 应用并注册路由。
- `app/api/v1/chat.py`：原生聊天 API。
- `app/api/openai_compat.py`：OpenAI-compatible API。
- `app/services/chat_service.py`：聊天应用编排入口。
- `app/agent/graph.py`：LangGraph 编排入口。

## 当前超大文件基线

以下文件是当前结构治理的重点对象。后续改动应优先减少这些文件的职责，而不是继续追加业务逻辑。

| 文件 | 当前行数级别 | 当前主要职责 | 治理方向 |
|---|---:|---|---|
| `app/agent/planner.py` | 2020+ | 意图识别、业务规则、计划生成、兜底策略 | 继续拆为 planning facade、intent classifier、policy、plan builder |
| `app/agent/planning/execution_plan_finalization_policy.py` | 50- | 基于 steps / primary_category / requested_tools 统一组装最终 `ExecutionPlan` | 后续可继续吸收更多 fallback/LLM 共用 finalize 规则 |
| `app/agent/planning/execution_plan_logging_policy.py` | 50- | `ExecutionPlan` 日志序列化与格式化 | 后续与 planner payload extract / error mapping 一起收敛为 planner IO policy |
| `app/agent/planning/planner_message_policy.py` | 30- | planner LLM 输入消息构造 | 后续若要重新引入 recent history，可在此处扩展而不回流到 `PlannerService` |
| `app/agent/planning/planner_payload_policy.py` | 40- | planner LLM 返回 JSON payload 提取与解析错误映射 | 后续可继续收敛 reasoning / raw response 调试辅助 |
| `app/agent/planning/primary_category_policy.py` | 240+ | 主分类推导、网络报表纠偏、planner 分类上下文解析 | 后续继续把 policy / report / traffic 的分类分支拆成更细粒度 classifier |
| `app/agent/planning/fallback_plan_policy.py` | 60- | LLM planner 失败时的 fallback plan 组合 | 后续与 LLM 解析后的 plan composition 统一为单一 assembler |
| `app/agent/planning/llm_plan_assembly_policy.py` | 100+ | LLM steps 采纳 / 重建、answer metadata 回填、clarification 归一 | 后续继续把 payload extract / parse 错误映射一并外提 |
| `app/agent/planning/step_building_policy.py` | 250+ | 稳定规则计划构建，按主分类生成 tool/route/traffic/service/report/answer 步骤组合 | 后续继续把 route/policy/report 的目标文案与依赖规则拆成更小的 builder/policy |
| `app/agent/planning/traffic_metadata_policy.py` | 250+ | traffic step metadata 归一化、收费站目录回填、道路编号/名称规整 | 后续继续把 traffic metadata 推导与 infer metadata 解耦 |
| `app/agent/planning/step_metadata_inference_policy.py` | 160- | step metadata 推导，按 executor 归并 route/traffic/service/rag/report/tool/answer 的 metadata 规则 | 后续继续把 service/policy/report 细分规则下沉到独立 inference policy |
| `app/agent/planning/step_contract_policy.py` | 170+ | LLM steps 规整、executor/布尔规整、answer 依赖补齐、步骤重建判定 | 后续继续把 step rebuild 与 fallback plan 边界外提 |
| `app/agent/nodes/traffic_node.py` | 1200+ | 路况节点、业务过滤、工具调用结果处理、文本组织 | 下沉到 `domain/traffic`，Node 只保留编排 |
| `app/agent/nodes/answer_node.py` | 1200+ | 上下文拼接、Prompt 选择、LLM 调用、后处理 | 拆为 answering service、context assembler、prompt selector |
| `app/clients/llm_client.py` | 990+ | LLM Provider、streaming、异常转换、日志、兼容逻辑 | 拆为 LLM adapter、streaming、errors、usage |
| `app/agent/argument_resolver.py` | 240+ | 参数解析编排与 facade 委托 | 继续只保留 facade，后续考虑再拆公共 adapter / validator |
| `app/agent/argument_step_builder.py` | 260+ | 参数步骤构建、planner metadata 合并、兜底 step 生成 | 后续可继续拆为 route merge / traffic merge / fallback builder |
| `app/agent/facility_catalog.py` | 830+ | 设施目录加载、索引、匹配 | 拆为 domain facility catalog、index、matcher |
| `app/agent/nodes/route_node.py` | 710+ | 路线节点、参数整理、上下文生成 | 下沉到 `domain/route` |
| `app/agent/network_report_renderer.py` | 750+ | 路网报告渲染 | 迁移到 `domain/report` renderer |
| `app/services/chat_service.py` | 190+ | API 应用编排、Graph 调用入口 | 继续只保留 facade，后续再收敛日志/依赖装配 |
| `app/application/chat/non_stream_turn_orchestrator.py` | 70+ | 非流式图执行、成功提交、checkpoint、最终响应构建 | 后续可继续抽统一 turn logger / metrics |
| `app/application/chat/stream_turn_orchestrator.py` | 160+ | 流式事件消费、流式事务提交、SSE 错误兜底 | 后续可继续抽统一 turn logger / metrics |
| `app/application/chat/turn_observer.py` | 50- | turn 完成日志字段收敛、stream/non-stream 统一观测边界 | 后续可继续接 metrics / tracing |
| `app/mcp/manager.py` | 650+ | MCP 配置、发现、调用、上下文注入、错误处理 | 拆为 discovery、executor、transport manager、prompt context |
| `app/agent/nodes/tool_node.py` | 600+ | 工具绑定、模型工具循环、MCP 工具执行、结果归一 | 拆为 tool executor、schema validator、result normalizer |
| `app/agent/nodes/report_node.py` | 590+ | 报告节点、业务数据聚合、报告上下文 | 下沉到 `domain/report` |
| `app/agent/context_builder.py` | 600+ | 历史、知识、工具、业务上下文组装 | 拆为 context assembler 子模块 |
| `app/agent/nodes/service_node.py` | 520+ | 服务区节点、设施匹配、上下文组织 | 下沉到 `domain/facility` |
| `app/services/openai_compat_service.py` | 500+ | OpenAI-compatible 编排、工具调用、响应转换 | 与 chat application service 边界对齐 |

## 当前模块职责判断

### API 层

位置：

- `app/api/`
- `app/api/v1/`

职责：

- HTTP 请求和响应。
- FastAPI dependency。
- 路由注册。

治理要求：

- 不应直接承载 Agent 决策。
- 不应直接访问 LLM、RAGFlow、MCP client。

### Application 层

当前位置：

- `app/application/chat/turn_preparer.py`
- `app/application/chat/agent_runner.py`
- `app/application/chat/result_committer.py`
- `app/application/chat/non_stream_turn_orchestrator.py`
- `app/application/chat/stream_response_builder.py`
- `app/application/chat/stream_turn_orchestrator.py`
- `app/application/chat/turn_observer.py`
- `app/services/chat_service.py`
- `app/services/openai_compat_service.py`

问题：

- `ChatTurnPreparer` 已从 `ChatService` 中拆出，负责请求准备阶段。
- `AgentRunner` 已从 `ChatService` 中拆出，负责 Agent 图调用边界。
- `ChatResultCommitter` 已从 `ChatService` 中拆出，负责成功 turn 的 session timestamp 和事务提交。
- `NonStreamTurnOrchestrator` 已从 `ChatService` 中拆出，负责非流式图执行、提交、checkpoint 和响应构建。
- `StreamResponseBuilder` 已从 `ChatService` 中拆出，负责 LangGraph stream event 到 OpenAI-compatible SSE 的转换。
- `StreamTurnOrchestrator` 已从 `ChatService` 中拆出，负责 LangGraph 流式事件消费、SSE 输出、流式提交和 checkpoint 兜底。
- `ChatTurnObserver` 已从 orchestrator 中抽出，负责统一 non-stream / stream 的完成日志字段。
- `ChatService` 已进一步缩成薄 facade，流式和非流式 turn 编排都已下沉到 application orchestrator。
- 流式、非流式、消息持久化、Graph 调用和 OpenAI 兼容逻辑边界不清。

优先治理方向：

- 继续拆聊天 turn 生命周期外壳。
- 保持 API 行为不变。

### Agent 编排层

位置：

- `app/agent/graph.py`
- `app/agent/state.py`
- `app/agent/planner.py`
- `app/agent/argument_step_builder.py`
- `app/agent/argument_resolution/route_rules.py`
- `app/agent/argument_resolution/traffic_rules.py`
- `app/agent/argument_resolution/service_rules.py`
- `app/agent/argument_resolution/support_rules.py`
- `app/agent/planning/route_policy.py`
- `app/agent/planning/execution_policy.py`
- `app/agent/scheduler.py`
- `app/agent/router.py`
- `app/agent/nodes/`

问题：

- `route_policy.py` 已从 `planner.py` 中拆出，负责推荐技术路由映射。
- `execution_policy.py` 已从 `planner.py` 中拆出，负责执行模式推导。
- `step_building_policy.py` 已从 `planner.py` 中拆出，负责稳定规则计划生成，统一 tool / route / traffic / service / report / answer 步骤组合。
- `execution_plan_finalization_policy.py` 已从 `planner.py` / fallback 链路中拆出，负责基于 steps、分类和 requested_tools 统一组装最终 `ExecutionPlan`。
- `execution_plan_logging_policy.py` 已从 `planner.py` 中拆出，负责 `ExecutionPlan` 的日志序列化与格式化。
- `planner_message_policy.py` 已从 `planner.py` 中拆出，负责 planner LLM 输入消息构造。
- `planner_payload_policy.py` 已从 `planner.py` 中拆出，负责 planner LLM 返回 JSON payload 提取与解析错误映射。
- `primary_category_policy.py` 已从 `planner.py` 中拆出，负责主分类推导、主分类纠偏和 planner 分类上下文解析。
- `app/agent/answering/context_assembler.py` 已从 `answer_node.py` 中拆出，负责 recent history 加载、PreparedContext 组装以及 executor results compact/context 文本构造。
- `app/agent/answering/message_utils.py` 已从 `answer_node.py` 中拆出，负责 `AIMessage` 文本/推理/tool_calls 归一化与 network report summary 文本清洗。
- `app/agent/answering/network_report_policy.py` 已从 `answer_node.py` 中拆出，负责 network report render probe、LLM summary 组装和最终 completion 结果拼装。
- `app/agent/answering/completion_policy.py` 已从 `answer_node.py` 中拆出，负责普通回答路径的流式 completion 执行与空响应/纯 reasoning 校验。
- `app/agent/answering/persistence_policy.py` 已从 `answer_node.py` 中拆出，负责 assistant/tool_calls 持久化、final result 落库和 `ChatTurnResult` 组装。
- `app/agent/answering/prompt_policy.py` 已从 `answer_node.py` 中拆出，负责 topic 识别、prompt name 选择、instruction builder、query heuristics 与 route policy fee guardrail。
- `app/agent/answering/state_policy.py` 已从 `answer_node.py` 中拆出，负责 report context token budget、network report 最小上下文准备、执行请求重建、工具调用提取和 summary 判定等 state access/转换逻辑。
- `fallback_plan_policy.py` 已从 `planner.py` 中拆出，负责 LLM planner 失败时的 fallback plan 组合。
- `llm_plan_assembly_policy.py` 已从 `planner.py` 中拆出，负责 LLM steps 采纳/重建、answer metadata 回填和 clarification 归一。
- `traffic_metadata_policy.py` 已从 `planner.py` 中拆出，负责 traffic metadata 归一化、收费站目录映射回填和道路编号/名称字段规整。
- `step_metadata_inference_policy.py` 已从 `planner.py` 中拆出，负责按 executor 推导 step metadata，并统一 route/traffic/service/rag/report/tool/answer 的 metadata 入口。
- `step_contract_policy.py` 已从 `planner.py` 中拆出，负责 LLM steps 规整、answer 依赖补齐和步骤重建判定。
- `route_rules.py` 已从 `argument_resolver.py` 中拆出，负责 OD 提取、地名清洗、非地名过滤和出行方式推断。
- `traffic_rules.py` 已从 `argument_resolver.py` 中拆出，负责路况目标归一、道路提取、时间范围推断和路况参数构建。
- `service_rules.py` 已从 `argument_resolver.py` 中拆出，负责服务区命名提取、关键词推断和服务区参数构建。
- `support_rules.py` 已从 `argument_resolver.py` 中拆出，负责政策前缀清洗、参考答案提取和 report/policy 参数构建。
- `argument_step_builder.py` 已从 `ArgumentNode` 中拆出，负责 step arguments 构建、planner metadata 合并和 fallback step 生成。
- 结构守护测试已记录 Planner / ArgumentResolver 当前重复方法基线，后续只允许减少，不允许新增。
- `PlannerService` 中多批被后续同名方法覆盖的 OD/focus/category 死代码已删除，重复方法数量已减少。
- 当前 `PlannerService` 重复方法定义已清零。
- 当前 `ArgumentResolver` 重复方法定义已清零。
- Planner 和 Node 中混入大量领域规则。
- AgentState 字段被多个节点隐式读写。
- 节点既做编排，又做业务判断和文本组织。
- `ArgumentNode` 已缩成薄 facade，主要负责把 state 交给 resolver / step builder，再回写 need_clarification。

当前 AgentState 高耦合字段事实：

- `execution_plan` 当前被 `argument_step_builder.py`、`router.py`、`scheduler.py`、`answer_node.py` 和 `state.py` 辅助函数多处读取。
- `step_results` 当前被 `traffic_node.py`、`service_node.py`、`scheduler.py`、`answer_node.py` 和 `state.py` 辅助函数多处读取。
- `prepared_context` 当前主要由 `answer_node.py` 写入/复用，并被 `tool_node.py` 消费。
- `current_step_id` 当前被 `scheduler_node.py` 写入后，被 `answer_node.py`、`tool_node.py`、`mcp_node.py` 和 `state.py` 辅助函数读取。
- `scheduled_route` 当前被 `scheduler_node.py` 写入后，被 `router.py` 和 `answer_node.py` 多处读取。
- 当前 `AnswerNode` 已把 state access、context assembly、prompt selection、network report render/postprocess、message utils、streaming completion orchestration 和 persistence 全部拆入 `app/agent/answering/`。`answer_node.py` 已退化为以分支编排和 facade 为主的薄节点，下一阶段更适合转向清理现有 9 个语义基线问题，或切回其它热点模块继续按同样方式治理。

当前已落地的第一批 AgentState contract helper：

- `get_execution_plan`
- `build_planner_state_update`
- `get_scheduled_route`
- `get_current_step_id`
- `build_scheduled_execution_state_update`
- `get_step_results_mapping`
- `get_prepared_context`

当前已接入这些 helper 的模块：

- `planner_node.py`
- `scheduler_node.py`
- `router.py`
- `scheduler.py`
- `argument_step_builder.py`

当前 contract 清理事实：

- `PlannerNode` 已移除未在 `AgentState` 中声明、且无消费方的临时字段 `steps`。

优先治理方向：

- 固化节点 `run(state)` 契约。
- 将领域规则逐步迁移到 domain service。
- 保留节点作为薄 facade。

### Domain 层

当前位置：

- `app/domain/` 已建立，当前承载 facility 领域（368 行）。
- 包含 ServiceAreaRecord、TollStationRecord、MatchResult dataclass 及文本归一化工具函数。
- traffic、route、report 领域逻辑仍分散在 `app/agent/*` 和 `app/agent/nodes/*`。

优先治理方向：

- 继续将 traffic、route、report 领域规则下沉到 domain 层。
- 领域层不依赖 FastAPI、LangGraph、API schemas。

### Infrastructure 层

当前位置：

- `app/clients/llm_client.py`
- `app/knowledge/ragflow/`
- `app/mcp/`
- `app/tools/`

问题：

- LLM、MCP、Tool、RAG 的 timeout、error mapping、logging 策略没有统一边界。
- 部分 Agent 节点直接使用较底层能力。

优先治理方向：

- 先定义 adapter 门面，后续再统一 timeout、retry、error、audit。

## 第一批保护网

第一批测试保护重点不是验证业务正确性，而是防止结构继续恶化：

- 热点大文件不应继续无边界增长。
- 不应新增未登记的超大 Python 模块。
- Agent Node 继续保持统一的 `async run(self, state)` facade 契约。

这些保护网允许后续逐步抽取新模块，但会阻止继续把功能堆回热点文件。

## 后续拆分顺序

建议按以下顺序执行：

1. 固化 `AgentState` 读写契约，减少隐式字段耦合。
2. 继续拆 `PlannerService` 剩余主体，优先处理 `_extract_message_text` / `_extract_reasoning_text` 与剩余 planner IO 辅助逻辑。
3. 拆 `AnswerNode` 的 context / render / prompt / postprocess。
4. 把 traffic / route / report / facility 领域逻辑下沉到 domain 层。
5. 统一 LLM / RAG / MCP / Tool adapter。

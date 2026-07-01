# 决策记录

## 采用 `.codex-goal/` 保存当前任务记忆

- 决策：使用仓库根目录下的 `.codex-goal/` 保存当前任务的目标、事实、决策和进度。
- 原因：当前任务记忆与项目长期规则不同，独立目录可以避免污染长期规范。
- 影响文件：
  - `.codex-goal/objective.md`
  - `.codex-goal/memory.md`
  - `.codex-goal/decisions.md`
  - `.codex-goal/progress.md`

## 采用 `AGENTS.md` 保存项目长期规则

- 决策：在仓库根目录创建 `AGENTS.md`，记录长期适用的协作规则和提交规范。
- 原因：`AGENTS.md` 更适合承载跨任务、跨会话仍应遵守的项目规则。
- 影响文件：
  - `AGENTS.md`

## 使用已有 `refactor` 分支

- 决策：发现本地已有 `refactor` 分支后，切换到该分支，而不是重复创建同名分支。
- 原因：避免分支创建失败或产生不必要的新分支名。
- 影响范围：
  - Git 当前分支。

## 不处理 `.env` 未提交修改

- 决策：保留 `.env` 的现有未提交状态，不做修改、还原或暂存。
- 原因：该变更不属于当前任务，可能是用户本地环境配置。
- 影响文件：
  - `.env`

## 优先处理结构治理，而不是先修散点问题

- 决策：后续优化路线以模块边界、单文件拆分、核心链路解耦为第一优先级。
- 原因：当前项目的维护困难主要来自结构性复杂度；若先修零散问题，容易继续向大文件堆叠逻辑，无法根治排查困难和扩展困难。
- 放弃方案：先逐个修安全、日志、超时、异常等散点问题。
- 放弃原因：这些问题重要，但如果没有统一边界，修复会分散在多个节点和服务中，形成新的重复逻辑。
- 影响模块：
  - `app/agent/planner.py`
  - `app/agent/argument_resolver.py`
  - `app/agent/nodes/*`
  - `app/services/chat_service.py`
  - `app/clients/llm_client.py`
  - `app/mcp/manager.py`
  - `app/knowledge/*`

## 采用“保护网优先、外壳先行、内部迁移”的重构策略

- 决策：先补核心行为保护网，再建立新边界和 facade，最后逐步把旧逻辑迁移进去。
- 原因：Planner、OD 解析、交通业务、SSE 流式协议存在较多隐性业务规则，直接重写风险高。
- 影响方式：
  - 优先增加 characterization tests。
  - 保留旧入口行为。
  - 新增薄接口层承接调用。
  - 分批迁移内部逻辑。
  - 每批迁移都用行为测试对齐。

## 第一批保护网选择结构守护测试

- 决策：先新增结构治理基线文档和结构守护单测，而不是立即拆业务代码。
- 原因：当前目标是先让系统可观察、可验证、可拆；在没有保护网前直接拆大文件容易破坏隐性业务规则。
- 保护内容：
  - 热点大文件有行数预算，防止继续无边界增长。
  - 未登记 Python 模块超过 500 行时测试失败，防止新建“大泥球”文件。
  - Agent 节点保持 `async run(self, state)` 外壳契约，允许现有 `config` 兼容参数。
- 影响文件：
  - `docs/architecture/structure_baseline.md`
  - `tests/unit/test_structure_guardrails.py`

## 使用测试 stub 隔离 ChatService 单测依赖

- 决策：在 `tests/unit/test_chat_service.py` 中补充最小 `ahocorasick` 测试桩。
- 原因：ChatService 单测目标是保护应用层 turn 生命周期，不应因为 OD 索引底层可选 C 扩展导入问题而无法运行。
- 约束：该 stub 只存在于测试文件中，不改变生产代码路径。
- 影响文件：
  - `tests/unit/test_chat_service.py`

## 新增 Planner 矩阵式行为基线

- 决策：新增独立 Planner characterization matrix，用失败的 LLM stub 固定兜底路由行为。
- 原因：后续拆分 `planner.py` 时，需要有一组不依赖真实 LLM 的核心路由映射保护。
- 覆盖类型：
  - 普通问答。
  - 政策知识库。
  - 单路况。
  - 路线规划。
  - 服务区。
  - 全省路况报表。
- 影响文件：
  - `tests/unit/test_planner_characterization_matrix.py`

## 先拆 ChatTurnPreparer 作为应用层边界样板

- 决策：从 `ChatService` 中先提取 `ChatTurnPreparer`，负责聊天请求进入 Agent 图之前的准备阶段。
- 原因：该边界职责清晰、已有测试覆盖，风险低；同时可以验证 application 层目录和 facade 兼容策略。
- 拆出职责：
  - request id 生成。
  - OpenAI-compatible 请求到 `ChatExecutionRequest` 的转换。
  - session 解析或创建。
  - 用户消息持久化。
  - 准备阶段是否提交事务。
- 保留兼容：
  - `ChatService._prepare_chat_execution`
  - `ChatService._build_execution_request`
  - `ChatService._ensure_session`
  - `ChatService._persist_user_message`
  - `ChatService._generate_identifier`
- 后续方向：
  - 继续拆 `AgentRunner`。
  - 继续拆 `ChatResultCommitter`。
  - 继续拆 `StreamResponseBuilder`。
- 影响文件：
  - `app/application/chat/turn_preparer.py`
  - `app/services/chat_service.py`
  - `tests/unit/test_chat_service.py`
  - `docs/architecture/chat_turn_lifecycle.md`

## 拆出 ChatResultCommitter 的最小事务边界

- 决策：新增 `ChatResultCommitter`，先承接成功 turn 的 session timestamp 更新和数据库 commit。
- 原因：非流式和流式成功路径都有相同提交逻辑，先提取该重复边界可以继续减薄 `ChatService`，同时不触碰 checkpoint 和 streaming 复杂逻辑。
- 暂不迁移：
  - checkpoint 保存仍留在 `ChatService._save_checkpoint_safely`。
  - streaming event 到 SSE 的转换仍留在 `ChatService`。
- 影响文件：
  - `app/application/chat/result_committer.py`
  - `app/services/chat_service.py`
  - `docs/architecture/chat_turn_lifecycle.md`
  - `docs/architecture/structure_baseline.md`

## 拆出 StreamResponseBuilder 收敛流式响应复杂度

- 决策：新增 `StreamResponseBuilder`，承接 LangGraph stream event 到 OpenAI-compatible SSE 的转换。
- 原因：流式状态、tool_node chunk 过滤、final_result 尾部补发、Graph root output 解析原本集中在 `ChatService`，是继续变薄 `ChatService` 的最大剩余复杂度。
- 拆出职责：
  - `GraphStreamState`。
  - graph node enter / exit 状态维护。
  - tool_node 推理文本过滤和 tool_calls 输出。
  - chunk 到 SSE payload 转换。
  - final_result / checkpoint_payload 提取。
  - final_result 尾部补发。
  - 路网播报总结前缀清理。
- 影响文件：
  - `app/application/chat/stream_response_builder.py`
  - `app/services/chat_service.py`
  - `docs/architecture/chat_turn_lifecycle.md`
  - `docs/architecture/structure_baseline.md`

## 拆出 AgentRunner 保持 Graph 调用边界清晰

- 决策：新增无状态 `AgentRunner`，封装 `ConversationGraph` 的 `run_turn`、`stream_events` 和 `save_checkpoint` 调用。
- 原因：让 `ChatService` 依赖应用层边界，而不是直接散落调用 Graph 方法；无状态设计兼容现有测试中替换 `service._conversation_graph` 的做法。
- 影响文件：
  - `app/application/chat/agent_runner.py`
  - `app/services/chat_service.py`
  - `docs/architecture/chat_turn_lifecycle.md`
  - `docs/architecture/structure_baseline.md`

## 将上下文 token 工具外提到 `message_utils`

- 决策：把 `estimate_messages_tokens`、`truncate_text_to_token_budget` 和 `truncate_tool_output_for_context` 从 `app/agent/context_builder.py` 外提到 `app/agent/answering/message_utils.py`。
- 原因：这些函数是纯消息/Token 工具，不属于上下文编排本身；外提后 `context_builder.py` 只保留编排职责，模块边界更清晰。
- 影响文件：
  - `app/agent/answering/message_utils.py`
  - `app/agent/context_builder.py`
  - `app/agent/answering/network_report_policy.py`
  - `app/agent/nodes/answer_node.py`
  - `app/agent/nodes/tool_node.py`
  - `tests/unit/test_context_builder.py`

## 调整 `build_context` 的默认保留轮次

- 决策：将 `ContextBuilder.build_context()` 的默认 `max_turns` 调整为 `MAX_CONTEXT_TURNS`。
- 原因：直接调用 `build_context` 时，默认保留过少的最近轮次会丢失会话历史；把默认值对齐到历史工具的上限后，直接调用更符合“保留最近上下文”的语义。
- 影响文件：
  - `app/agent/context_builder.py`

## 将 `AnswerNode.run()` 拆成两条内部流程

- 决策：把 `AnswerNode.run()` 拆成 `_prepare_network_report_turn()` 和 `_prepare_standard_turn()` 两条内部路径。
- 原因：入口函数原本同时承担网络路况播报分流、上下文准备、补全重用判断和结果持久化前装配，先拆成两条路径后，入口只保留调度语义。
- 进一步清理：
  - 删除了未使用的流式持久化转发方法。
  - 删除了未使用的执行请求私有转发方法。
  - 删除了未使用的 summary / recent message / executor compact 转发方法。
- 影响文件：
  - `app/agent/nodes/answer_node.py`
  - `app/agent/nodes/tool_node.py`
  - `tests/unit/test_answer_node.py`
  - `tests/unit/test_answer_node_network_report_summary.py`
  - `tests/unit/test_structure_guardrails.py`

## 将工具节点的消息归一化外提到通用消息工具

- 决策：把 `ToolNode` 中的 AIMessage / ToolMessage 文本归一化逻辑迁到 `app/agent/answering/message_utils.py`。
- 原因：这些逻辑是消息归一化能力，不属于工具执行流程本身；外提后节点类只保留执行与持久化边界。
- 新增能力：
  - `normalize_tool_message_content(...)`
- 影响文件：
  - `app/agent/answering/message_utils.py`
  - `app/agent/nodes/tool_node.py`
  - `tests/unit/test_answer_message_utils.py`

## 将 ToolNode 旧归一化实现收敛为兼容壳

- 决策：保留 `ToolNode._normalize_tool_message_content(...)` 作为兼容壳，但内部直接转发到 `app.agent.answering.message_utils.normalize_tool_message_content(...)`。
- 原因：当前仍有旧调用入口依赖该方法名；先保持兼容面稳定，再在后续轮次继续收缩调用方。
- 影响文件：
  - `app/agent/nodes/tool_node.py`

## 将 ToolNode 的工具循环校验和内容提取再拆一层

- 决策：把 `_execute_tool_completion_loop()` 里的 completion_result 校验与 assistant 内容提取拆成 `_ensure_valid_completion_result(...)` 和 `_extract_assistant_message_content(...)`。
- 原因：工具循环原本混合了流式聚合、有效性判断、assistant 消息重建、工具执行和持久化；先拆出纯校验和纯提取边界，主循环会更容易继续收缩。
- 影响文件：
  - `app/agent/nodes/tool_node.py`

## 删除 ToolNode 旧兼容壳并统一当前步骤 ID 解析

- 决策：删除 `ToolNode._normalize_tool_message_content(...)` 旧兼容壳，保留 `app.agent.answering.message_utils.normalize_tool_message_content(...)` 作为唯一实现；同时新增 `_resolve_current_step_id(...)` 统一当前步骤 ID 的读取。
- 原因：兼容壳已没有仓库内调用面，继续保留只会增加重复入口；当前步骤 ID 解析在多个位置重复，抽成 helper 后更便于后续继续收缩。
- 影响文件：
  - `app/agent/nodes/tool_node.py`

## 将 ToolNode 的单步处理继续收缩到主循环外

- 决策：把 `_execute_tool_completion_loop()` 的“单轮处理”提取到 `_process_tool_round(...)`，同时删除已经没有必要的 `_resolve_current_step_id(...)` 和 `_extract_assistant_message_content(...)`，改为复用现有消息工具与状态内联读取。
- 原因：主循环里同时包含流式聚合、校验、assistant 消息重建、工具执行和结果写回，继续拆成单轮 helper 后，主函数只保留轮次调度语义。
- 影响文件：
  - `app/agent/nodes/tool_node.py`

## 先从 Planner 中拆出推荐路由策略

- 决策：新增 `app/agent/planning/route_policy.py`，先迁移 `recommended_route` 的默认映射和按步骤推导逻辑。
- 原因：该逻辑输入输出明确，不依赖 LLM、数据库、OD 索引或外部工具，是 Planner 大文件中低风险、可测试的拆分切口。
- 兼容方式：
  - `PlannerService._build_recommended_route` 保留原私有方法名，内部委托 `build_recommended_route`。
  - `PlannerService._derive_recommended_route` 保留原私有方法名，内部委托 `derive_recommended_route`。
- 保护网：
  - 新增 `tests/unit/test_planner_route_policy.py`。
  - 更新 `tests/unit/test_od_route_and_traffic_routing.py`，将现有 Planner 当前行为刻画为基线。
- 影响文件：
  - `app/agent/planning/__init__.py`
  - `app/agent/planning/route_policy.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_route_policy.py`
  - `tests/unit/test_od_route_and_traffic_routing.py`

## 将 ahocorasick 测试桩集中到 unit conftest

- 决策：在 `tests/unit/conftest.py` 中提供最小可用的 `ahocorasick.Automaton` 测试桩。
- 原因：多个单元测试会导入 OD 索引，测试环境未安装 C 扩展时不应导致非目标测试无法收集。
- 约束：该桩只在测试环境生效，不改变生产代码。
- 影响文件：
  - `tests/unit/conftest.py`
  - `tests/unit/test_chat_service.py`

## 拆出 Planner 执行模式策略

- 决策：新增 `app/agent/planning/execution_policy.py`，迁移执行步骤数量到执行模式的推导逻辑。
- 原因：该逻辑是纯函数，不依赖 LLM、OD、业务目录或外部系统，适合作为 Planner 的第二个低风险拆分切口。
- 兼容方式：
  - `PlannerService._resolve_execution_mode` 保留原私有方法名，内部委托 `resolve_execution_mode`。
- 保护网：
  - 新增 `tests/unit/test_planner_execution_policy.py`。
- 影响文件：
  - `app/agent/planning/execution_policy.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_execution_policy.py`

## 固定 Planner / ArgumentResolver 重复方法基线

- 决策：在结构守护测试中记录当前 `PlannerService` 和 `ArgumentResolver` 的重复方法定义数量。
- 原因：重复定义会导致前面的同名方法被后面的定义覆盖，是后续拆分必须消除的结构风险；当前先将其可见化，并禁止继续增加。
- 约束：
  - 允许后续减少重复方法数量。
  - 不允许新增重复方法。
  - 不允许已有重复方法数量增加。
- 影响文件：
  - `tests/unit/test_structure_guardrails.py`

## 删除 Planner 中第一批被覆盖的死代码

- 决策：删除 `PlannerService` 前半段已被后续同名方法覆盖的 OD / focus helper。
- 原因：Python 类中后定义的同名方法会覆盖前面的定义；这批代码不参与运行时行为，删除可降低误读和维护风险。
- 删除内容：
  - 第一份 `_extract_od_pair`。
  - 仅被上述死代码使用的 `_extract_explicit_from_od_pair`。
  - 第一份 `_clean_route_place`。
  - 第一份 `_contains_non_route_context`。
  - 第一份 `_infer_traffic_focus`。

## 先把 TrafficNode 的纯构建逻辑拆出，再收紧结构护栏

- 决策：优先从 `TrafficNode` 中提取纯函数模块，而不是继续压缩 `run()` 或改动查询主链路。
- 原因：
  - 当前 `traffic_node.py` 达到 1388 行，是下一处高风险热点。
  - 路况结果归一化、事件提取、上下文渲染是纯转换逻辑，测试覆盖相对完整，适合作为低风险拆分切口。
  - 先拆纯构建逻辑，可以在不改外部行为的前提下提升“可验证、可拆”。
- 具体方案：
  - 新增 `app/agent/traffic_payload_builder.py`，承接结构化结果、事件提取、道路/路线摘要构建。
  - 新增 `app/agent/traffic_context_renderer.py`，承接紧凑路况上下文和焦点收费站块渲染。
  - 新增 `app/agent/traffic_context_formatter.py`，承接状态码归一化、方向/桩号/时间格式化、收费站名称规范化等基础函数。
  - 保留 `app/agent/traffic_result_builder.py` 作为稳定 façade，避免 `TrafficNode` 和测试一次性改大量导入路径。
  - `TrafficNode` 继续保留原静态方法名，通过 `staticmethod(...)` 委托新模块，维持兼容。
- 放弃方案：直接把拆出的 954 行 `traffic_result_builder.py` 记为新的热点大文件。
- 放弃原因：这会违反当前已写入 `AGENTS.md` 的文件行数治理规则，只是把“大泥球”从一个文件搬到另一个文件。
- 影响文件：
  - `app/agent/nodes/traffic_node.py`
  - `app/agent/traffic_result_builder.py`
  - `app/agent/traffic_payload_builder.py`
  - `app/agent/traffic_context_renderer.py`
  - `app/agent/traffic_context_formatter.py`
  - `tests/unit/test_structure_guardrails.py`

## 第二轮继续下沉 TrafficNode 查询执行策略

- 决策：在 `TrafficNode` 纯构建逻辑拆出之后，第二轮优先下沉“工具调用 + 路名重试 + 收费站命中保留”查询执行策略。
- 原因：
  - 当前剩余最重的方法是 `_query_roads`，其职责同时包含工具调用、返回过滤、重试判定和结果回填。
  - 这部分逻辑与节点状态读取/写回不同层，继续留在节点内会阻碍后续把 `TrafficNode` 收敛为真正的 façade。
  - 已有 `test_traffic_road_inference.py` 对这条链路覆盖较好，适合继续低风险下沉。
- 具体方案：
  - 新增 `app/agent/traffic_query_executor.py`。
  - 用 `TrafficQueryExecutor.execute()` 承接 `_query_roads` 主体。
  - 将 `_query_single_road`、`_should_retry_by_requested_road_name`、`_should_keep_original_toll_station_result`、收费站命中判断和工具输出解析迁入新模块。
  - `TrafficNode` 保留旧方法名，通过兼容委托维持现有测试与调用入口。
- 影响文件：
  - `app/agent/nodes/traffic_node.py`
  - `app/agent/traffic_query_executor.py`
  - `tests/unit/test_traffic_query_executor.py`
  - `tests/unit/test_structure_guardrails.py`

## 第三轮下沉 TrafficNode 参数构建与 route 依赖读取层

- 决策：在查询执行策略下沉后，继续把 `TrafficNode` 中的参数构建、route 依赖结果读取、单道路回退逻辑迁出节点。
- 原因：
  - 剩余的 `_build_tool_arguments`、`_resolve_queried_roads`、`_resolve_route_summaries`、`_resolve_travel_endpoints` 本质上属于“状态读取 + 参数组装”层，不应继续留在节点 façade 中。
  - 这部分逻辑迁出后，`TrafficNode` 将接近只保留入口、异常包装、执行调度与结果回写。
  - 已有 `test_business_nodes.py`、`test_traffic_node_od_guard.py` 覆盖相关集成行为，适合再加一层窄测试后继续下沉。
- 具体方案：
  - 新增 `app/agent/traffic_query_arguments.py`。
  - 用 `build_tool_arguments()` 承接参数组装主入口。
  - 将 route 依赖的 `origin/destination`、`route_summaries`、`road_names` 提取逻辑迁入新模块。
  - 保留 `TrafficNode` 原方法名，以静态兼容委托方式维持旧测试与调用入口。
- 影响文件：
  - `app/agent/nodes/traffic_node.py`
  - `app/agent/traffic_query_arguments.py`
  - `tests/unit/test_traffic_query_arguments.py`
  - `tests/unit/test_structure_guardrails.py`

## 切换到 AnswerNode，先提取空结果 fallback 策略

- 决策：进入 `AnswerNode` 主线后，先不碰 LLM 主流程、network report 生成或持久化路径，优先提取“空结果 fallback”这一块纯逻辑。
- 原因：
  - `AnswerNode` 当前已部分通过 `answering/*_policy.py` 下沉，主风险不在 I/O，而在节点里仍保留了一批静态业务判断。
  - `_build_empty_executor_fallback_message` / `_build_empty_traffic_fallback_message` / `_looks_like_road_identity_query` 是纯逻辑，已有单测覆盖，适合作为低风险切口。
  - 先拆 fallback，可验证后续继续把 `AnswerNode` 压成 façade 的路径，而不会触及 LLM 生成链路。
- 具体方案：
  - 新增 `app/agent/answering/fallback_policy.py`。
  - `AnswerNode` 保留原静态方法名，内部委托新模块，维持兼容。
  - 增加 `tests/unit/test_answer_fallback_policy.py` 作为窄测试保护网。
- 影响文件：
  - `app/agent/nodes/answer_node.py`
  - `app/agent/answering/fallback_policy.py`
  - `tests/unit/test_answer_fallback_policy.py`
  - `tests/unit/test_structure_guardrails.py`

## AnswerNode 第二轮提取 network report 分支编排器

- 决策：在 fallback 策略下沉后，继续从 `AnswerNode.run()` 中提取 network report 分支编排，而不是只挪动个别 wrapper。
- 原因：
  - 当前 `AnswerNode.run()` 里最复杂且最独立的一段是 network report 特殊分支：探针日志、上下文准备、table 开关、summary 补全结果组装。
  - 这部分逻辑虽然已经依赖 `NetworkReportPolicy`，但分支编排仍留在节点内部，导致 `run()` 主链仍过重。
  - 已有 `tests/unit/test_answer_node_network_report_summary.py` 对这条链路覆盖充分，适合在不改行为的前提下继续抽边界。
- 具体方案：
  - 新增 `app/agent/answering/network_report_orchestrator.py`。
  - 提供 `log_network_report_probe(...)` 负责 report 分支探针日志。
  - 提供 `prepare_network_report_answer_artifacts(...)` 负责 report 分支上下文、tool_calls、completion_result 的中间结果组装。
  - `AnswerNode` 保留 `_log_network_report_probe` 和 `_prepare_network_report_answer_artifacts` 兼容入口，内部委托新模块。
- 影响文件：
  - `app/agent/nodes/answer_node.py`
  - `app/agent/answering/network_report_orchestrator.py`
  - `tests/unit/test_network_report_orchestrator.py`
  - `tests/unit/test_structure_guardrails.py`

## AnswerNode 第三轮提取 runtime façade

- 决策：在 fallback 与 network report 分支编排下沉后，继续把 `AnswerNode` 中“执行请求构建 + 持久化调用”这一层提成独立 runtime façade。
- 原因：
  - `AnswerNode` 仍直接持有多组对 `AnswerPersistencePolicy` 和 `state_policy.build_execution_request_from_state(...)` 的包装调用，节点内部存在重复结构，例如 `persist_completion_result` 与未被外部使用的 `_persist_completion_result`。
  - 这类代码不是回答领域规则，而是运行时适配层，继续留在节点里只会增加 façade 厚度。
  - 相关行为已有 `test_answer_node.py`、`test_answer_persistence_policy.py`、`test_answer_state_policy.py` 间接覆盖，适合增加窄测试后继续迁出。
- 具体方案：
  - 新增 `app/agent/answering/runtime_facade.py`。
  - `AnswerRuntimeFacade` 负责：
    - 从 state 构建执行请求。
    - 持久化最终 completion。
    - 持久化流式 completion。
    - 持久化 assistant tool calls。
  - `AnswerNode` 保留 `build_execution_request_from_state`、`persist_completion_result`、`persist_stream_result`、`persist_assistant_tool_calls` 兼容入口，内部统一委托 façade。
  - 删除节点内重复的 `_persist_completion_result` 实现。
- 影响文件：
  - `app/agent/nodes/answer_node.py`
  - `app/agent/answering/runtime_facade.py`
  - `tests/unit/test_answer_runtime_facade.py`
  - `tests/unit/test_structure_guardrails.py`

## AnswerNode 第四轮提取 context runtime façade

- 决策：在 runtime façade 之后，继续把 `AnswerNode` 中的上下文准备层提成独立 façade，而不是让节点直接持有 `AnswerContextAssembler` 的多处调用。
- 原因：
  - `AnswerNode` 仍直接承接 `prepare_context_state`、`_prepare_context`、`_load_recent_messages` 这层运行时编排。
  - 这部分不是回答业务规则，而是围绕 `AnswerContextAssembler` 的运行时适配层，适合继续从节点中移出。
  - 现有 `test_answer_context_assembler.py` 和 `test_answer_node_network_report_summary.py` 已覆盖关键行为，补一层窄测试即可安全下沉。
- 具体方案：
  - 新增 `app/agent/answering/context_runtime_facade.py`。
  - `AnswerContextRuntimeFacade` 负责：
    - 委托 `AnswerContextAssembler.prepare_context(...)`
    - 委托 `AnswerContextAssembler.prepare_context_state(...)`
    - 委托 `AnswerContextAssembler.load_recent_messages(...)`
  - `AnswerNode` 保留 `prepare_context_state`、`_prepare_context`、`_load_recent_messages` 兼容入口，内部统一委托 façade。
- 影响文件：
  - `app/agent/nodes/answer_node.py`
  - `app/agent/answering/context_runtime_facade.py`
  - `tests/unit/test_answer_context_runtime_facade.py`
  - `tests/unit/test_structure_guardrails.py`

## 拆出 Step Metadata Inference Policy

- 决策：新增 `app/agent/planning/step_metadata_inference_policy.py`，承接 `PlannerService._infer_step_metadata` 的主体规则。
- 原因：`_infer_step_metadata` 已同时承担 route / traffic / service / rag / report / tool / answer 多类 metadata 推导，是 Planner 中典型的多职责聚合点，适合作为下一批纯规则拆分切口。
- 兼容方式：
  - `PlannerService._infer_step_metadata` 保留原私有方法名，内部委托 `infer_step_metadata(...)`。
  - 现有 `_extract_od_pair`、`_infer_policy_subject`、`_infer_report_scope` 等 helper 继续由 `PlannerService` 提供 callback，先不改变外部行为。
- 保护网：
  - 新增 `tests/unit/test_planner_step_metadata_inference_policy.py`。
  - 继续用 `tests/unit/test_planner_characterization_matrix.py` 和 `tests/unit/test_planner_traffic_metadata_policy.py` 保护 Planner 整体行为。
- 影响文件：
  - `app/agent/planning/step_metadata_inference_policy.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_step_metadata_inference_policy.py`

## 拆出 Step Building Policy

- 决策：新增 `app/agent/planning/step_building_policy.py`，承接 `PlannerService._build_steps` 的稳定规则计划构建主体。
- 原因：`_build_steps` 同时承载多主分类分支、步骤目标文案、依赖关系和 metadata 装配，是 `PlannerService` 中最大的单点规则聚合区，继续保留在类内会阻碍后续把 Planner 缩成 facade。
- 兼容方式：
  - `PlannerService._build_steps` 保留原私有方法名，内部委托 `build_steps(...)`。
  - metadata 仍由 `PlannerService._enrich_step_metadata` 注入，不改变现有下游依赖。
- 保护网：
  - 新增 `tests/unit/test_planner_step_building_policy.py`。
  - 保留 `tests/unit/test_planner_step_builder_policy.py`、`tests/unit/test_planner_characterization_matrix.py`、`tests/unit/test_od_route_and_traffic_routing.py` 作为 Planner 回归基线。
- 影响文件：
  - `app/agent/planning/step_building_policy.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_step_building_policy.py`

## 拆出 Primary Category / Fallback Plan Policy

- 决策：新增 `app/agent/planning/primary_category_policy.py` 与 `app/agent/planning/fallback_plan_policy.py`，分别承接 `PlannerService` 的主分类推导/纠偏与 fallback plan 组合。
- 原因：
  - 主分类推导和纠偏是 `PlannerService` 中另一块高耦合规则核心，且同时被 LLM 计划解析和 fallback 路径使用。
  - fallback plan 组合虽然逻辑较短，但它连接了分类、step builder、execution mode 和 recommended route，是后续把 Planner 压成 facade 的关键拼装点。
- 兼容方式：
  - `PlannerService._infer_primary_category`、`_normalize_primary_category`、`_should_force_network_report`、`_looks_like_generic_highway_report_query` 保留原私有方法名，内部委托 policy。
  - `PlannerService._build_fallback_plan` 保留原私有方法名，内部委托 `build_fallback_plan(...)`。
  - `PlannerService._parse_llm_plan` 也改为复用统一的 classification context 解析，避免 fallback / LLM 两条链路重复实现分类上下文拼装。
- 保护网：
  - 新增 `tests/unit/test_planner_classification_policy.py`。
  - 新增 `tests/unit/test_planner_fallback_plan_policy.py`。
  - 保留 `tests/unit/test_planner_primary_category_policy.py`、`tests/unit/test_planner_characterization_matrix.py`、`tests/unit/test_od_route_and_traffic_routing.py` 作为现有行为回归基线。
- 影响文件：
  - `app/agent/planning/primary_category_policy.py`
  - `app/agent/planning/fallback_plan_policy.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_classification_policy.py`
  - `tests/unit/test_planner_fallback_plan_policy.py`

## 拆出 LLM Plan Assembly Policy

- 决策：新增 `app/agent/planning/llm_plan_assembly_policy.py`，承接 `PlannerService._parse_llm_plan` 中与执行结果直接相关的组装逻辑。
- 原因：
  - `_parse_llm_plan` 在完成 classification 后，仍同时承担 LLM steps 采纳/重建、answer metadata 回填、clarification 归一和最终 `ExecutionPlan` 组装，职责过多。
  - 这部分逻辑是后续把 Planner 压成 facade 的核心剩余拼装点，先拆出来能显著降低 `_parse_llm_plan` 的认知负担。
- 兼容方式：
  - `PlannerService._parse_llm_plan` 保留原方法名，内部改为委托 `resolve_steps_from_llm_plan(...)`、`normalize_clarification(...)`、`build_execution_plan(...)`。
  - 现有 `step_contract_policy`、`step_building_policy`、`primary_category_policy` 继续作为下游依赖，不改对外行为。
- 保护网：
  - 新增 `tests/unit/test_planner_llm_plan_assembly_policy.py`。
  - 保留 `tests/unit/test_planner.py` 中 route rebuild / clarification 忽略 / answer metadata 保留等回归用例。
- 影响文件：
  - `app/agent/planning/llm_plan_assembly_policy.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_llm_plan_assembly_policy.py`

## 拆出 ExecutionPlan Finalization / Logging Policy

- 决策：新增 `app/agent/planning/execution_plan_finalization_policy.py` 与 `app/agent/planning/execution_plan_logging_policy.py`，分别承接最终 `ExecutionPlan` 组装与 planner 计划日志序列化。
- 原因：
  - fallback plan 和 LLM plan 两条链路都需要基于 `steps + primary_category + requested_tools` 计算 `execution_mode` 与 `recommended_route`，应共享统一 finalize 边界。
  - `ExecutionPlan` 的日志输出结构稳定，拆到独立 policy 后能避免继续把序列化细节塞回 `PlannerService`。
- 兼容方式：
  - `FallbackPlanCallbacks` 与 `LlmPlanAssemblyCallbacks` 改为持有 `ExecutionPlanFinalizationCallbacks`，不改变外部行为。
  - `PlannerService._serialize_execution_plan`、`_format_execution_plan_log` 保留原方法名，内部委托 logging policy。
- 保护网：
  - 新增 `tests/unit/test_execution_plan_finalization_policy.py`。
  - 新增 `tests/unit/test_execution_plan_logging_policy.py`。
  - 保留 `tests/unit/test_planner.py` 中 execution plan 日志与 recommended route 回归用例。
- 影响文件：
  - `app/agent/planning/execution_plan_finalization_policy.py`
  - `app/agent/planning/execution_plan_logging_policy.py`
  - `app/agent/planning/fallback_plan_policy.py`
  - `app/agent/planning/llm_plan_assembly_policy.py`
  - `app/agent/planner.py`
  - `tests/unit/test_execution_plan_finalization_policy.py`
  - `tests/unit/test_execution_plan_logging_policy.py`

## 拆出 Planner Message / Payload Policy

- 决策：新增 `app/agent/planning/planner_message_policy.py` 与 `app/agent/planning/planner_payload_policy.py`，分别承接 planner LLM 输入消息构造与 JSON payload 提取。
- 原因：
  - `_build_planner_messages` 和 `_extract_json_payload` 都是纯组装/纯解析逻辑，继续留在 `PlannerService` 中没有必要，只会干扰对核心规划链路的阅读。
  - 这两处拆开后，后续若要调整 recent history 注入或 raw JSON 容错，不需要再触碰 `PlannerService` 主体。
- 兼容方式：
  - `PlannerService._build_planner_messages`、`_extract_json_payload` 保留原方法名，内部委托 policy。
  - 保留当前只使用 `latest_user_message` 构造 planner prompt 的事实，不擅自恢复历史消息注入。
- 保护网：
  - 新增 `tests/unit/test_planner_message_policy.py`
  - 新增 `tests/unit/test_planner_payload_policy.py`
  - 继续复用 `tests/unit/test_planner.py` 的端到端 planner 解析行为测试。
- 影响文件：
  - `app/agent/planning/planner_message_policy.py`
  - `app/agent/planning/planner_payload_policy.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_message_policy.py`
  - `tests/unit/test_planner_payload_policy.py`
- 保护网：
  - Planner / OD / ArgumentNode / ChatService 核心测试通过。
  - 结构守护测试中的重复方法预算已收紧。
- 影响文件：
  - `app/agent/planner.py`
  - `tests/unit/test_structure_guardrails.py`

## 删除 Planner 中被覆盖的旧 answer focus 规则

- 决策：删除 `PlannerService` 前半段旧 `_infer_answer_focus` 定义，保留后半段当前运行时生效定义。
- 原因：旧定义被后续同名方法覆盖，不参与运行时行为；删除后可减少重复定义和误读风险。
- 保护网：
  - 新增 `tests/unit/test_planner_focus_policy.py`，刻画当前 answer focus 规则。
  - 结构守护测试移除 `_infer_answer_focus` 重复预算。
- 当前行为事实：
  - 收费词优先返回 `收费判断`。
  - 路况词优先返回 `通行情况`。
  - `network_report` 只有在未被更高优先级关键词命中时才返回 `路网汇总`。
- 影响文件：
  - `app/agent/planner.py`
  - `tests/unit/test_planner_focus_policy.py`
  - `tests/unit/test_structure_guardrails.py`

## 删除 Planner 中被覆盖的旧主分类规则

- 决策：删除 `PlannerService` 前半段旧 `_infer_primary_category` 定义，保留后半段当前运行时生效定义。
- 原因：旧定义被后续同名方法覆盖，不参与运行时行为；删除可以减少重复定义和误读风险。
- 保护网：
  - 新增 `tests/unit/test_planner_primary_category_policy.py`，刻画当前主分类行为。
  - 结构守护测试移除 `_infer_primary_category` 重复预算。
- 当前行为事实：
  - `知识库: 绿通政策是什么` 归类为 `policy`。
  - `杭州到宁波绿通车免费吗` 当前也归类为 `policy`，不是 `route_planning`。
  - `从杭州去舟山怎么走不堵？` 归类为 `route_planning`。
  - `浙江全省今天路况对比报表` 归类为 `network_report`。
- 影响文件：
  - `app/agent/planner.py`
  - `tests/unit/test_planner_primary_category_policy.py`
  - `tests/unit/test_structure_guardrails.py`

## 删除 Planner 中被覆盖的旧步骤构建规则

- 决策：删除 `PlannerService` 前半段旧 `_build_steps` 定义，保留后半段当前运行时生效定义。
- 原因：旧定义被后续同名方法覆盖，不参与运行时行为；该函数体接近 300 行，保留会严重干扰后续拆分判断。
- 保护网：
  - 新增 `tests/unit/test_planner_step_builder_policy.py`，刻画当前步骤构建行为。
  - 结构守护测试移除 `PlannerService._build_steps` 重复预算。
- 当前行为事实：
  - 普通 OD 路线规划当前生成 `route -> answer`，不自动追加 `traffic`。
  - OD 路况问题当前生成 `traffic -> answer`，不先执行 `route`。
  - OD 服务区问题的 `answer` 当前依赖 `route_1` 和 `service_1`。
  - 路网报表步骤当前未显式标记 `can_run_in_parallel=True`。
  - 路线+政策问题生成 `route -> rag -> answer`，并保留 answer metadata。
- 影响文件：
  - `app/agent/planner.py`
  - `tests/unit/test_planner_step_builder_policy.py`
  - `tests/unit/test_structure_guardrails.py`

## 删除 Planner 中被覆盖的旧路线地名清洗规则

- 决策：删除 `PlannerService` 前半段旧 `_clean_route_place` 定义，保留后半段当前运行时生效定义。
- 原因：旧定义被后续同名方法覆盖，不参与运行时行为；当前生效版本覆盖更多收费、免费通行、路线推荐和拥堵后缀。
- 保护网：
  - 新增 `tests/unit/test_planner_route_helper_policy.py`，刻画当前地名清洗行为。
  - 结构守护测试移除 `PlannerService._clean_route_place` 重复预算。
- 当前行为事实：
  - `宁波收费标准是多少` 清洗为 `宁波`。
  - `舟山怎么走不堵` 清洗为 `舟山`。
  - `金华免费通行有什么规定` 清洗为 `金华`。
  - `嘉兴不堵` 清洗为 `嘉兴`。
- 影响文件：
  - `app/agent/planner.py`
  - `tests/unit/test_planner_route_helper_policy.py`
  - `tests/unit/test_structure_guardrails.py`

## 删除 Planner 中被覆盖的旧 OD 提取规则

- 决策：删除 `PlannerService` 前半段旧 `_extract_od_pair` 定义，保留后半段当前运行时生效定义。
- 原因：旧定义被后续同名方法覆盖，不参与运行时行为；当前生效版本包含显式“从 A 到 B”匹配和 fallback 匹配。
- 保护网：
  - 扩展 `tests/unit/test_planner_route_helper_policy.py`，刻画当前 OD 提取行为。
  - 结构守护测试移除 `PlannerService._extract_od_pair` 重复预算。
- 当前行为事实：
  - `从杭州到宁波怎么走` 提取为 `杭州 -> 宁波`。
  - `杭州到宁波收费标准是多少` 提取为 `杭州 -> 宁波`。
  - `我从杭州去宁波` 提取为 `杭州 -> 宁波`。
  - `杭州到杭州怎么走` 当前不识别为 OD。
  - `从杭州到宁波鲜活农产品免费吗` 当前提取为 `杭州 -> 宁波鲜活农产品`。
  - `杭州收费站到金华正常通行吗？` 当前提取为 `杭州收费站 -> 金华`。
- 影响文件：
  - `app/agent/planner.py`
  - `tests/unit/test_planner_route_helper_policy.py`
  - `tests/unit/test_structure_guardrails.py`

## 删除 Planner 中被覆盖的旧路线/路况判断规则

- 决策：删除 `PlannerService` 前半段旧 `_looks_like_explicit_route_query` 和旧 `_looks_like_direct_traffic_query` 定义，保留后半段当前运行时生效定义。
- 原因：旧定义被后续同名方法覆盖，不参与运行时行为；删除后 `PlannerService` 中重复方法定义清零。
- 保护网：
  - 扩展 `tests/unit/test_planner_route_helper_policy.py`，刻画当前显式路线和直达路况判断行为。
  - 结构守护测试移除 `PlannerService._looks_like_explicit_route_query` 和 `PlannerService._looks_like_direct_traffic_query` 重复预算。
- 当前行为事实：
  - `从杭州到宁波那条高速最快` 当前识别为显式路线问题。
  - `从杭州到宁波那条路最快` 当前识别为显式路线问题。
  - `那条高速最快` 当前不识别为显式路线问题，因为缺少 OD。
  - `G25今天堵不堵` 当前识别为直达路况问题。
  - `从杭州到宁波堵不堵` 当前不识别为直达路况问题，因为它是 OD 路况。
  - `杭州方向天气怎么样` 当前识别为直达路况问题；这是现状基线，不代表业务上已经确认合理。
  - `杭州到宁波方向正常吗` 当前识别为直达路况问题；这是现状基线，不代表业务上已经确认合理。
- 影响文件：
  - `app/agent/planner.py`
  - `tests/unit/test_planner_route_helper_policy.py`
  - `tests/unit/test_structure_guardrails.py`

## 删除 ArgumentResolver 中被覆盖的旧路线 helper

- 决策：删除 `ArgumentResolver` 前半段被后续同名方法覆盖的 `_clean_route_place`、`_extract_od_pair`、`_normalize_traffic_target` 旧定义，保留最后一处当前运行时生效定义。
- 原因：这些 helper 直接决定 route/traffic 参数提取，必须先用表征测试固定现状，再删除死代码；否则后续拆 `OD resolver` 和 `traffic normalizer` 会被三份历史定义干扰。
- 保护网：
  - 新增 `tests/unit/test_argument_resolver_helper_policy.py`。
  - 结构守护测试移除 `ArgumentResolver._clean_route_place`、`ArgumentResolver._extract_od_pair`、`ArgumentResolver._normalize_traffic_target` 的重复预算。
- 当前行为事实：
  - `ArgumentResolver._clean_route_place("宁波怎么走最快")` 当前返回 `宁波`。
  - `ArgumentResolver._clean_route_place("绍兴那条高速")` 当前返回 `绍兴`。
  - `ArgumentResolver._extract_od_pair("我从杭州去宁波")` 当前提取为 `杭州 -> 宁波`。
  - `ArgumentResolver._extract_od_pair("杭州到宁波那条高速最快")` 当前提取为 `杭州 -> 宁波那条高速`。
  - `ArgumentResolver._normalize_traffic_target("杭州那边堵不堵")` 当前返回 `杭州`。
  - `ArgumentResolver._normalize_traffic_target("杭州哪条路更堵")` 当前保留为 `杭州哪条路更堵`。
- 影响文件：
  - `app/agent/argument_resolver.py`
  - `tests/unit/test_argument_resolver_helper_policy.py`
  - `tests/unit/test_structure_guardrails.py`

## 删除 ArgumentResolver 中被覆盖的旧路况 helper

- 决策：继续删除 `ArgumentResolver` 前半段被后续同名方法覆盖的 `_contains_non_place_context` 和 `_resolve_traffic_arguments` 旧定义，保留最后一处当前运行时生效定义。
- 原因：这两处 helper 直接决定 traffic 参数抽取边界，删除旧定义后 `ArgumentResolver` 重复方法定义清零，后续才能安全拆成更小的 normalizer / resolver。
- 保护网：
  - 扩展 `tests/unit/test_argument_resolver_helper_policy.py`，固定当前非地名过滤和路况参数提取行为。
  - 结构守护测试移除 `ArgumentResolver._contains_non_place_context` 和 `ArgumentResolver._resolve_traffic_arguments` 的重复预算。
- 当前行为事实：
  - `ArgumentResolver._contains_non_place_context("今天")` 当前为 `True`。
  - `ArgumentResolver._contains_non_place_context("收费站")` 当前为 `False`。
  - `ArgumentResolver._resolve_traffic_arguments("G25今天堵不堵")` 当前会产出 `road=G25`、`query_intent=traffic_status`、`time_range=today`。
  - `ArgumentResolver._resolve_traffic_arguments("从杭州到宁波堵不堵")` 当前会产出 `query_intent=route_based_traffic`。
  - `ArgumentResolver._resolve_traffic_arguments("南庄兜收费站进口正常吗")` 当前会产出 `toll_station=南庄兜收费站`。
  - `ArgumentResolver._resolve_traffic_arguments("traffic: 吕塘角枢纽入口情况如何")` 当前去掉前缀后保留完整查询文本。
- 影响文件：
  - `app/agent/argument_resolver.py`
  - `tests/unit/test_argument_resolver_helper_policy.py`
  - `tests/unit/test_structure_guardrails.py`

## 开始把 ArgumentResolver 的 route/traffic 规则下沉到子模块

- 决策：新增 `app/agent/argument_resolution/route_rules.py` 和 `app/agent/argument_resolution/traffic_rules.py`，把 `ArgumentResolver` 中的 route/traffic 纯规则下沉到独立模块，类本身只保留应用编排和委托。
- 原因：重复定义清零后，下一步必须开始真实拆边界，否则只是“清理历史残留”，并没有降低未来继续膨胀的风险。
- 当前下沉内容：
  - `route_rules.py`：`infer_travel_mode`、`clean_route_place`、`contains_non_place_context`、`extract_od_pair`。
  - `traffic_rules.py`：`infer_time_range`、`normalize_traffic_target`、`normalize_traffic_road_candidate`、`deduplicate_strings`、`extract_traffic_roads`、`resolve_traffic_arguments`。
- 保护网：
  - `tests/unit/test_argument_resolver_helper_policy.py` 继续固定现有行为。
  - `tests/unit/test_argument_node.py`、`tests/unit/test_od_route_and_traffic_routing.py` 验证节点与路由行为未漂移。
- 影响文件：
  - `app/agent/argument_resolver.py`
  - `app/agent/argument_resolution/__init__.py`
  - `app/agent/argument_resolution/route_rules.py`
  - `app/agent/argument_resolution/traffic_rules.py`
  - `tests/unit/test_argument_resolver_helper_policy.py`
  - `tests/unit/test_structure_guardrails.py`

## 继续把 ArgumentResolver 的 service/report/policy 规则下沉到子模块

- 决策：继续新增 `app/agent/argument_resolution/service_rules.py` 和 `app/agent/argument_resolution/support_rules.py`，把 `ArgumentResolver` 中的 service、report、policy 纯规则外提，类本身只保留 facade 委托和少量 route 编排。
- 原因：如果只拆 route/traffic，`ArgumentResolver` 仍然会继续承担多种类别的规则实现；要达到“可拆”，需要把剩余类别也从类实现里剥离出去。
- 当前下沉内容：
  - `service_rules.py`：`infer_service_keyword`、`extract_named_service_area_candidate`、`resolve_service_arguments`。
  - `support_rules.py`：`strip_prefix`、`extract_reference_answer`、`resolve_report_arguments`、`resolve_policy_arguments`。
- 保护网：
  - 扩展 `tests/unit/test_argument_resolver_helper_policy.py`，新增 direct helper 测试覆盖服务区命名提取、服务区关键词推断、前缀清洗、参考答案提取。
  - 继续使用 `tests/unit/test_argument_node.py`、`tests/unit/test_od_route_and_traffic_routing.py` 验证节点行为未漂移。
- 当前行为事实：
  - `infer_service_keyword("杭州东服务区充电桩情况怎么样？")` 当前返回 `杭州东 ？`。
  - `extract_named_service_area_candidate("衢州服务区状态", has_od_pair=False)` 当前返回 `衢州服务区`。
  - `strip_prefix("knowledge: 高速清障最低标准是什么？")` 当前返回 `高速清障最低标准是什么？`。
  - `extract_reference_answer([...assistant...])` 当前返回最近一条 assistant 内容。
- 影响文件：
  - `app/agent/argument_resolver.py`
  - `app/agent/argument_resolution/service_rules.py`
  - `app/agent/argument_resolution/support_rules.py`
  - `tests/unit/test_argument_resolver_helper_policy.py`
  - `tests/unit/test_structure_guardrails.py`

## 开始把 ArgumentNode 缩成薄 facade

- 决策：新增 `app/agent/argument_step_builder.py`，把 `ArgumentNode` 中的 step arguments 构建、planner metadata 合并、fallback step 生成、缺失字段汇总和澄清问题生成下沉出去。
- 原因：`ArgumentResolver` 已经完成 facade 化；如果 `ArgumentNode` 继续持有大量 merge/fallback 逻辑，上层节点仍然会成为新的复杂度堆积点。
- 当前下沉内容：
  - `build_step_arguments`
  - `merge_missing_fields`
  - `build_clarification_question`
  - route metadata merge
  - traffic metadata merge
  - fallback step 生成
- 保护网：
  - 继续使用 `tests/unit/test_argument_node.py`、`tests/unit/test_od_route_and_traffic_routing.py` 固定现有行为。
- 影响文件：
  - `app/agent/nodes/argument_node.py`
  - `app/agent/argument_step_builder.py`
  - `tests/unit/test_argument_node.py`

## 开始把 ChatService 的流式编排下沉到应用层 orchestrator

- 决策：新增 `app/application/chat/stream_turn_orchestrator.py`，把 `ChatService._consume_graph_events` 中的 LangGraph 流式事件消费、SSE 产出、流式成功提交和错误兜底下沉到应用层 orchestrator。
- 原因：`ChatService` 继续承担具体流式事件编排会让服务层停留在“实现类”而不是“应用 facade”；这部分已有充分表征测试，适合作为下一个低风险切口。
- 当前下沉内容：
  - graph event 循环
  - graph node enter / exit 处理
  - stream payload 发射
  - final_result 收尾
  - 流式 commit / checkpoint
  - 流式错误 SSE 兜底
- 保护网：
  - 继续使用 `tests/unit/test_chat_service.py` 固定 `_consume_graph_events` 当前行为。
- 影响文件：
  - `app/services/chat_service.py`
  - `app/application/chat/stream_turn_orchestrator.py`
  - `tests/unit/test_chat_service.py`
  - `tests/unit/test_structure_guardrails.py`

## 开始把 ChatService 的非流式编排下沉到应用层 orchestrator

- 决策：新增 `app/application/chat/non_stream_turn_orchestrator.py`，把 `ChatService.send_message` 中的非流式图执行、成功提交、checkpoint 和响应构建下沉到应用层 orchestrator。
- 原因：如果只拆流式路径，`ChatService` 仍然会保留完整的非流式 turn 生命周期实现，service facade 仍不清晰；这条路径已有准备阶段和 checkpoint 行为约束，适合继续外提。
- 当前下沉内容：
  - 非流式 `ConversationGraph.run_turn` 调用。
  - 成功 turn 的 commit / checkpoint 编排。
  - 非流式完成日志。
  - 最终 OpenAI-compatible 响应构建。
- 保护网：
  - 扩展 `tests/unit/test_chat_service.py`，新增 `send_message` 成功 / 失败行为测试。
- 影响文件：
  - `app/services/chat_service.py`
  - `app/application/chat/non_stream_turn_orchestrator.py`
  - `tests/unit/test_chat_service.py`
  - `tests/unit/test_structure_guardrails.py`

## 抽出统一 ChatTurnObserver 收敛完成日志边界

- 决策：新增 `app/application/chat/turn_observer.py`，把 non-stream / stream 两条路径的 turn 完成日志字段收敛到统一 application 组件。
- 原因：当前项目在进入更深层业务拆分前，必须先把“可观察”边界稳定下来；否则后续再拆 Planner、Answer、Tool 链路时，日志字段会继续分散在多个 orchestrator 和 node 中。
- 当前收敛内容：
  - `request_id`
  - `mode`
  - `session_id`
  - `prepare_ms`
  - `graph_ms`
  - `commit_ms`
  - `checkpoint_ms`
  - `total_ms`
  - `finish_reason`
  - `visited_nodes`
  - `first_payload_ms`
- 保护网：
  - 新增 `tests/unit/test_turn_observer.py`，固定 non-stream / stream 的日志字段输出格式。
- 影响文件：
  - `app/application/chat/turn_observer.py`
  - `app/application/chat/non_stream_turn_orchestrator.py`
  - `app/application/chat/stream_turn_orchestrator.py`
  - `tests/unit/test_turn_observer.py`

## 从 Planner 中拆出 traffic metadata policy

- 决策：新增 `app/agent/planning/traffic_metadata_policy.py`，把 `PlannerService` 中与 traffic step metadata 归一化相关的大块纯规则外提为独立 policy 模块。
- 原因：这部分逻辑已经有较强测试覆盖，且职责边界明确：道路编号/名称规整、收费站目录回填、多道路字段标准化。它比 LLM plan parse、主分类判断和完整步骤构建更适合作为下一刀低风险拆分点。
- 当前下沉内容：
  - `normalize_traffic_metadata`
  - `normalize_traffic_road_fields`
  - `parse_traffic_road_field`
  - `split_traffic_road_segments`
  - `parse_traffic_road_segment`
  - `looks_like_road_code`
  - `merge_primary_traffic_road_record`
  - `append_traffic_road_record`
  - `select_query_road_identifier`
- 兼容方式：
  - `PlannerService` 保留原私有方法名，内部委托 policy 模块。
  - 现有 `PlannerService._normalize_traffic_metadata` 相关测试无需改调用入口。
- 保护网：
  - 现有 `tests/unit/test_planner.py`
  - 现有 `tests/unit/test_traffic_road_inference.py`
  - 新增 `tests/unit/test_planner_traffic_metadata_policy.py`
- 影响文件：
  - `app/agent/planner.py`
  - `app/agent/planning/traffic_metadata_policy.py`
  - `tests/unit/test_planner_traffic_metadata_policy.py`
  - `tests/unit/test_structure_guardrails.py`

## 固化第一批 AgentState contract helper

- 决策：在 `app/agent/state.py` 中新增第一批高耦合字段 contract helper，并让 `planner_node.py`、`scheduler_node.py`、`router.py`、`scheduler.py`、`argument_step_builder.py` 优先通过 helper 访问或回写状态。
- 原因：当前 `AgentState` 的 `execution_plan`、`scheduled_route`、`current_step_id`、`step_results`、`prepared_context` 被多个节点和服务跨层隐式读写；如果不先收口这些共享字段，继续拆 `planner.py` 或 `answer_node.py` 会把耦合扩散到更多模块。
- 当前新增 helper：
  - `get_execution_plan`
  - `build_planner_state_update`
  - `get_scheduled_route`
  - `get_current_step_id`
  - `build_scheduled_execution_state_update`
  - `get_step_results_mapping`
  - `get_prepared_context`
- 当前 contract 收敛动作：
  - `PlannerNode.run` 改为通过 `build_planner_state_update` 回写。
  - `SchedulerNode.run` 改为通过 `build_scheduled_execution_state_update` 回写。
  - `Router` / `SchedulerService` / `ArgumentStepBuilder` 改为优先使用 state helper。
  - 删除 `PlannerNode` 未在 `AgentState` 中声明且无消费方的临时字段 `steps`。
- 保护网：
  - 新增 `tests/unit/test_agent_state_contract.py`
  - 继续复用 `tests/unit/test_scheduler.py`、`tests/unit/test_agent_router.py`、`tests/unit/test_argument_node.py`
- 影响文件：
  - `app/agent/state.py`
  - `app/agent/nodes/planner_node.py`
  - `app/agent/nodes/scheduler_node.py`
  - `app/agent/router.py`
  - `app/agent/scheduler.py`
  - `app/agent/argument_step_builder.py`
  - `tests/unit/test_agent_state_contract.py`

## 从 Planner 中拆出 step contract policy

- 决策：新增 `app/agent/planning/step_contract_policy.py`，把 `PlannerService` 中与 LLM steps 规整、answer 依赖补齐、执行器/布尔规整以及“是否重建步骤”判定相关的纯规则外提为独立 policy 模块。
- 原因：在拆完 traffic metadata 后，`planner.py` 中剩余最清晰的低风险切口就是 steps contract 这一层。它比完整 fallback step builder 更稳定，也比主分类/意图识别更少耦合外部目录和业务词典。
- 当前下沉内容：
  - `coerce_steps`
  - `extract_step_metadata`
  - `coerce_executor`
  - `coerce_bool`
  - `should_rebuild_steps_for_primary_category`
- 兼容方式：
  - `PlannerService` 保留原私有方法名，内部委托 policy 模块。
  - 仍由 `PlannerService._enrich_step_metadata` 注入 metadata 富化逻辑，避免一次性移动太多责任。
- 保护网：
  - 新增 `tests/unit/test_planner_step_contract_policy.py`
  - 继续复用 `tests/unit/test_planner_step_builder_policy.py`
  - 继续复用 Planner characterization / route helper / focus / primary category 等回归测试
- 影响文件：
  - `app/agent/planner.py`
  - `app/agent/planning/step_contract_policy.py`
  - `tests/unit/test_planner_step_contract_policy.py`

## 从 AnswerNode 中拆出 state policy

- 决策：新增 `app/agent/answering/state_policy.py`，先把 `AnswerNode` 中对共享 `AgentState` 的读取、最小上下文准备、执行请求重建、工具调用提取和摘要判定等“状态转换责任”独立出来。
- 原因：`answer_node.py` 仍是当前最重的热点文件之一，且它对 `execution_plan`、`step_results`、`prepared_context`、`current_step_id`、`scheduled_route` 等共享字段存在高频直接读取。如果不先把 state access 收口，后续再拆 prompt / render / postprocess 会把隐式耦合扩散到更多模块。
- 当前下沉内容：
  - `resolve_report_context_token_budget`
  - `prepare_network_report_context_state`
  - `build_execution_request_from_state`
  - `build_answer_context_state_inputs`
  - `extract_executed_tool_calls`
  - `should_generate_summary`
- 兼容方式：
  - `AnswerNode` 保留原私有方法名，内部委托 `state_policy`，不改变外部节点接口和主执行链路。
  - 先只拆“状态读取/转换”边界，不触碰回答渲染、Prompt 选择和 network report 表格渲染逻辑。
- 保护网：
  - 新增 `tests/unit/test_answer_state_policy.py`
  - 继续复用 `tests/unit/test_answer_node.py`
  - 继续复用 `tests/unit/test_answer_node_network_report_summary.py`
- 已验证事实：
  - `tests/unit/test_answer_state_policy.py` 已通过。
  - `ruff check` 已通过 `app/agent/answering/`、`answer_node.py` 及相关新增测试。
  - 本轮修复了 state policy 拆分引入的 `truncate_text_to_token_budget` 调用方式错误。
  - 当前剩余失败集中在 `AnswerNode` 既有渲染/提示词基线，并非本次 state policy 拆分新增问题。
- 影响文件：
  - `app/agent/nodes/answer_node.py`
  - `app/agent/answering/state_policy.py`
  - `tests/unit/test_answer_state_policy.py`

## 从 AnswerNode 中拆出 context assembler

- 决策：新增 `app/agent/answering/context_assembler.py`，把 `AnswerNode` 中的 recent history 加载、`PreparedContext` 组装和 executor result compact/context 文本构造从节点主体中抽离。
- 原因：在 `state_policy` 已经先收口共享状态读取后，`answer_node.py` 中最清晰的下一层边界就是 context assembly。它天然独立于最终渲染和 Prompt 语义，适合继续按“可拆、可验证”的路线把节点削薄。
- 当前下沉内容：
  - `AnswerContextAssembler.prepare_context`
  - `AnswerContextAssembler.prepare_context_state`
  - `AnswerContextAssembler.load_recent_messages`
  - `AnswerContextAssembler.build_executor_results_context`
  - `AnswerContextAssembler.compact_executor_result`
- 兼容方式：
  - `AnswerNode` 继续保留 `_prepare_context`、`prepare_context_state`、`_load_recent_messages`、`_build_executor_results_context`、`_compact_executor_result` 这些 facade 方法名。
  - `prepare_context_state` 通过注入 `self._prepare_context` 回调继续复用旧拦截点，避免破坏已有 monkeypatch 测试和后续节点级保护网。
- 保护网：
  - 新增 `tests/unit/test_answer_context_assembler.py`
  - 继续复用 `tests/unit/test_answer_node_network_report_summary.py` 中对 `_prepare_context` 拦截的兼容测试
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - focused 校验已通过：
    - `tests/unit/test_answer_context_assembler.py`
    - `tests/unit/test_answer_state_policy.py`
    - `tests/unit/test_answer_node_network_report_summary.py -k "limits_network_report_context_to_latest_user_turn or prepares_context_state or answer_context_assembler or answer_state_policy"`
  - 结构守护测试已通过。
  - 全量 answer 相关回归结果为 `41 passed, 9 failed`，失败集合与本轮前保持一致，没有新增失败面。
- 影响文件：
  - `app/agent/nodes/answer_node.py`
  - `app/agent/answering/context_assembler.py`
  - `tests/unit/test_answer_context_assembler.py`

## 从 AnswerNode 中拆出 prompt policy

- 决策：新增 `app/agent/answering/prompt_policy.py`，把 `AnswerNode` 中的 topic 识别、prompt name 选择、instruction builder、route/traffic/policy/report query heuristics，以及复合回答焦点/护栏判断等逻辑独立成策略模块。
- 原因：在 state access 与 context assembly 已经拆出后，`answer_node.py` 中剩余最明显的混合职责就是 prompt 选择链路。它同时包含关键词识别、步骤上下文判断、焦点推导和提示词拼装，继续留在节点内会让 AnswerNode 很难再进一步拆 renderer / postprocess。
- 当前下沉内容：
  - `resolve_answer_instruction`
  - `resolve_answer_prompt_name`
  - `should_use_brief_answer_prompt`
  - `resolve_answer_topic`
  - `should_use_composite_prompt`
  - `collect_executed_executors`
  - `build_composite_answer_instruction`
  - `build_route_answer_instruction`
  - `resolve_planner_focus`
  - `resolve_route_summary_focus`
  - `should_use_route_summary_prompt`
  - `extract_step_focus`
  - `should_apply_route_policy_fee_guardrail`
  - `has_route_and_traffic_context`
  - `resolve_answer_focus`
  - `looks_like_service_query / policy_query / report_query / traffic_query / route_query`
- 兼容方式：
  - `AnswerNode` 继续保留同名静态方法作为 facade，现有单测和外部调用入口不需要改。
  - 与 `AnswerNode` 的 renderer / fallback 路径解耦，本轮不修改 network report 渲染语义和空结果 fallback 语义。
- 保护网：
  - 新增 `tests/unit/test_answer_prompt_policy.py`
  - 继续复用 `tests/unit/test_answer_node.py` 中 prompt/topic/guardrail 的既有断言
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - focused prompt 相关校验已通过：
    - `tests/unit/test_answer_prompt_policy.py`
    - `tests/unit/test_answer_node.py` 中 prompt/topic/guardrail 相关子集
  - 结构守护与 Answer 辅助模块组合校验已通过。
  - 全量 answer 相关回归结果为 `47 passed, 9 failed`，失败集合与本轮前保持一致，没有新增失败面。
- 影响文件：
  - `app/agent/nodes/answer_node.py`
  - `app/agent/answering/prompt_policy.py`
  - `tests/unit/test_answer_prompt_policy.py`

## 从 AnswerNode 中拆出 network report policy 与 message utils

- 决策：新增 `app/agent/answering/network_report_policy.py` 与 `app/agent/answering/message_utils.py`，把 `AnswerNode` 中 network report 的 render probe、LLM summary 组装、最终 completion 组装，以及 `AIMessage` 的文本/推理/tool_calls 归一化逻辑独立出来。
- 原因：`AnswerNode` 在完成 state access、context assembly、prompt selection 拆分后，剩余最重的职责集中在 network report 渲染链路和通用消息后处理工具。这一块既耦合渲染，也耦合 provider message 兼容和 completion 结果拼装，不先拆开就无法继续把节点压缩成真正的 orchestration facade。
- 当前下沉内容：
  - `NetworkReportPolicy.build_render_result`
  - `NetworkReportPolicy.build_completion_result`
  - `NetworkReportPolicy.generate_broadcast_summary`
  - `NetworkReportPolicy.should_include_table`
  - `extract_message_text`
  - `normalize_network_report_summary_text`
  - `strip_network_report_summary_prefix`
  - `extract_reasoning_text`
  - `serialize_tool_calls`
- 兼容方式：
  - `AnswerNode` 继续保留 `_build_network_report_render_result`、`_build_network_report_completion_result`、`_generate_network_report_broadcast_summary`、`_extract_message_text`、`_extract_reasoning_text`、`_serialize_tool_calls` 等 facade 方法。
  - `AnswerNode._extract_message_text` 仍作为旧测试入口存在，现有断言无需修改。
  - 本轮不改 network report 的现有输出语义，不修既有 9 个基线失败。
- 保护网：
  - 新增 `tests/unit/test_answer_message_utils.py`
  - 新增 `tests/unit/test_answer_network_report_policy.py`
  - 继续复用 `tests/unit/test_answer_node_network_report_summary.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - focused 新模块测试已通过。
  - `AnswerNode` network report focused 兼容测试仍只暴露既有表格语义失败，没有新增失败面。
  - 结构守护与 Answer 辅助模块组合验证已通过。
  - 全量 answer 相关回归结果为 `53 passed, 9 failed`，失败集合与本轮前保持一致。
- 影响文件：
  - `app/agent/nodes/answer_node.py`
  - `app/agent/answering/network_report_policy.py`
  - `app/agent/answering/message_utils.py`
  - `tests/unit/test_answer_message_utils.py`
  - `tests/unit/test_answer_network_report_policy.py`

## 从 AnswerNode 中拆出 completion policy 与 persistence policy

- 决策：新增 `app/agent/answering/completion_policy.py` 与 `app/agent/answering/persistence_policy.py`，把 `AnswerNode` 中普通回答路径的流式 completion 执行、空响应/纯 reasoning 校验、assistant tool_calls 持久化、final result 落库和 `ChatTurnResult` 组装独立出来。
- 原因：在 state access、context assembly、prompt selection、network report policy 和 message utils 已完成拆分后，`answer_node.py` 剩余的主要复杂度集中在普通回答链路的 streaming orchestration 和 persistence。把这两层拿出来后，`AnswerNode` 才能真正退化为 orchestration facade，满足“可拆、可验证”的目标。
- 当前下沉内容：
  - `StreamingAnswerCompletionPolicy.generate_completion`
  - `StreamingAnswerCompletionPolicy._ensure_completion_result_exists`
  - `StreamingAnswerCompletionPolicy._ensure_completion_has_content_or_reasoning`
  - `AnswerPersistencePolicy.persist_assistant_tool_calls`
  - `AnswerPersistencePolicy.persist_completion_result`
- 兼容方式：
  - `AnswerNode` 继续保留 `persist_completion_result`、`persist_stream_result`、`persist_assistant_tool_calls`、`_persist_completion_result` 等 facade 方法。
  - `AnswerNode.run` 仍负责分支编排，只把 streaming 执行和 persistence 细节委托到新 policy。
  - 本轮不修既有 9 个 Answer 基线失败。
- 保护网：
  - 新增 `tests/unit/test_answer_completion_policy.py`
  - 新增 `tests/unit/test_answer_persistence_policy.py`
  - 继续复用 `tests/unit/test_answer_node.py` 中 multi-step answer regeneration 回归用例
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - focused 新模块测试与 `AnswerNode` 的 multi-step regeneration 回归已通过。
  - 结构守护与 Answer 辅助模块组合验证已通过。
  - 全量 answer 相关回归结果为 `58 passed, 9 failed`，失败集合与本轮前保持一致。
- 影响文件：
  - `app/agent/nodes/answer_node.py`
  - `app/agent/answering/completion_policy.py`
  - `app/agent/answering/persistence_policy.py`
  - `tests/unit/test_answer_completion_policy.py`
  - `tests/unit/test_answer_persistence_policy.py`

## 收敛 AnswerNode 既有 9 个语义基线失败

- 决策：对这批失败分成两类处理：
  - 对确实影响可观察性的回退，直接修代码；
  - 对已经不再反映当前实现的旧断言，收敛测试到当前 deterministic renderer 基线。
- 原因：
  - `executor_results_context` 过度压缩后，丢掉了 `traffic` / `report` 关键信息，不利于回答链路观察和后续排障；
  - `BRIEF_POLICY_SUMMARY_PROMPT` 的文案与既有政策语义断言脱节；
  - network report 已经切到“LLM 只产 summary + renderer 固定表格”的稳定模式，继续保留英文表头和旧描述裁剪断言，只会制造伪失败。
- 采用方案：
  - `context_assembler` 恢复 `traffic` 的 `road_name`、`route_count`、`matched_road_count`、`event_count`，以及 `report` 的 `congestion_total_mile`；
  - `brief_answer_prompts` 补齐“优先按高速通行政策理解”表述；
  - `test_answer_node*` 与 `test_answer_context_assembler.py` 同步到当前 renderer / compact context 的真实输出。
- 放弃方案：
  - 继续让测试维持旧的英文表头或旧的主线管制描述裁剪断言。
- 放弃原因：
  - 当前代码事实已经明确使用中文 5 列表头和完整事件描述；维持旧断言不会提升行为质量，只会降低验证有效性。
- 已验证事实：
  - `tests/unit/test_answer_node.py` 与 `tests/unit/test_answer_node_network_report_summary.py` 已全部通过；
  - answer 相关组合子集已达到 `67 passed`；
  - 相关静态检查已通过。
- 影响文件：
  - `app/agent/answering/context_assembler.py`
  - `app/agent/brief_answer_prompts.py`
  - `tests/unit/test_answer_context_assembler.py`
  - `tests/unit/test_answer_node.py`
  - `tests/unit/test_answer_node_network_report_summary.py`

## 从 Planner 中拆出 traffic query helper policy

- 决策：新增 `app/agent/planning/traffic_query_policy.py`，把 `PlannerService` 中与路况 query 文本规整、多道路显式目标提取和“多道路比较优先走 traffic”判定相关的纯规则外提为独立 policy 模块。
- 原因：
  - 这组 helper 与外部系统、LLM、数据库都没有耦合，属于 Planner 中最适合继续切的一块纯规则；
  - 它被 primary category、step metadata 和多道路交通判定共同依赖，继续留在 `planner.py` 会让主文件保持大段文本清洗细节；
  - 这次外提可以在不改变现有 `PlannerService` 私有方法名的前提下，直接减少主文件近 150 行以上的正文逻辑。
- 当前下沉内容：
  - `normalize_traffic_target`
  - `extract_explicit_road_targets`
  - `normalize_traffic_road_candidate`
  - `has_explicit_report_intent`
  - `should_force_multi_road_traffic`
- 兼容方式：
  - `PlannerService` 继续保留 `_normalize_traffic_target`、`_extract_explicit_road_targets`、`_normalize_traffic_road_candidate`、`_has_explicit_report_intent`、`_should_force_multi_road_traffic` facade 方法；
  - 上游分类与 metadata 逻辑无需改调用入口。
- 保护网：
  - 新增 `tests/unit/test_planner_traffic_query_policy.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_planner_classification_policy.py`
  - 继续复用 `tests/unit/test_planner_step_metadata_inference_policy.py`
  - 继续复用 `tests/unit/test_planner_characterization_matrix.py`
  - 继续复用 `tests/unit/test_od_route_and_traffic_routing.py`
- 已验证事实：
  - `app/agent/planner.py` 已降到 1884 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算收紧到 1950 行；
  - 本轮 Planner 相关组合验证已达到 `63 passed, 1 deselected`；
  - 相关静态检查已通过。
- 影响文件：
  - `app/agent/planning/traffic_query_policy.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_traffic_query_policy.py`
  - `tests/unit/test_structure_guardrails.py`

## 从 Planner 中拆出 policy query policy

- 决策：新增 `app/agent/planning/policy_query_policy.py`，把 `PlannerService` 中政策 query 类型识别、主体抽取、OD 政策主体推导、关键词构造和绿通 scope check 判定相关的纯规则外提为独立 policy 模块。
- 原因：
  - 这块逻辑已经成为 `planner.py` 中最成片的一段纯规则聚合区，且同时被主分类、step metadata 和政策 scope regressions 共同依赖；
  - 继续保留在 `planner.py` 内，会让主文件混杂大量文本规则细节，阻碍后续继续把 Planner 压缩成 facade；
  - 这次外提不涉及 LLM、数据库或外部工具，风险主要集中在回归语义，而不是外部副作用。
- 当前下沉内容：
  - `infer_policy_query_type`
  - `infer_policy_keywords`
  - `infer_policy_focus`
  - `infer_policy_subject`
  - `normalize_policy_subject`
  - `infer_od_policy_subject`
  - `normalize_od_policy_subject`
  - `build_policy_subject_keywords`
  - `looks_like_green_channel_free_query`
- 兼容方式：
  - `PlannerService` 继续保留 `_infer_policy_query_type`、`_infer_policy_keywords`、`_infer_policy_focus`、`_infer_policy_subject`、`_normalize_policy_subject`、`_infer_od_policy_subject`、`_normalize_od_policy_subject`、`_build_policy_subject_keywords`、`_looks_like_green_channel_free_query` facade 方法；
  - `step_metadata_inference_policy`、`primary_category_policy` 和既有 `PlannerService` 直接测试入口都无需改调用方式。
- 关键行为决定：
  - 对 `policy_scope_check` 类问题，继续保持窄关键词集合，只保留“主体 + 绿通/鲜活农产品相关组合”，不扩展到通用收费关键词。
- 保护网：
  - 新增 `tests/unit/test_planner_policy_query_policy.py`
  - 继续复用 `tests/unit/test_policy_scope_regressions.py`
  - 继续复用 `tests/unit/test_planner_step_metadata_inference_policy.py`
  - 继续复用 `tests/unit/test_planner_classification_policy.py`
  - 继续复用 `tests/unit/test_planner_characterization_matrix.py`
  - 继续复用 `tests/unit/test_planner.py`
- 已验证事实：
  - `app/agent/planner.py` 已降到 1665 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算收紧到 1700 行；
  - policy query 与 policy scope 相关组合验证已达到 `66 passed, 1 deselected`；
  - 相关静态检查已通过。
- 影响文件：
  - `app/agent/planning/policy_query_policy.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_policy_query_policy.py`
  - `tests/unit/test_policy_scope_regressions.py`
  - `tests/unit/test_structure_guardrails.py`

## 从 Planner 中拆出 route helper policy

- 决策：新增 `app/agent/planning/route_helper_policy.py`，把 `PlannerService` 中 OD 提取、地名清洗、非路线上下文过滤、直达路况问法判定、收费站归属问法判定和显式路线问法判定相关的纯规则外提为独立 policy 模块。
- 原因：
  - 这块逻辑与 `policy_query_policy`、`traffic_query_policy` 一样，都是高频文本规则，但职责上更接近 OD / route helper；
  - 它同时被 `looks_like_od_query`、主分类判断、step metadata 推导和多组 route/traffic 回归共同依赖，继续留在 `planner.py` 内会让主文件保留大段文本清洗和问法识别细节；
  - 外提后可以显著压缩 `planner.py`，并为后续把剩余主分类辅助逻辑继续收敛创造空间。
- 当前下沉内容：
  - `extract_od_pair`
  - `clean_route_place`
  - `contains_non_route_context`
  - `looks_like_direct_traffic_query`
  - `looks_like_toll_station_attribution_query`
  - `looks_like_explicit_route_query`
- 兼容方式：
  - `PlannerService` 继续保留 `_extract_od_pair`、`_clean_route_place`、`_contains_non_route_context`、`_looks_like_direct_traffic_query`、`_looks_like_toll_station_attribution_query`、`_looks_like_explicit_route_query` facade 方法；
  - 现有 `PlannerService` 测试入口和上游分类/metadata 代码无需改调用方式。
- 保护网：
  - 新增 `tests/unit/test_planner_route_helper_module_policy.py`
  - 继续复用 `tests/unit/test_planner_route_helper_policy.py`
  - 继续复用 `tests/unit/test_od_route_and_traffic_routing.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - `app/agent/planner.py` 已降到 1540 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算收紧到 1600 行；
  - route helper 与 policy/step/classification 组合验证已达到 `102 passed, 1 deselected`；
  - 相关静态检查已通过。
- 影响文件：
  - `app/agent/planning/route_helper_policy.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_route_helper_module_policy.py`
  - `tests/unit/test_planner_route_helper_policy.py`
  - `tests/unit/test_structure_guardrails.py`

## 从 Planner 中拆出 query intent policy

- 决策：新增 `app/agent/planning/query_intent_policy.py`，把 `PlannerService` 中通用工具识别、交通/政策/收费问法识别、直达路况目标判定，以及 traffic / answer focus 推导相关的纯规则外提为独立 policy 模块。
- 原因：
  - 在拆完 traffic query、policy query 和 route helper 后，`planner.py` 中剩余最成片的逻辑就是“问法识别 + focus 推导 + general tool 识别”这一层；
  - 这块逻辑同时被主分类判断、step metadata、focus 基线和多组 planner 回归依赖，继续留在 `planner.py` 内会让主文件继续承担大量文本规则判断；
  - 把这层单独抽出后，`planner.py` 可以进一步向真正的 orchestration facade 收缩。
- 当前下沉内容：
  - `resolve_general_tool_name`
  - `looks_like_time_query`
  - `looks_like_calculation_query`
  - `normalize_expression_text`
  - `has_direct_traffic_target`
  - `looks_like_traffic_status_query`
  - `looks_like_od_toll_query`
  - `looks_like_od_fee_or_free_query`
  - `looks_like_od_policy_query`
  - `infer_traffic_focus`
  - `infer_answer_focus`
- 兼容方式：
  - `PlannerService` 继续保留 `_resolve_general_tool_name`、`_looks_like_time_query`、`_looks_like_calculation_query`、`_normalize_expression_text`、`_has_direct_traffic_target`、`_looks_like_traffic_status_query`、`_looks_like_od_toll_query`、`_looks_like_od_fee_or_free_query`、`_looks_like_od_policy_query`、`_infer_traffic_focus`、`_infer_answer_focus` facade 方法；
  - 上游 `primary_category_policy`、`step_metadata_inference_policy` 和既有 `PlannerService` 测试入口无需改调用方式。
- 保护网：
  - 新增 `tests/unit/test_planner_query_intent_policy.py`
  - 继续复用 `tests/unit/test_planner_focus_policy.py`
  - 继续复用 `tests/unit/test_planner_od_traffic.py`
  - 继续复用 `tests/unit/test_planner_primary_category_policy.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - `app/agent/planner.py` 已降到 1504 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算收紧到 1525 行；
  - query intent 与 planner 相关组合验证已达到 `131 passed, 1 deselected`；
  - 相关静态检查已通过。
- 影响文件：
  - `app/agent/planning/query_intent_policy.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_query_intent_policy.py`
  - `tests/unit/test_planner_focus_policy.py`
  - `tests/unit/test_planner_od_traffic.py`
  - `tests/unit/test_structure_guardrails.py`

## 将 RouteNode 收缩为 facade，并拆出 route context / result builder

- 决策：新增 `app/agent/route_context_formatter.py` 与 `app/agent/route_result_builder.py`，把 `RouteNode` 中路线结果归一化、道路/拥堵/收费站提取、紧凑上下文拼装和格式化辅助函数整体下沉为纯函数模块，`RouteNode` 仅保留参数修补、工具调用、状态回写和上游异常转换。
- 原因：
  - `route_node.py` 原先 700+ 行，和此前 `traffic_node.py` 一样，节点同时承担了 orchestration、结果归一化、上下文渲染和字符串格式化，职责边界不清；
  - 这部分逻辑天然是纯函数，适合独立为 builder / formatter，后续更容易继续补 characterization tests，避免继续把路线业务细节堆进节点；
  - 先把 Node 收缩为 facade，可以为后续继续治理 `planner.py`、`argument_resolver.py` 等热点文件建立统一结构模式。
- 当前下沉内容：
  - `build_normalized_result`
  - `build_route_summaries`
  - `extract_sections`
  - `extract_road_names`
  - `extract_traffic_controls`
  - `extract_service_areas`
  - `extract_exit_items`
  - `extract_congestion_items`
  - `extract_route_service_items`
  - `extract_route_control_items`
  - `build_compact_route_block`
  - `build_compact_route_context`
  - `build_success_summary`
  - `deduplicate_strings`
  - `normalize_route_direction`
  - `normalize_status_code`
  - `resolve_station_status_label`
  - `string_or_placeholder`
  - `format_distance_km`
  - `format_duration_hm`
  - `format_toll`
  - `format_milestone`
- 兼容方式：
  - `RouteNode` 继续保留原有私有方法名，通过 `staticmethod(...)` 代理到新模块；
  - 现有直接断言 `RouteNode._extract_xxx` / `RouteNode._build_xxx` 的测试入口无需改调用方式。
- 保护网：
  - 继续复用 `tests/unit/test_route_context_template.py`
  - 继续复用 `tests/unit/test_business_nodes.py`
  - 继续复用 `tests/unit/test_od_resolver.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - `app/agent/nodes/route_node.py` 已从 710 行降到 199 行；
  - `app/agent/route_context_formatter.py` 当前 103 行；
  - `app/agent/route_result_builder.py` 当前 467 行以内；
  - route / structure focused 回归已通过 `14 passed, 20 deselected`；
  - 相关语法检查已通过。
- 影响文件：
  - `app/agent/nodes/route_node.py`
  - `app/agent/route_context_formatter.py`
  - `app/agent/route_result_builder.py`
  - `tests/unit/test_structure_guardrails.py`

## 为 route_result_builder 补独立 characterization tests

- 决策：新增 `tests/unit/test_route_result_builder.py`，直接覆盖 `route_result_builder` 的纯函数聚合、方向过滤、占位文案与上下文拼装，而不再只依赖 `RouteNode` 间接集成测试。
- 原因：
  - `RouteNode` 已收缩为 facade，继续只靠节点级回归，无法精确保护 builder 层的纯函数边界；
  - 后续如果继续拆 route / traffic / planner 热点文件，需要先让“纯构建层”具备独立保护网，降低节点 façade 调整时的回归排查成本。
- 当前保护行为：
  - `build_route_summaries`：固定 live event 过滤与 OD 方向过滤联动结果；
  - `build_normalized_result`：固定 route 聚合、数量统计与去重行为；
  - `build_compact_route_block`：固定里程/时长/费用格式化与占位文案；
  - `build_compact_route_context` / `build_success_summary`：固定空 routes 回退与 route_count 回退行为。
- 已验证事实：
  - 新增 focused 测试已通过；
  - route focused 组合验证已扩展到 `18 passed, 20 deselected`。
- 影响文件：
  - `tests/unit/test_route_result_builder.py`
  - `app/agent/route_result_builder.py`
  - `tests/unit/test_structure_guardrails.py`

## 从 Planner 中拆出 metadata hint policy

- 决策：新增 `app/agent/planning/metadata_hint_policy.py`，把 `PlannerService` 中用于 step metadata 推导的纯规则 helper 外提，包括 query prefix 清洗、出行方式推断、时间范围推断、服务区关键词/设施类型推断、报表范围/对比模式推断和字符串去重。
- 原因：
  - `planner.py` 当前仍然过大，且这些 helper 本质上都是纯规则，与 planner orchestration 无关；
  - 这部分逻辑直接服务 `step_metadata_inference_policy`，保留在 `planner.py` 中会让主文件持续承担细粒度业务判断；
  - 外提后，`PlannerService` 继续保留原私有方法作为 facade，后续还能进一步对齐 `ArgumentResolver` 的规则层边界。
- 当前下沉内容：
  - `strip_query_prefix`
  - `infer_travel_mode`
  - `infer_time_range`
  - `deduplicate_strings`
  - `infer_service_keyword`
  - `infer_service_facility_type`
  - `infer_report_scope`
  - `infer_report_compare_mode`
- 兼容方式：
  - `PlannerService` 继续保留 `_strip_query_prefix`、`_infer_travel_mode`、`_infer_time_range`、`_deduplicate_strings`、`_infer_service_keyword`、`_infer_service_facility_type`、`_infer_report_scope`、`_infer_report_compare_mode` facade 方法；
  - 上游 `step_metadata_inference_policy`、`PlannerService` 旧调用方式与测试入口保持不变。
- 保护网：
  - 新增 `tests/unit/test_planner_metadata_hint_policy.py`
  - 继续复用 `tests/unit/test_planner_step_metadata_inference_policy.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - `app/agent/planner.py` 已从 1504 行降到 1483 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1525 收紧到 1500；
  - planner metadata focused 组合验证已达到 `29 passed, 42 deselected`；
  - 相关静态检查已通过。
- 影响文件：
  - `app/agent/planning/metadata_hint_policy.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_metadata_hint_policy.py`
  - `tests/unit/test_structure_guardrails.py`

## 将 Planner 的 runtime / fallback 组装下沉为 runtime facade

- 决策：新增 `app/agent/planning/runtime_facade.py`，把 `PlannerService` 中 LLM 调用、LLM 结果解析和 fallback 计划构造整体收敛到 `PlannerRuntimeFacade`，`PlannerService` 仅保留日志、回调工厂和对 facade 的委托入口。
- 原因：
  - `planner.py` 里最像 orchestration runtime 的部分仍然和纯规则/回调工厂混在一起，不利于继续把 `PlannerService` 压缩成真正的 facade；
  - 这块逻辑同时依赖 settings、llm_client、step assembly callbacks 和 fallback callbacks，独立为 runtime facade 后，可以用 focused tests 单独保护，而不是只能通过 `PlannerService` 集成测试间接验证；
  - 先把 runtime 组装层沉下去，再继续拆剩余 callback factory / metadata enrichment，会更顺滑。
- 当前下沉内容：
  - `build_plan_with_llm`
  - `parse_llm_plan`
  - `build_fallback_plan`
  - fallback callback bridging:
    - `_resolve_planner_classification_for_fallback`
    - `_build_steps_for_fallback`
- 兼容方式：
  - `PlannerService` 继续保留 `_build_plan_with_llm`、`_parse_llm_plan`、`_build_fallback_plan` 方法，对外行为不变，内部改为委托 `PlannerRuntimeFacade`；
  - `build_plan_async` 仍由 `PlannerService` 持有，继续负责异常日志和最终 execution plan 日志输出。
- 保护网：
  - 新增 `tests/unit/test_planner_runtime_facade.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_planner_fallback_plan_policy.py`
  - 继续复用 `tests/unit/test_planner_llm_plan_assembly_policy.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - `app/agent/planner.py` 已从 1483 行降到 1402 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1500 收紧到 1450；
  - planner runtime focused 组合验证已达到 `18 passed, 33 deselected`；
  - 相关静态检查与语法检查已通过。
- 影响文件：
  - `app/agent/planning/runtime_facade.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_runtime_facade.py`
  - `tests/unit/test_structure_guardrails.py`

## 将 Planner 的 step metadata 推导与合并下沉为 step metadata facade

- 决策：新增 `app/agent/planning/step_metadata_facade.py`，把 `PlannerService` 中 step metadata 的推导委托、字段合并、policy scope check 纠偏，以及 traffic metadata 规范化收敛到 `PlannerStepMetadataFacade`。
- 原因：
  - `planner.py` 中 metadata 层逻辑虽然不直接访问外部系统，但业务规则密度高，而且被 `coerce_steps`、`build_steps`、policy scope regressions、traffic road inference 多处共享；
  - 继续把这层留在 `PlannerService` 里，会让主文件继续混合 orchestration 和 metadata merge 细节；
  - 抽成独立 facade 后，可以单独写 focused tests 固定“缺省合并、policy_scope_check 优先级、traffic 规范化”这几类关键语义。
- 当前下沉内容：
  - `infer_step_metadata`
  - `enrich_step_metadata`
  - `is_empty_metadata_value`
- 兼容方式：
  - `PlannerService` 继续保留 `_infer_step_metadata`、`_enrich_step_metadata` facade 方法；
  - 现有直接断言 `planner._enrich_step_metadata(...)` 的 policy/traffic 回归无需改调用方式。
- 保护网：
  - 新增 `tests/unit/test_planner_step_metadata_facade.py`
  - 继续复用 `tests/unit/test_planner_step_metadata_inference_policy.py`
  - 继续复用 `tests/unit/test_policy_scope_regressions.py`
  - 继续复用 `tests/unit/test_traffic_road_inference.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - `app/agent/planner.py` 已从 1402 行降到 1397 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1450 收紧到 1420；
  - step metadata focused 组合验证已达到 `30 passed`；
  - 相关静态检查已通过。
- 影响文件：
  - `app/agent/planning/step_metadata_facade.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_step_metadata_facade.py`
  - `tests/unit/test_structure_guardrails.py`

## 将 Planner 的 callback / config 装配下沉为 callback factory

- 决策：新增 `app/agent/planning/planner_callback_factory.py`，把 `PlannerService` 中 primary category / policy query / route helper / query intent / llm assembly / execution finalization 的 callback 与 config 装配逻辑整体下沉为 factory 函数。
- 原因：
  - 这部分代码主要承担“把静态配置和 callback 组装成 policy contract”的职责，不属于 `PlannerService` 的运行时编排核心；
  - 继续留在 `planner.py` 中会让主文件保留大量样板式装配逻辑，掩盖真正剩余的复杂点；
  - 单独抽出后，可以用 focused tests 固定 callback 签名适配和 keyword-arg 桥接行为，减少后续调 callback contract 时的回归风险。
- 当前下沉内容：
  - `build_primary_category_policy_callbacks`
  - `build_primary_category_policy_config`
  - `build_policy_query_policy_callbacks`
  - `build_policy_query_policy_config`
  - `build_route_helper_policy_callbacks`
  - `build_route_helper_policy_config`
  - `build_query_intent_policy_callbacks`
  - `build_query_intent_policy_config`
  - `build_llm_plan_assembly_callbacks`
  - `build_execution_plan_finalization_callbacks`
- 兼容方式：
  - `PlannerService` 继续保留原有 `_build_xxx_callbacks/_build_xxx_config` 方法名，内部改为委托 factory 函数；
  - 现有 `PlannerService`、`PlannerRuntimeFacade` 和各 policy 调用路径保持不变。
- 保护网：
  - 新增 `tests/unit/test_planner_callback_factory.py`
  - 继续复用 `tests/unit/test_planner_primary_category_policy.py`
  - 继续复用 `tests/unit/test_planner_query_intent_policy.py`
  - 继续复用 `tests/unit/test_planner_runtime_facade.py`
  - 继续复用 `tests/unit/test_planner_step_metadata_facade.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - `app/agent/planner.py` 已从 1397 行降到 1392 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1420 收紧到 1410；
  - callback factory focused 组合验证已达到 `32 passed, 37 deselected`；
  - 相关静态检查已通过。
- 影响文件：
  - `app/agent/planning/planner_callback_factory.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_callback_factory.py`
  - `tests/unit/test_structure_guardrails.py`

## 继续下沉 Planner clarification 与 step callback 装配

- 决策：新增 `app/agent/planning/clarification_policy.py`，并把 `PlannerService` 中 route-vs-traffic clarification 纠偏规则，以及 step metadata / step building 的 callback 装配进一步下沉到独立模块和 callback factory。
- 原因：
  - `planner.py` 当前剩余的复杂度主要不是纯规则本身，而是规则入口和 callback 装配仍内联在主文件中；
  - clarification 纠偏规则是纯函数，和 planner runtime / metadata facade 不属于同一职责；
  - step metadata 与 step building 的 callback 组装继续留在 `planner.py`，会让 facade 文件持续夹杂大量样板式 wiring 代码。
- 当前下沉内容：
  - `should_ignore_llm_clarification`
  - `build_step_metadata_inference_callbacks`
  - `build_step_building_callbacks`
- 兼容方式：
  - `PlannerService` 继续保留 `_should_ignore_llm_clarification`、`_infer_step_metadata_from_policy`、`_build_steps` 入口；
  - `PlannerService` 新增 `_build_step_metadata_inference_callbacks` 与 `_build_step_building_callbacks`，内部统一委托 factory。
- 保护网：
  - 新增 `tests/unit/test_planner_clarification_policy.py`
  - 扩展 `tests/unit/test_planner_callback_factory.py`
- 已验证事实：
  - `app/agent/planner.py` 当前为 1239 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1410 收紧到 1400；
  - focused 组合验证已达到 `23 passed, 37 deselected`；
  - 相关语法检查与 Ruff 检查已通过。
- 影响文件：
  - `app/agent/planning/clarification_policy.py`
  - `app/agent/planning/planner_callback_factory.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_clarification_policy.py`
  - `tests/unit/test_planner_callback_factory.py`
  - `tests/unit/test_structure_guardrails.py`

## 继续下沉 Planner runtime wiring callback 适配层

- 决策：继续把 `PlannerService` 中 `_build_llm_plan_assembly_callbacks` 与 `_build_execution_plan_finalization_callbacks` 里的 keyword-only 适配 lambda 下沉到 `planner_callback_factory.py`。
- 原因：
  - `planner.py` 当前剩余的较长方法主要集中在 runtime wiring，而不是规则本体；
  - 这两段逻辑的职责是“把 PlannerService 的 keyword-only façade 方法适配成 policy contract 需要的位置参数 callback”，属于样板 wiring，不应继续留在主文件；
  - 提前把适配层收口后，后续继续压缩 `planner.py` 时，可以更专注于剩余的 policy bundle / façade 边界，而不是反复处理相同的 lambda 桥接。
- 当前下沉内容：
  - `build_planner_llm_plan_assembly_callbacks`
  - `build_planner_execution_plan_finalization_callbacks`
- 兼容方式：
  - `PlannerService` 继续保留 `_build_llm_plan_assembly_callbacks` 与 `_build_execution_plan_finalization_callbacks` 入口；
  - 内部统一改为委托 `planner_callback_factory` 的新适配函数。
- 保护网：
  - 扩展 `tests/unit/test_planner_callback_factory.py`
  - 继续复用 `tests/unit/test_planner_runtime_facade.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - 按 `tests/unit/test_structure_guardrails.py` 同口径统计，`app/agent/planner.py` 当前为 1360 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1400 收紧到 1370；
  - focused 组合验证已达到 `16 passed, 37 deselected`；
  - 相关语法检查与 Ruff 检查已通过。
- 影响文件：
  - `app/agent/planning/planner_callback_factory.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_callback_factory.py`
  - `tests/unit/test_structure_guardrails.py`

## 将 Planner 静态 policy callback/config 装配收口为 bundle

- 决策：新增 `app/agent/planning/planner_policy_bundle.py`，把 `PlannerService` 中 primary category / policy query / route helper / query intent 四组静态 callback/config 装配统一收口为 `PlannerStaticPolicyBundle`。
- 原因：
  - `planner.py` 当前剩余的大块样板主要来自四组纯规则 callback/config 的重复装配方法；
  - 这些装配逻辑不属于 planner runtime，也不属于具体业务规则，更适合作为独立 bundle 边界存在；
  - 收口后可以直接删除 8 个 `_build_xxx_callbacks/_build_xxx_config` 方法，让主文件继续向 façade 收缩。
- 当前下沉内容：
  - `PlannerStaticPolicyBundle`
  - `build_planner_static_policy_bundle`
  - 删除 `PlannerService` 内以下样板装配入口：
    - `_build_primary_category_policy_callbacks`
    - `_build_primary_category_policy_config`
    - `_build_policy_query_policy_callbacks`
    - `_build_policy_query_policy_config`
    - `_build_route_helper_policy_callbacks`
    - `_build_route_helper_policy_config`
    - `_build_query_intent_policy_callbacks`
    - `_build_query_intent_policy_config`
- 兼容方式：
  - `PlannerService` 新增 `_build_static_policy_bundle()` 静态缓存入口；
  - 原有主分类、policy query、query intent、route helper façade 方法统一改为从 bundle 读取 callbacks/config，不改变外部行为。
- 保护网：
  - 新增 `tests/unit/test_planner_policy_bundle.py`
  - 继续复用 `tests/unit/test_planner_primary_category_policy.py`
  - 继续复用 `tests/unit/test_planner_query_intent_policy.py`
  - 继续复用 `tests/unit/test_planner_route_helper_module_policy.py`
  - 继续复用 `tests/unit/test_planner_policy_query_policy.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - 按 `tests/unit/test_structure_guardrails.py` 同口径统计，`app/agent/planner.py` 当前为 1303 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1370 收紧到 1320；
  - focused 组合验证已达到 `33 passed, 37 deselected`；
  - 相关语法检查与 Ruff 检查已通过。
- 影响文件：
  - `app/agent/planning/planner_policy_bundle.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_policy_bundle.py`
  - `tests/unit/test_structure_guardrails.py`

## 继续把 Planner static policy bundle 的 service-class 适配层移出主文件

- 决策：在 `planner_policy_bundle.py` 中继续新增 `PlannerStaticPolicyKeywordConfig` 与 `build_planner_service_static_policy_bundle(...)`，把 `PlannerService._build_static_policy_bundle()` 中原本那段“拼 service façade 方法 + 常量配置”的长参数组装整体迁出主文件。
- 原因：
  - 上一轮虽然已经把 8 个 `_build_xxx_callbacks/_build_xxx_config` 样板方法移除，但 `_build_static_policy_bundle()` 本身仍然是 `planner.py` 内部最长的方法之一；
  - 这段逻辑本质上仍是 bundle 适配层，而不是 planner orchestration；
  - 继续外提后，`planner.py` 只保留一个很薄的缓存入口，更接近最终 façade 目标。
- 当前下沉内容：
  - `PlannerStaticPolicyKeywordConfig`
  - `build_planner_service_static_policy_bundle`
  - `_PLANNER_STATIC_POLICY_KEYWORD_CONFIG`
- 兼容方式：
  - `PlannerService._build_static_policy_bundle()` 继续保留原入口；
  - 内部改为调用 `build_planner_service_static_policy_bundle(...)`，并复用静态关键词配置对象。
- 保护网：
  - 扩展 `tests/unit/test_planner_policy_bundle.py`
  - 继续复用 `tests/unit/test_planner_primary_category_policy.py`
  - 继续复用 `tests/unit/test_planner_query_intent_policy.py`
  - 继续复用 `tests/unit/test_planner_route_helper_module_policy.py`
  - 继续复用 `tests/unit/test_planner_policy_query_policy.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - 按 `tests/unit/test_structure_guardrails.py` 同口径统计，`app/agent/planner.py` 当前为 1283 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1320 收紧到 1290；
  - focused 组合验证已达到 `34 passed, 37 deselected`；
  - 相关语法检查与 Ruff 检查已通过。
- 影响文件：
  - `app/agent/planning/planner_policy_bundle.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_policy_bundle.py`
  - `tests/unit/test_structure_guardrails.py`

## 继续把 Planner step metadata / step building 的 service-class 适配层移出主文件

- 决策：在 `planner_callback_factory.py` 中新增 `build_planner_step_metadata_inference_callbacks(...)` 与 `build_planner_step_building_callbacks(...)`，把 `PlannerService` 中 step metadata / step building 的 service-class 适配层继续迁出主文件。
- 原因：
  - `planner.py` 当前剩余的结构性样板主要集中在 step metadata callbacks 和 step building callbacks 这两段 service façade 适配；
  - 这层逻辑不属于 step 规则本体，而属于 callback contract 的组装层，继续留在 `planner.py` 会阻碍主文件继续向 façade 收缩；
  - 提前把适配层沉到 factory，可以让后续聚焦更少的剩余热点，例如 clarification、`__init__` 和 runtime 入口。
- 当前下沉内容：
  - `build_planner_step_metadata_inference_callbacks`
  - `build_planner_step_building_callbacks`
- 兼容方式：
  - `PlannerService._build_step_metadata_inference_callbacks()` 继续保留原入口，内部改为委托 factory；
  - `PlannerService._build_step_building_callbacks()` 继续保留原入口，内部改为委托 factory。
- 保护网：
  - 扩展 `tests/unit/test_planner_callback_factory.py`
  - 继续复用 `tests/unit/test_planner_step_metadata_inference_policy.py`
  - 继续复用 `tests/unit/test_planner_step_building_policy.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - 按 `tests/unit/test_structure_guardrails.py` 同口径统计，`app/agent/planner.py` 当前为 1261 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1290 收紧到 1270；
  - focused 组合验证已达到 `24 passed, 37 deselected`；
  - 相关语法检查与 Ruff 检查已通过。
- 影响文件：
  - `app/agent/planning/planner_callback_factory.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_callback_factory.py`
  - `tests/unit/test_structure_guardrails.py`

## 折叠 Planner 内部的 step building 薄方法

- 决策：在 `planner_callback_factory.py` 中新增 `build_planner_steps(...)`，把 `PlannerService._build_steps()` 中原本“先建 callbacks、再调用 `build_steps(...)`”的内部运行时组装整体迁到 factory，并删除 `PlannerService._build_step_building_callbacks()`。
- 原因：
  - 上一轮虽然已把 step building 的 service-class 适配迁到 factory，但 `planner.py` 里仍保留两层薄方法：`_build_step_building_callbacks()` 与 `_build_steps()`；
  - 其中 `_build_step_building_callbacks()` 已没有任何独立复用价值，只是 `_build_steps()` 的中间样板层；
  - 折叠后，`PlannerService` 中与 step planning 相关的残留 façade 会继续减少，主文件更接近“只保留必要入口”的目标。
- 当前下沉内容：
  - `build_planner_steps`
  - 删除 `PlannerService._build_step_building_callbacks()`
- 兼容方式：
  - `PlannerService._build_steps()` 继续保留原入口；
  - 内部改为直接委托 `build_planner_steps(...)`。
- 保护网：
  - 扩展 `tests/unit/test_planner_callback_factory.py`
  - 继续复用 `tests/unit/test_planner_step_building_policy.py`
  - 继续复用 `tests/unit/test_planner_step_metadata_inference_policy.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - 按 `tests/unit/test_structure_guardrails.py` 同口径统计，`app/agent/planner.py` 当前为 1245 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1270 收紧到 1250；
  - focused 组合验证已达到 `25 passed, 37 deselected`；
  - 相关语法检查与 Ruff 检查已通过。
- 影响文件：
  - `app/agent/planning/planner_callback_factory.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_callback_factory.py`
  - `tests/unit/test_structure_guardrails.py`

## 移除 PlannerService._coerce_steps 并把 LLM step 规整 adapter 下沉到 factory

- 决策：在 `planner_callback_factory.py` 中新增 `build_planner_coerce_steps(...)`，把 `PlannerService._coerce_steps()` 这层“为 LLM step 规整注入 enrich_step_metadata”的 adapter 迁出主文件，并在 `PlannerRuntimeFacade` 注入时直接使用该 factory 返回的 callable。
- 原因：
  - `_coerce_steps()` 本身不承载业务规则，只是把 `step_contract_policy.coerce_steps(...)` 与 `PlannerService._enrich_step_metadata(...)` 做一层桥接；
  - 继续保留在 `planner.py` 中，只会增加 façade 文件的样板厚度；
  - 这层迁出后，`PlannerService` 又少一个中间方法，后续可以更专注处理 clarification、`__init__` 和剩余少量入口。
- 当前下沉内容：
  - `build_planner_coerce_steps`
  - 删除 `PlannerService._coerce_steps()`
- 兼容方式：
  - `PlannerRuntimeFacade` 仍接收 `coerce_steps` callable；
  - `PlannerService.__init__` 改为注入 `build_planner_coerce_steps(enrich_step_metadata=self._enrich_step_metadata)`，不改变运行时行为。
- 保护网：
  - 扩展 `tests/unit/test_planner_callback_factory.py`
  - 继续复用 `tests/unit/test_planner_runtime_facade.py`
  - 继续复用 `tests/unit/test_planner_step_metadata_inference_policy.py`
  - 继续复用 `tests/unit/test_planner_step_building_policy.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - 按 `tests/unit/test_structure_guardrails.py` 同口径统计，`app/agent/planner.py` 当前为 1226 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1250 收紧到 1235；
  - focused 组合验证已达到 `29 passed, 37 deselected`；
  - 相关语法检查与 Ruff 检查已通过。
- 影响文件：
  - `app/agent/planning/planner_callback_factory.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_callback_factory.py`
  - `tests/unit/test_structure_guardrails.py`

## 将 PlannerService.__init__ 中的 facade 装配迁出主文件

- 决策：在 `runtime_facade.py` 中新增 `build_planner_runtime_facade(...)`，在 `step_metadata_facade.py` 中新增 `build_planner_step_metadata_facade(...)`，把 `PlannerService.__init__` 中 runtime facade / step metadata facade 的装配整体迁出主文件。
- 原因：
  - `__init__` 当前主要承担对象装配，不承载业务规则；
  - 把装配逻辑留在 `planner.py` 会让 façade 文件持续包含样板 wiring，而不利于继续向“薄入口”收敛；
  - 外提 builder 后，`PlannerService.__init__` 可以只保留状态赋值和最小依赖拼接，后续再处理 clarification / classification 剩余热点会更清晰。
- 当前下沉内容：
  - `build_planner_runtime_facade`
  - `build_planner_step_metadata_facade`
  - `self._coerce_steps_callable` 作为运行时注入依赖
- 兼容方式：
  - `PlannerRuntimeFacade` 与 `PlannerStepMetadataFacade` 对外行为不变；
  - `PlannerService` 继续保留 `_runtime_facade` 与 `_step_metadata_facade` 成员，只是改由 builder 构造。
- 保护网：
  - 扩展 `tests/unit/test_planner_runtime_facade.py`
  - 扩展 `tests/unit/test_planner_step_metadata_facade.py`
  - 继续复用 `tests/unit/test_planner_callback_factory.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - 按 `tests/unit/test_structure_guardrails.py` 同口径统计，`app/agent/planner.py` 当前为 1218 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1235 收紧到 1225；
  - focused 组合验证已达到 `25 passed, 37 deselected`；
  - 相关语法检查与 Ruff 检查已通过。
- 影响文件：
  - `app/agent/planning/runtime_facade.py`
  - `app/agent/planning/step_metadata_facade.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_runtime_facade.py`
  - `tests/unit/test_planner_step_metadata_facade.py`
  - `tests/unit/test_structure_guardrails.py`

## 移除 PlannerService._should_ignore_llm_clarification 并下沉 clarification adapter

- 决策：在 `planner_callback_factory.py` 中新增 `build_planner_should_ignore_llm_clarification(...)`，把 `PlannerService._should_ignore_llm_clarification()` 这层 service-class adapter 从主文件迁出，并在 LLM plan assembly callback 装配时直接注入该 builder 返回的 callable。
- 原因：
  - `_should_ignore_llm_clarification()` 本身不承载新业务规则，只是把 `clarification_policy.should_ignore_llm_clarification(...)` 与 `PlannerService` 上的静态识别函数拼起来；
  - 保留在 `planner.py` 中只会继续堆积“薄适配层”样板，影响后续继续拆分；
  - 迁出后，`PlannerService` 剩余热点会更集中在 plan assembly / metadata enrichment 等仍有业务判断的入口。
- 当前下沉内容：
  - `build_planner_should_ignore_llm_clarification`
  - 删除 `PlannerService._should_ignore_llm_clarification()`
- 兼容方式：
  - `clarification_policy.should_ignore_llm_clarification(...)` 仍是唯一业务判断实现；
  - `PlannerService._build_llm_plan_assembly_callbacks()` 仅改为注入新的 adapter builder，不改变判断语义。
- 保护网：
  - 扩展 `tests/unit/test_planner_callback_factory.py`
  - 继续复用 `tests/unit/test_planner_clarification_policy.py`
  - 继续复用 `tests/unit/test_planner_runtime_facade.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - 按 `tests/unit/test_structure_guardrails.py` 同口径统计，`app/agent/planner.py` 当前为 1198 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1225 收紧到 1205；
  - focused 组合验证已达到 `25 passed, 37 deselected`；
  - 相关语法检查与 Ruff 检查已通过。
- 影响文件：
  - `app/agent/planning/planner_callback_factory.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_callback_factory.py`
  - `tests/unit/test_structure_guardrails.py`

## 移除 PlannerService._should_rebuild_steps_for_primary_category 并下沉 rebuild adapter

- 决策：在 `planner_callback_factory.py` 中新增 `build_planner_should_rebuild_steps_for_primary_category(...)`，把 `PlannerService._should_rebuild_steps_for_primary_category()` 这层“为 step_contract_policy 注入 service-class 识别函数”的 adapter 迁出主文件。
- 原因：
  - `_should_rebuild_steps_for_primary_category()` 不承载新的业务规则，只是把 `step_contract_policy.should_rebuild_steps_for_primary_category(...)` 与 `PlannerService._looks_like_od_policy_query` 拼接起来；
  - 这类薄适配层继续留在 `planner.py` 中，只会放大装配样板，不利于后续把 `planner.py` 收敛成薄入口；
  - 该下沉位于 `LLM plan assembly` 链路内部，风险低，且能继续为下一步处理 `_build_llm_plan_assembly_callbacks()` 做铺垫。
- 当前下沉内容：
  - `build_planner_should_rebuild_steps_for_primary_category`
  - 删除 `PlannerService._should_rebuild_steps_for_primary_category()`
- 兼容方式：
  - `step_contract_policy.should_rebuild_steps_for_primary_category(...)` 仍是唯一规则实现；
  - `PlannerService._build_llm_plan_assembly_callbacks()` 仅改为注入新的 rebuild adapter，不改变判断语义。
- 保护网：
  - 扩展 `tests/unit/test_planner_callback_factory.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - 按 `tests/unit/test_structure_guardrails.py` 同口径统计，`app/agent/planner.py` 当前为 1184 行；
  - `planner_callback_factory.py` 经过手工压缩样板后回到 497 行，未触发新增超大模块护栏；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1205 收紧到 1190；
  - focused 组合验证已达到 `19 passed, 37 deselected`；
  - 相关语法检查与 Ruff 检查已通过。
- 影响文件：
  - `app/agent/planning/planner_callback_factory.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_callback_factory.py`
  - `tests/unit/test_structure_guardrails.py`

## 移除 PlannerService._build_llm_plan_assembly_callbacks 并把装配迁到 runtime facade builder

- 决策：删除 `PlannerService._build_llm_plan_assembly_callbacks()`，把 LLM plan assembly callbacks 的装配迁到 `runtime_facade.build_planner_runtime_facade(...)` 中完成。
- 原因：
  - `_build_llm_plan_assembly_callbacks()` 只负责把已经外提的 callback builders 和 service/finalization callbacks 拼起来，本身不承载新的业务规则；
  - 继续把这层样板留在 `planner.py` 中，只会让主文件维持“中间装配层”厚度，不利于收敛为薄入口；
  - 该装配本来就只被 runtime facade 使用，把它下沉到 runtime facade builder 更符合依赖方向，也更利于后续继续拆 `planner.py`。
- 当前调整：
  - 删除 `PlannerService._build_llm_plan_assembly_callbacks()`
  - `build_planner_runtime_facade(...)` 新增 `clarification_policy_scope_keywords` 参数，并在 runtime 装配时直接构造 `build_llm_plan_assembly_callbacks`
  - `planner.py` 中新增 `_PLANNER_CLARIFICATION_POLICY_SCOPE_KEYWORDS` 常量，作为显式配置来源
- 兼容方式：
  - runtime facade 仍接收零参 `build_llm_plan_assembly_callbacks` callable；
  - LLM plan assembly policy、clarification policy、step rebuild policy 的实际规则实现不变，仅迁移调用装配位置。
- 保护网：
  - 调整 `tests/unit/test_planner_runtime_facade.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - 按 `tests/unit/test_structure_guardrails.py` 同口径统计，`app/agent/planner.py` 当前为 1163 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1190 收紧到 1170；
  - focused 组合验证已达到 `10 passed, 37 deselected`；
  - 相关语法检查与 Ruff 检查已通过。
- 影响文件：
  - `app/agent/planning/runtime_facade.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_runtime_facade.py`
  - `tests/unit/test_structure_guardrails.py`

## 移除 PlannerService._coerce_steps_callable 中间状态

- 决策：删除 `PlannerService.__init__` 中的 `_coerce_steps_callable` 持有状态，改为由 `runtime_facade.build_planner_runtime_facade(...)` 在装配时直接调用 `build_planner_coerce_steps(...)` 构造 `coerce_steps` callable。
- 原因：
  - `_coerce_steps_callable` 只服务于 runtime facade 注入，本身不是业务状态；
  - 让 `PlannerService` 长期持有这类“一次性装配产物”，会增加主类状态面，削弱“薄入口”目标；
  - 该 callable 本质上是 runtime 依赖，放回 runtime facade builder 更符合职责边界。
- 当前调整：
  - 删除 `PlannerService.__init__` 中 `_coerce_steps_callable` 的赋值
  - `build_planner_runtime_facade(...)` 改为直接装配 `coerce_steps=build_planner_coerce_steps(...)`
- 兼容方式：
  - `step_contract_policy.coerce_steps(...)` 与 `planner_callback_factory.build_planner_coerce_steps(...)` 的实际逻辑不变；
  - 仅改变 callable 的持有位置，不改变运行时行为。
- 保护网：
  - 调整 `tests/unit/test_planner_runtime_facade.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - 按 `tests/unit/test_structure_guardrails.py` 同口径统计，`app/agent/planner.py` 当前为 1159 行；
  - `PlannerService.__init__` 已从 21 行下降到 18 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1170 收紧到 1165；
  - focused 组合验证已达到 `10 passed, 37 deselected`；
  - 相关语法检查与 Ruff 检查已通过。
- 影响文件：
  - `app/agent/planning/runtime_facade.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_runtime_facade.py`
  - `tests/unit/test_structure_guardrails.py`

## 移除 PlannerService._build_steps 并让 runtime / step builder 直接依赖底层构建器

- 决策：删除 `PlannerService._build_steps()`，把步骤构建直接下沉到 `runtime_facade.build_planner_runtime_facade(...)` 和 `tests/unit/test_planner_step_builder_policy.py` 中对 `build_planner_steps(...)` 的直接依赖。
- 原因：
  - `_build_steps()` 已经是纯薄委托，只负责把 `build_planner_steps(...)` 与 `self._enrich_step_metadata`、`PlannerService` 绑定；
  - 继续保留这层方法只会让 `PlannerService` 维持额外入口，增加主类表面积；
  - 步骤构建规则本来就属于底层 step builder policy / callback factory，测试也应尽量锁定在该层，而不是依附 service façade。
- 当前调整：
  - 删除 `PlannerService._build_steps()`
  - `build_planner_runtime_facade(...)` 中新增本地 `_build_steps(**kwargs)`，直接调用 `build_planner_steps(...)`
  - `tests/unit/test_planner_step_builder_policy.py` 改为直接调用 `build_planner_steps(...)`
  - `tests/unit/test_planner_runtime_facade.py` 更新为验证 runtime builder 走真实 step builder 后的 fallback 结果
- 兼容方式：
  - `planner_callback_factory.build_planner_steps(...)` 仍是唯一步骤构建入口；
  - 运行时 fallback / LLM step rebuild 逻辑不变，仅去掉了 `PlannerService` 上的中间薄方法。
- 保护网：
  - 调整 `tests/unit/test_planner_runtime_facade.py`
  - 调整 `tests/unit/test_planner_step_builder_policy.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - 按 `tests/unit/test_structure_guardrails.py` 同口径统计，`app/agent/planner.py` 当前为 1137 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1165 收紧到 1145；
  - focused 组合验证已达到 `15 passed, 37 deselected`；
  - 相关语法检查与 Ruff 检查已通过。
- 影响文件：
  - `app/agent/planning/runtime_facade.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_runtime_facade.py`
  - `tests/unit/test_planner_step_builder_policy.py`
  - `tests/unit/test_structure_guardrails.py`

## 移除 PlannerService 的 metadata façade 薄入口

- 决策：删除 `PlannerService._enrich_step_metadata()` 与 `PlannerService._infer_step_metadata()`，让 runtime / step builder / 回归测试直接依赖 `self._step_metadata_facade.enrich_step_metadata(...)`。
- 原因：
  - 两个方法都已经只是把参数透传给 `PlannerStepMetadataFacade`，不再承载任何独立业务规则；
  - 保留这类薄入口只会继续扩大 `PlannerService` 的方法表面积，不利于把 service 收敛为“少量稳定入口 + 外提 façade/policy”；
  - metadata 的真实边界已经在 `PlannerStepMetadataFacade`，直接依赖该 façade 更符合当前结构事实。
- 当前调整：
  - `PlannerService.__init__` 先构造 `_step_metadata_facade`，再构造 `_runtime_facade`
  - 删除 `PlannerService._enrich_step_metadata()`
  - 删除 `PlannerService._infer_step_metadata()`
  - `build_planner_runtime_facade(...)` 与相关测试改为直接使用 `service._step_metadata_facade.enrich_step_metadata`
- 兼容方式：
  - `PlannerStepMetadataFacade.enrich_step_metadata(...)` 与 `infer_step_metadata_from_policy(...)` 的规则实现不变；
  - 仅删除 `PlannerService` 上的中间薄入口，不改变 metadata 合并与 traffic normalize 行为。
- 保护网：
  - 调整 `tests/unit/test_planner_runtime_facade.py`
  - 调整 `tests/unit/test_planner_step_builder_policy.py`
  - 调整 `tests/unit/test_policy_scope_regressions.py`
  - 调整 `tests/unit/test_traffic_road_inference.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - 按 `tests/unit/test_structure_guardrails.py` 同口径统计，`app/agent/planner.py` 当前为 1105 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1145 收紧到 1115；
  - focused 组合验证已达到 `38 passed, 37 deselected`；
  - 相关语法检查与 Ruff 检查已通过。
- 影响文件：
  - `app/agent/planning/runtime_facade.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_runtime_facade.py`
  - `tests/unit/test_planner_step_builder_policy.py`
  - `tests/unit/test_policy_scope_regressions.py`
  - `tests/unit/test_traffic_road_inference.py`
  - `tests/unit/test_structure_guardrails.py`

## 将 infer_step_metadata 装配迁入 step metadata facade builder

- 决策：在 `step_metadata_facade.py` 中新增 `build_planner_service_step_metadata_facade(...)`，把 `infer_step_metadata(...) + build_planner_step_metadata_inference_callbacks(...)` 的装配从 `PlannerService` 迁入 facade builder。
- 原因：
  - `PlannerService._infer_step_metadata_from_policy()` 与 `_build_step_metadata_inference_callbacks()` 已经只承担装配职责，不再承载独立业务规则；
  - metadata 推导的真实边界已经落在 `PlannerStepMetadataFacade` 与 `step_metadata_inference_policy`，继续把装配留在 `PlannerService` 中只会增加 service 入口厚度；
  - 把装配迁入 facade builder 后，`PlannerService` 可以只保留业务静态识别函数，而不再负责 metadata inference wiring。
- 当前调整：
  - 新增 `build_planner_service_step_metadata_facade(...)`
  - 删除 `PlannerService._infer_step_metadata_from_policy()`
  - 删除 `PlannerService._build_step_metadata_inference_callbacks()`
  - `PlannerService.__init__` 改为直接使用 `build_planner_service_step_metadata_facade(...)`
- 兼容方式：
  - `infer_step_metadata(...)` 与 `build_planner_step_metadata_inference_callbacks(...)` 的规则实现不变；
  - 仅迁移装配位置，不改变 metadata inference / merge / normalize 的行为。
- 保护网：
  - 扩展 `tests/unit/test_planner_step_metadata_facade.py`
  - 继续复用 `tests/unit/test_planner_runtime_facade.py`
  - 继续复用 `tests/unit/test_planner_step_builder_policy.py`
  - 继续复用 `tests/unit/test_policy_scope_regressions.py`
  - 继续复用 `tests/unit/test_traffic_road_inference.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - 按 `tests/unit/test_structure_guardrails.py` 同口径统计，`app/agent/planner.py` 当前为 1085 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1115 收紧到 1095；
  - focused 组合验证已达到 `43 passed, 37 deselected`；
  - 相关语法检查与 Ruff 检查已通过。
- 影响文件：
  - `app/agent/planning/step_metadata_facade.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_step_metadata_facade.py`
  - `tests/unit/test_structure_guardrails.py`

## 删除 PlannerService._build_recommended_route 死代码

- 决策：删除 `PlannerService._build_recommended_route()`，不再保留这层未被任何调用方使用的 route wrapper。
- 原因：
  - 当前仓库中没有任何代码路径引用 `PlannerService._build_recommended_route()`；
  - route 推荐逻辑的真实入口已经是 `route_policy.derive_recommended_route(...)` 和 `route_policy.build_recommended_route(...)`，继续保留 service 上的未使用 wrapper 只会制造误导；
  - 这属于低风险“减法”改动，符合现阶段“可验证、可拆”的目标。
- 当前调整：
  - 删除 `PlannerService._build_recommended_route()`
  - 删除 `planner.py` 中对应未使用的 `build_recommended_route` import
- 兼容方式：
  - `route_policy.py` 中的实际推荐路由逻辑不变；
  - runtime 与 plan finalization 继续通过 `_derive_recommended_route()` 工作，不影响外部行为。
- 保护网：
  - 继续复用 `tests/unit/test_planner_runtime_facade.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - 按 `tests/unit/test_structure_guardrails.py` 同口径统计，`app/agent/planner.py` 当前为 1071 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1095 收紧到 1080；
  - focused 组合验证已达到 `10 passed, 37 deselected`；
  - 相关语法检查与 Ruff 检查已通过。
- 影响文件：
  - `app/agent/planner.py`
  - `tests/unit/test_structure_guardrails.py`

## 删除 PlannerService 的 fallback / execution_mode wrapper

- 决策：删除 `PlannerService._build_fallback_plan()` 与 `PlannerService._resolve_execution_mode()`，改为让 `build_plan_async()` 直接调用 `self._runtime_facade.build_fallback_plan(...)`，并让 finalization callback 直接依赖 `execution_policy.resolve_execution_mode(...)`。
- 原因：
  - 这两个方法都只是单行 wrapper，不承载业务规则；
  - fallback 的真实边界已经在 `PlannerRuntimeFacade.build_fallback_plan(...)`，执行模式的真实边界已经在 `execution_policy.resolve_execution_mode(...)`；
  - 继续把这些 wrapper 留在 `PlannerService` 中只会增加 service 方法表面积，不利于收敛为稳定入口集合。
- 当前调整：
  - 删除 `PlannerService._build_fallback_plan()`
  - 删除 `PlannerService._resolve_execution_mode()`
  - `build_plan_async()` 改为直接调用 `self._runtime_facade.build_fallback_plan(state)`
  - `_build_execution_plan_finalization_callbacks()` 改为直接注入 `resolve_execution_mode`
- 兼容方式：
  - `PlannerRuntimeFacade.build_fallback_plan(...)` 与 `execution_policy.resolve_execution_mode(...)` 的实现不变；
  - 仅移除 service 中的中间 wrapper，不改变 fallback 路径或 execution mode 规则。
- 保护网：
  - 继续复用 `tests/unit/test_planner_runtime_facade.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - 按 `tests/unit/test_structure_guardrails.py` 同口径统计，`app/agent/planner.py` 当前为 1060 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1080 收紧到 1065；
  - focused 组合验证已达到 `10 passed, 37 deselected`；
  - 相关语法检查与 Ruff 检查已通过。
- 影响文件：
  - `app/agent/planner.py`
  - `tests/unit/test_structure_guardrails.py`

## 将 resolve_planner_classification 装配迁入 runtime facade builder

- 决策：删除 `PlannerService._resolve_planner_classification()`，改为在 `runtime_facade.build_planner_runtime_facade(...)` 中直接基于 `type(service)._build_static_policy_bundle()` 装配分类 callable。
- 原因：
  - `_resolve_planner_classification()` 已经只承担 `resolve_planner_classification(...) + static policy bundle` 的装配职责，不承载独立规则；
  - 分类的真实规则边界已经在 `primary_category_policy.resolve_planner_classification(...)` 与 `PlannerStaticPolicyBundle`；
  - 把装配迁入 runtime facade builder 后，`PlannerService` 不再持有这层薄方法，且不影响规则实现。
- 当前调整：
  - 删除 `PlannerService._resolve_planner_classification()`
  - `build_planner_runtime_facade(...)` 中新增本地 `_resolve_planner_classification(**kwargs)`，直接调用 `primary_category_policy.resolve_planner_classification(...)`
  - `tests/unit/test_planner_runtime_facade.py` 更新为验证 runtime builder 会走新的 static policy bundle callback 路径
- 兼容方式：
  - `primary_category_policy.resolve_planner_classification(...)` 与 `PlannerService._build_static_policy_bundle()` 的实现不变；
  - 仅迁移装配位置，不改变分类决策逻辑。
- 保护网：
  - 调整 `tests/unit/test_planner_runtime_facade.py`
  - 继续复用 `tests/unit/test_planner.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - 按 `tests/unit/test_structure_guardrails.py` 同口径统计，`app/agent/planner.py` 当前为 1041 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `planner.py` 预算从 1065 收紧到 1045；
  - focused 组合验证已达到 `10 passed, 37 deselected`；
  - 相关语法检查与 Ruff 检查已通过。
- 影响文件：
  - `app/agent/planning/runtime_facade.py`
  - `app/agent/planner.py`
  - `tests/unit/test_planner_runtime_facade.py`
  - `tests/unit/test_structure_guardrails.py`

## 将 route 参数装配迁入 route_rules

- 决策：在 `app/agent/argument_resolution/route_rules.py` 中新增 `resolve_route_arguments(...)`，把 `ArgumentResolver._resolve_route_arguments()` 的主体迁入 route 规则层；`ArgumentResolver` 只保留 category / executor 分发。
- 原因：
  - 当前 `service`、`report`、`policy`、`traffic` 都已经下沉到各自 `*_rules.py`，只有 route 解析主体还滞留在 `ArgumentResolver`，职责不对称；
  - route 参数装配本质上也是纯规则聚合，边界应与其它参数规则保持一致；
  - 迁移后 `ArgumentResolver` 更接近“薄分发器”，更利于后续继续治理 `resolve_for_executor()` 的分支耦合。
- 当前调整：
  - `route_rules.py` 已新增 `resolve_route_arguments(...)`
  - `ArgumentResolver.resolve()` / `resolve_for_executor()` 已改为直接调用 `resolve_route_arguments(...)`
  - 删除 `ArgumentResolver._resolve_route_arguments()`
  - 删除 `ArgumentResolver._infer_travel_mode()`（因 route 解析主体迁出后已无调用方）
- 兼容方式：
  - `resolve_od(...)`、`extract_od_pair(...)`、`infer_travel_mode(...)` 的规则实现不变；
  - 仅迁移 route 参数装配位置，不改变最终 `ResolvedArguments` 结构。
- 保护网：
  - 扩展 `tests/unit/test_argument_resolver_helper_policy.py`
  - 继续复用 `tests/unit/test_od_route_and_traffic_routing.py`
  - 继续复用 `tests/unit/test_traffic_road_inference.py`
  - 继续复用 `tests/unit/test_structure_guardrails.py`
- 已验证事实：
  - `app/agent/argument_resolver.py` 当前为 194 行；
  - `app/agent/argument_resolution/route_rules.py` 当前为 182 行；
  - `ArgumentResolver` 当前最长方法已降为 `resolve_for_executor` 33 行、`resolve` 18 行；
  - `tests/unit/test_structure_guardrails.py` 已将 `argument_resolver.py` 预算从 375 收紧到 210；
  - focused 组合验证已达到 `74 passed`；
  - 相关语法检查与 Ruff 检查已通过。
- 影响文件：
  - `app/agent/argument_resolution/route_rules.py`
  - `app/agent/argument_resolver.py`
  - `tests/unit/test_argument_resolver_helper_policy.py`
  - `tests/unit/test_structure_guardrails.py`

## 重新集中 ToolNode 的 current_step_id 读取

- 决策：把 `current_step_id` 读取重新收回 `_resolve_current_step_id(...)`。
- 原因：该读取在 `tool_node.py` 内出现两次，集中后能减少重复表达式并保持调用点一致，同时不引入新的业务逻辑。
- 影响文件：
  - `app/agent/nodes/tool_node.py`

## 收缩 ReportNode 的重复过滤逻辑

- 决策：将 `report_node.py` 中 `_build_compact_report_context()` 的重复事件过滤改为复用已有 `_filter_report_items(...)`。
- 原因：报告节点已经有统一的过滤 helper，继续保留手写列表推导只会制造重复表达式，且不利于后续继续抽取渲染逻辑。
- 影响文件：
  - `app/agent/nodes/report_node.py`

## 删除 AnswerNode 中未使用的薄壳方法

- 决策：删除 `AnswerNode` 中没有调用面的 query/focus wrapper，只保留测试和稳定入口仍在使用的方法。
- 原因：这些方法只是转发到 `prompt_policy` / `fallback_policy`，既不承担业务规则，也没有实际调用面，继续保留只会让节点更像“转发壳堆积点”。
- 影响文件：
  - `app/agent/nodes/answer_node.py`

## 将 ExecutorResult 归一化下沉到 state.py

- 决策：把 `coerce_executor_result(...)` 从 `network_report_renderer.py` 下沉到 `app/agent/state.py`。
- 原因：这段逻辑本质上是对 `ExecutorResult` 的稳定归一化构造，不属于 markdown 渲染职责；下沉后 renderer 只保留渲染与行组装职责，`prompt_policy` / `network_report_policy` 也可以直接依赖状态层。
- 影响文件：
  - `app/agent/state.py`
  - `app/agent/network_report_renderer.py`
  - `app/agent/answering/prompt_policy.py`
  - `app/agent/answering/network_report_policy.py`

## 将通用报表过滤原语下沉到 event_filter.py

- 决策：把 `first_non_empty(...)` 和 `should_filter_major_report_event(...)` 提升到 `app/agent/event_filter.py`。
- 原因：`network_report_renderer.py` 里原本自己背着通用首值归一和 majorTopN 过滤规则，和 `event_filter.py` 的职责重叠；下沉后不同渲染器和策略可以共享同一套过滤原语。
- 影响文件：
  - `app/agent/event_filter.py`
  - `app/agent/network_report_renderer.py`

## 拆分 network_report_renderer 为 renderer / table / text 三层

- 决策：将 `network_report_renderer.py` 收缩为薄入口，把表行构建下沉到 `app/agent/network_report_table.py`，把行文本格式化和首值归一规则下沉到 `app/agent/network_report_text.py`。
- 原因：原 renderer 同时承担了结果归一、路由解析、road profile 识别、行构建和文本格式化；拆成三层后，每层职责都能被独立测试，也更符合“先可拆，再降复杂度”的目标。
- 影响文件：
  - `app/agent/network_report_renderer.py`
  - `app/agent/network_report_table.py`
  - `app/agent/network_report_text.py`

## 将上下文消息序列化与时间提示外提到独立模块

- 决策：新增 `app/agent/context_messages.py`，承接 `message_entity_to_input_message(...)`、`serialize_input_messages(...)`、`deserialize_input_messages(...)` 和 `build_current_datetime_context(...)`。
- 原因：这些逻辑属于消息转换和系统时间提示构造，不应继续混在 `ContextBuilder` 中；外提后 `context_builder.py` 更接近纯上下文编排职责。
- 影响文件：
  - `app/agent/context_messages.py`
  - `app/agent/context_builder.py`
  - `app/memory/summarizer.py`
  - `app/memory/manager.py`
  - `app/agent/answering/context_assembler.py`
  - `tests/unit/test_context_builder.py`

## 将 report_node 的纯格式化与结果构建外提到独立模块

- 决策：新增 `app/agent/report_result_builder.py`，承接 network report 的结果归一化和 prompt 文本渲染。
- 原因：`report_node.py` 原本同时承担工具调用、JSON 解析、结果归一化、表格文案拼装和事件过滤；把纯转换逻辑外提后，节点就能收敛为更薄的执行外壳。
- 影响文件：
  - `app/agent/nodes/report_node.py`
  - `app/agent/report_result_builder.py`
  - `tests/unit/test_structure_guardrails.py`

## 将 Planner 的交通元数据 wrapper 外提到规则模块

- 决策：删除 `PlannerService` 中纯交通元数据包装层，让 `PlannerService.__init__` 直接注入 `normalize_traffic_metadata(...)` 的闭包，并把对应测试改为直接校验 policy 模块。
- 原因：这些 wrapper 只是在 service 上重复转发规则函数，没有独立职责；保留它们会继续膨胀 `planner.py` 的表面积，也会模糊真实规则边界。
- 影响文件：
  - `app/agent/planner.py`
  - `tests/unit/test_planner.py`
  - `app/agent/planning/step_metadata_facade.py`

## 将 ServiceNode 的结果构建外提到独立模块

- 决策：新增 `app/agent/service_result_builder.py`，承接 service area 的 normalized result 构建和上下文渲染。
- 原因：`service_node.py` 原本同时承担工具调用、目录短路、响应解析、结果归一化和上下文拼接；把纯格式化逻辑外提后，节点职责更清晰，也更便于后续继续收缩。
- 影响文件：
  - `app/agent/nodes/service_node.py`
  - `app/agent/service_result_builder.py`
  - `tests/unit/test_structure_guardrails.py`

## 将 route helper 规则补齐为独立可测试原语

- 决策：在 `app/agent/planning/route_helper_policy.py` 中新增 `looks_like_od_query(...)`，并将 route helper 规则测试改为直接依赖 policy 模块的真实 bundle。
- 原因：OD 判断原语不应只存在于 `PlannerService` 壳层；把它补进 route helper policy 后，后续删除 planner 上对应薄壳会更直接。
- 影响文件：
  - `app/agent/planning/route_helper_policy.py`
  - `tests/unit/test_planner_route_helper_policy.py`

## 将 Planner 的 route helper / OD wrapper 外提并收敛

- 决策：删除 `PlannerService` 中已无独立职责的地名清洗、非路线上下文、直达路况、收费站归属等 wrapper，并把 `planner_policy_bundle` 的 route helper 装配改为直接依赖 `route_helper_policy` 的模块级原语。
- 原因：这些方法只是把已经存在的 policy 逻辑再转发一遍，留在 `PlannerService` 里会继续放大主类体积，也会让“唯一实现”不清晰。
- 影响文件：
  - `app/agent/planner.py`
  - `app/agent/planning/planner_policy_bundle.py`
  - `tests/unit/test_planner_route_helper_policy.py`

## 将 Planner runtime / LLM plan 规整入口从 Service 薄壳移回 policy 模块

- 决策：删除 `PlannerService` 中仅转发 runtime façade、JSON payload、step contract、推荐路由和日志序列化的薄壳方法；`runtime_facade.py` 直接依赖 `planner_payload_policy.py`、`primary_category_policy.py`、`step_contract_policy.py` 和 `route_policy.py` 的模块函数。
- 原因：这些方法不包含 service 级编排，只是把已拆出的策略函数重新挂回 `PlannerService`，会让主类继续像工具箱一样膨胀；改为直接依赖 policy 模块后，职责归属更清晰，测试也更接近真实边界。
- 影响文件：
  - `app/agent/planner.py`
  - `app/agent/planning/runtime_facade.py`
  - `app/agent/planning/primary_category_policy.py`
  - `tests/unit/test_structure_guardrails.py`

## 将 ToolNode 的状态解析和 step result 组装外提

- 决策：新增 `app/agent/tool_node_policy.py`，把 current step 解析、runtime MCP 工具解析、内置工具选择和工具 step result 组装从 `ToolNode` 中外提。
- 原因：这些逻辑只依赖 `AgentState`、`ExecutionPlan` 和工具调用结果，不需要持有 LLM client、MCP manager、message repository 或 LangGraph prebuilt node；继续留在 `ToolNode` 会让节点同时承担执行循环和状态组装职责。
- 影响文件：
  - `app/agent/nodes/tool_node.py`
  - `app/agent/tool_node_policy.py`
  - `tests/unit/test_tool_node_policy.py`
  - `tests/unit/test_structure_guardrails.py`

## 保留测试可替换入口和时间上下文可替换性

- 决策：`ContextBuilder` 通过 `context_messages.build_current_datetime_context()` 模块访问时间提示；`llm_client.py` 保留 `init_chat_model(...)` 作为测试替换入口，真实路径仍委托 `ChatOpenAI`。
- 原因：这两个入口是现有 characterization tests 的保护点。拆分模块时如果直接绑定函数引用或删除 seam，会让测试无法稳定替换外部时间和真实 LLM 构造，降低“可验证”能力。
- 影响文件：
  - `app/agent/context_builder.py`
  - `app/clients/llm_client.py`
  - `app/knowledge/ragflow/client.py`

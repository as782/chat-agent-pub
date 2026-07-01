# 不可遗忘事实

## 用户明确要求

- 沟通语言优先使用中文。
- 分析和执行要基于当前仓库事实，不凭空假设。
- 涉及代码审计时，需要保持资深 Python 架构师和代码审计专家视角。
- `.codex-goal/` 用于保存“当前任务”的记忆。
- `AGENTS.md` 用于保存“项目长期规则”。
- 当前最关心的问题是项目代码结构不清晰。
- 当前核心痛点是单文件包含大量业务代码、不同模块耦合严重。
- 当前影响是问题修复排查困难，新功能添加会导致业务代码越来越臃肿、维护困难。
- 当前优化优先级应调整为：优先解决结构和模块边界问题，后续再优化其他问题。

## Git / Commit 约束

- commit 信息使用中文。
- commit 类型遵循：
  - `feat`：添加新特性。
  - `fix`：修复 bug。
  - `docs`：仅修改文档。
  - `style`：仅修改空格、格式缩进、标点等，不改变代码逻辑。
  - `refactor`：代码重构，没有加新功能或修复 bug。
  - `perf`：增加代码进行性能测试。
  - `test`：增加测试用例。
  - `chore`：改变构建流程，或者增加依赖库、工具等。
- commit 信息格式：

```text
feat: 添加了xx功能，实现了xxxx
- xxxx
- xxxx
```

## 当前仓库状态事实

- 用户要求创建或使用 `refactor` 分支。
- 切换分支前，工作区存在 `.env` 未提交修改。
- `.env` 的修改不属于当前任务范围，不能擅自处理。
- 结构热点文件包括：
  - `app/agent/planner.py`
  - `app/agent/nodes/answer_node.py`
  - `app/agent/nodes/traffic_node.py`
  - `app/clients/llm_client.py`
  - `app/services/chat_service.py`
  - `app/mcp/manager.py`
  - `app/agent/argument_resolver.py`

## 禁止事项

- 未经用户明确要求，不要修改业务代码。
- 未经用户明确要求，不要自动格式化文件。
- 未经用户明确要求，不要创建额外文件。
- 不要擅自处理、覆盖、还原用户已有的未提交变更。

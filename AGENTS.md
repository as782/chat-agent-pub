# 项目长期规则

## 协作原则

- 优先使用中文沟通。
- 修改前先确认当前仓库事实，避免基于假设行动。
- 保护用户已有变更，不擅自覆盖、还原或清理未提交内容。
- 未经明确要求，不要修改业务代码。
- 未经明确要求，不要自动格式化文件。
- 未经明确要求，不要创建额外文件。

## 当前任务记忆

- `.codex-goal/` 用于保存当前任务的短期记忆。
- `.codex-goal/objective.md` 记录原始目标、范围、验收标准。
- `.codex-goal/memory.md` 记录用户明确说过的不可遗忘事实。
- `.codex-goal/decisions.md` 记录中途做出的设计决策、原因和影响文件。
- `.codex-goal/progress.md` 记录已完成、正在做、未完成、阻塞项。
- `AGENTS.md` 只记录项目长期规则，不记录一次性任务流水。

## 编码与模块治理规范

### 规范依据

- Python 通用风格优先参考官方规范：
  - PEP 8：命名、导入、布局、可读性。
  - PEP 257：docstring 结构与写法。
  - PEP 484：类型标注与跨模块类型表达。
  - Python `typing` 官方文档：类型标注进阶用法。
- 工程可读性与文档可维护性额外参考：
  - Google Python Style Guide：补充 docstring、注释、可读性写法。
- 本项目额外增加的“函数长度 / 文件行数 / 模块边界 / 热点文件治理”属于项目级工程约束，目标是降低当前仓库的耦合、超大文件和维护风险。
- 当“快速实现”与“结构清晰”冲突时，默认优先保持结构清晰；确需临时兼容时，必须记录原因和后续迁移方向。
- 当外部通用规范与仓库已有事实冲突时，优先级为：
  - 当前仓库 `pyproject.toml` 与 lint 配置。
  - 本 `AGENTS.md` 的项目治理规则。
  - PEP 8 / PEP 257 / Python 官方文档。
  - Google Python Style Guide 作为补充参考。

### 代码编写硬标准

- 任何新代码默认要先问自己：它属于哪一层、上游是谁、下游是谁、是否会把业务规则带进不该承载规则的层。
- 函数和方法只允许表达单一职责；如果需要出现“以及 / 同时 / 顺便负责”，默认说明职责已经混杂。
- 公开函数、复杂私有函数、Agent / RAG / Tool 核心函数必须有 docstring，至少说明职责、输入、输出、副作用、异常或降级行为。
- 函数命名优先使用“动作 + 业务对象/结果”，例如 `build_xxx`、`resolve_xxx`、`apply_xxx`、`load_xxx`、`render_xxx`，避免 `handle_xxx`、`process_xxx`、`do_xxx` 这类弱语义命名。
- 单个函数建议不超过 40 行；复杂函数原则上不超过 80 行。超过时必须拆成参数解析、业务判断、外部调用、结果转换、错误处理等更小单元。
- 函数参数建议不超过 5 个；超过时优先引入 dataclass、Pydantic model 或配置对象，不要继续拉长参数列表。
- 变量名必须表达真实业务含义，禁止使用 `data`、`info`、`obj`、`tmp` 承载核心业务逻辑。
- 布尔变量必须带判断语义，例如 `is_`、`has_`、`should_`、`can_`、`needs_`、`allow_`，禁止使用 `flag`、`status`、`state` 这类空泛命名。
- 集合变量必须体现容器语义：列表用复数名词或 `*_list`，集合用 `*_set`，映射用 `*_map`、`*_by_id`、`*_by_key`，ID 列表用 `*_ids`。
- 跨模块传递的数据优先使用明确类型：dataclass、Pydantic model、TypedDict、Enum；不要在多个模块之间传递含义不明的裸 dict。
- 一个模块只表达一个主要职责；模块名必须能直接看出它更像 `policy`、`service`、`adapter`、`repository`、`builder`、`renderer` 还是 `node`。
- `prompts`、`context`、`memory`、`policy`、`resolver`、`builder`、`renderer`、`assembler` 这类命名必须名实一致，禁止拿 `utils`、`helpers`、`common`、`misc` 之类泛化模块承载核心逻辑。
- `__init__.py` 只做轻量导出或稳定接口聚合，不承担业务编排、注册副作用或网络初始化。
- 分层必须单向：API 只负责请求/响应，Application 负责流程编排，Agent 负责图编排与节点协议，Domain 负责业务规则，Infrastructure 负责外部系统适配，Persistence 负责持久化。
- 任何跨层反向依赖都必须先说明原因；默认禁止为了省事互相 import。
- 普通模块建议不超过 300 行，复杂业务模块原则上不超过 500 行。
- 超过 500 行的文件必须先评估拆分；超过 800 行视为结构风险，默认只允许修 bug、提取函数/类/策略/服务或做迁移兼容。
- 超过 1000 行的文件禁止继续追加新业务分支、路由、协议或工具适配，只允许最小修复和向外提取。
- 单个类建议不超过 200 行；超过 300 行必须优先拆成协作对象，而不是继续堆方法。
- 如果同一文件同时出现 API 处理、业务规则、外部系统调用三类职责，必须拆分。
- 如果一次需求预计会给单文件新增超过 150 行逻辑代码，必须先做结构设计，再开始实现。
- 任何把输入解析、业务判断、外部调用、结果组装都放进同一文件的做法，都视为结构风险。
- 注释只解释“为什么这样做”，不要重复代码表面含义；复杂兼容逻辑、历史原因、临时 workaround 必须写明迁移方向。
- 禁止留下没有责任人的模糊注释，例如“以后优化”“暂时这样”。
- 重构前先补行为保护测试；新增模块优先做到脱离真实外部系统也能独立测试。
- Agent / RAG / Tool 核心链路必须显式拆分：
  - Answer：context assembly、prompt selection、LLM invocation、postprocess、fallback。
  - RAG：query rewrite、retriever、rerank/filter、citation/source formatting、no-answer fallback。
  - Tool / MCP：tool discovery、schema validation、execution、result normalization、audit logging。
- Prompt 模板应集中管理，业务分支必须在代码中显式表达，禁止把复杂判断藏进模板。

### 总体原则

- 优先保持代码结构清晰，避免为了快速实现把新功能继续堆进已有大文件。
- 新增能力前，先判断其职责归属；没有清晰归属时，先设计模块边界，再写实现。
- 修改已有大文件时，优先采用“提取小模块 + 保持外部行为不变”的方式逐步治理。
- 不允许在单个函数、单个类、单个文件中混合过多职责。
- 不允许为了复用方便引入反向依赖或跨层调用。
- 业务规则、Agent 编排、外部系统适配、API DTO、持久化模型应分层放置。

### 目录与模块边界

- `app/agent/` 只放 Agent 编排、状态流转、提示词装配、检索决策、节点协作和与 Agent 直接相关的领域逻辑。
- `app/tools/` 只放外部工具或第三方系统的适配层，不在这里写核心业务决策。
- `app/api/` 或同类接口层只放请求解析、响应组装、参数校验和接口级 DTO，不承载复杂业务规则。
- `app/services/`、`app/crud/`、`app/repositories/` 或同类持久化层只放数据访问、领域服务和事务边界，不直接拼接接口响应。
- `prompts`、`context`、`memory`、`policy`、`resolver`、`builder` 这类模块名必须和职责一致，禁止用 `utils`、`helpers`、`common` 之类不说明职责的命名去承载核心逻辑。
- 如果一个模块同时承担“编排、计算、转换、持久化、外部调用”中的三类及以上职责，必须优先拆分。
- 新增文件时，优先按“业务对象/能力”拆分，而不是按工具函数数量拆分。
- 目录边界一旦确定，跨层调用必须显式说明原因；默认只允许单向依赖，禁止为了省事互相反向 import。

### 兼容入口（Facade / Compatibility Layer）治理规则

- 兼容入口文件只做纯 re-export，不包含业务逻辑、副作用或初始化代码。
- 所有 facade 文件必须在模块 docstring 中标注：
  - ``.. deprecated::`` 标记。
  - 指向真实模块路径的迁移指引。
  - 删除前置条件（引用清零 + 测试通过 + Ruff 通过）。
- facade 文件分为三类：
  - **长期保留**：被大量外部入口依赖的稳定公共入口（如 ``state.py``、``graph.py``、``planner.py``），优先迁移依赖后再评估是否废弃。
  - **短期迁移**：仍有少量引用的兼容入口，先迁移引用到真实模块路径，再删除 facade。
  - **可直接删除**：经 ``rg`` 确认在 ``app/ tests/ scripts/ docs/ benchmarks/`` 中零引用的薄 facade。
- 删除任何 facade 前必须满足：
  - ``rg`` 在全仓库无旧路径引用。
  - ``ruff check`` 通过。
  - ``pytest tests/unit -q`` 全部通过。
- 内部业务代码优先使用真实模块路径（如 ``app.agent.traffic.query_executor``、``app.agent.report.network_table``），不得继续依赖 ``app.agent/`` 根目录下的旧 facade。
- ``__init__.py`` 只做轻量导出或稳定接口聚合，不通过 ``__init__.py`` 链间接暴露 facade。
- 禁止新建薄 facade；新增模块应直接放在正确的子包中，旧路径通过迁移引用而非新增 facade 来兼容。

#### 残留高风险 facade 的依赖治理

以下 4 个公共入口 facade **不删除**，但内部业务代码 (`app/`) 禁止继续依赖旧路径：

| Facade | 真实路径 | 允许引用范围 |
|--------|---------|-------------|
| ``app/agent/state.py`` | ``app.agent.core.state`` | 仅 ``tests/`` 兼容性测试、外部入口 |
| ``app/agent/prompts.py`` | ``app.agent.prompts.common`` | 仅 ``tests/`` 兼容性测试 |
| ``app/agent/planner.py`` | ``app.agent.core.planner`` | 仅 ``tests/`` 兼容性测试 |
| ``app/agent/graph.py`` | ``app.agent.core.graph`` | 仅 ``tests/`` 兼容性测试 |

- ``app/`` 下所有业务代码必须使用真实路径导入。
- 新增代码禁止使用根路径 facade 导入。
- 如需验证 facade 兼容性，在 ``tests/`` 中专门编写 compatibility test。

### Python 基础风格

- 使用 Python 3.11 语法特性，但避免炫技式写法。
- 遵循当前 `pyproject.toml` 中 Ruff 配置：
  - `line-length = 100`
  - `target-version = "py311"`
  - lint 规则包括 `E`、`F`、`I`、`B`、`UP`
  - 使用双引号。
  - 使用 4 空格缩进。
- 新增代码应能通过 Ruff 检查。
- 除非用户明确要求，不要对无关文件做格式化。
- 导入遵循 PEP 8：
  - import 放在文件顶部，位于模块注释和 docstring 之后。
  - 导入分组顺序为：标准库、第三方库、本地模块。
  - 每组之间保留一个空行。
  - 禁止 `from xxx import *`。
  - 禁止一行内写多个语句，避免 `if x: do_y()` 这类 compound statements。
  - 非必要不要使用函数内局部导入；只有为了解决循环依赖、可选依赖或启动性能问题时才允许，并应写清原因。
- 优先使用绝对导入；只有在同一包内、且相对导入明显更清晰时才使用显式相对导入。
- 类型标注应覆盖公开函数、服务方法、复杂返回值和跨模块数据结构。
- 复杂分支条件应优先提取成具名布尔变量或判断函数，避免在 `if` / `return` 中堆叠长逻辑表达式。
- 对文件、网络、数据库连接、锁等资源，优先使用上下文管理器，避免隐式资源泄漏。
- 不要使用可变对象作为默认参数；列表、字典、集合等默认值统一使用 `None` 再在函数内部初始化。
- 禁止使用裸 `except:`；必须捕获明确异常类型。
- 禁止静默吞异常；确实需要降级时，必须记录可排查的结构化日志。
- 禁止在业务代码中硬编码密钥、令牌、私有 URL、环境专属配置。
- `__init__.py` 应尽量保持轻量，避免隐式初始化重逻辑、网络连接或注册副作用。

### 文件行数限制

- 普通模块建议不超过 300 行。
- 复杂业务模块原则上不超过 500 行。
- 超过 500 行必须优先评估拆分。
- 超过 800 行视为结构风险，除非有明确迁移计划，不允许继续追加新功能。
- 超过 1000 行的文件只允许做以下类型改动：
  - 修复明确 bug。
  - 增加测试保护下的低风险改动。
  - 向外提取函数、类、策略或领域服务。
  - 添加迁移兼容层。
- 单个类建议不超过 200 行。
- 超过 300 行的类必须优先评估拆分为协作对象，而不是继续向类内追加方法。
- 禁止把新业务能力直接追加到已经超过 800 行的文件中。
- 文件拆分优先按职责拆，而不是按工具函数数量机械拆。
- 当一个文件接近 300 行时，新增代码前必须先判断能否抽出独立函数、独立类或独立模块。
- 当一个文件超过 500 行时，后续变更默认优先考虑“先拆再加”，而不是在原文件里继续堆逻辑。
- 当一个文件超过 800 行时，除修复和抽取外，不允许继续追加新的业务分支、路由、协议或工具适配。
- 任何把同一条业务链路的输入解析、业务判断、外部调用、结果组装都放进一个文件的做法，都视为结构风险，必须拆分。

### 结构拆分触发条件

- 每个模块、类、函数都应能用一句话描述其单一职责；如果描述时必须出现“以及 / 同时 / 顺便负责”，默认视为职责已经混杂。
- 满足以下任一条件时，默认先做拆分设计，再开始写实现：
  - 同一文件中同时出现 API 处理、业务规则、外部系统调用三类职责。
  - 同一类同时依赖 4 个及以上 service / client / repository / manager。
  - 一次需求预计会给单文件新增超过 150 行逻辑代码。
  - 一个函数同时负责参数解析、规则判断、外部调用、结果组装、异常处理中的 3 类及以上职责。
  - 新功能需要在同一个超大文件的多个不相邻区域反复插入逻辑。
- 满足拆分条件时，优先顺序是：
  - 先提取纯函数和无状态 helper。
  - 再提取 policy / strategy / builder / assembler。
  - 再提取 service、domain service、adapter、repository 边界。
  - 最后再考虑是否需要调整对外入口。
- 拆分目标是“外部行为不变、内部职责收敛”，不是为了制造更多层级或目录。
- 如果为了兼容旧入口而保留 façade / compatibility layer，必须让新旧边界清晰可识别。
- 禁止把“不知道放哪”的逻辑默认塞进 `utils.py`、`helpers.py`、`common.py`、`misc.py` 一类兜底模块；出现这种情况时，先补职责设计，再决定归属。

### 函数和方法规范

- 单个函数建议不超过 40 行。
- 复杂函数原则上不超过 80 行。
- 超过 80 行必须考虑拆分为：
  - 参数解析函数。
  - 业务判断函数。
  - 外部调用函数。
  - 结果转换函数。
  - 错误处理函数。
- 函数只做一类事情；函数名应准确描述行为。
- 函数名应优先体现“动作 + 业务对象/结果”，例如 `build_route_summary`、`normalize_policy_subject`，避免 `handle_xxx`、`process_xxx` 这类弱语义命名。
- 函数参数建议不超过 5 个；超过时应引入 dataclass、Pydantic model 或配置对象。
- 不要使用布尔参数控制复杂分支；优先拆成两个语义明确的方法。
- 避免深层嵌套，嵌套层级原则上不超过 3 层。
- 同一函数中的独立分支数量原则上不超过 5 个；超过时优先提取子判断函数、策略对象或结果组装函数。
- 对外公开方法的返回语义必须稳定；如果返回值既可能是业务结果又可能是错误控制信号，应拆为显式结果模型、状态枚举或异常。
- 优先使用早返回减少缩进。
- 公开方法必须有清晰的输入输出类型。
- 跨模块调用的方法应避免返回随意 dict；优先返回明确模型。
- 异步函数只在确实涉及 I/O、并发等待或异步框架接口时使用。
- 公开函数和复杂私有函数都应有明确 docstring 或紧贴函数的说明注释，说明职责、输入输出和副作用。
- 函数名优先使用“动作 + 业务对象/结果”的组合，例如 `build_xxx`、`resolve_xxx`、`apply_xxx`、`load_xxx`、`render_xxx`，避免语义过弱的 `handle_xxx`、`process_xxx`、`do_xxx`。
- 参数超过 5 个时，优先引入 dataclass、配置对象或输入模型，不要继续扩展长参数列表。
- 布尔参数只适合控制很小的二分行为；如果一个布尔参数会分裂出复杂路径，必须拆成两个语义明确的方法。
- 复杂逻辑必须显式命名中间变量，禁止把长条件、长转换和长拼接直接塞进一行表达式里。
- 任何带重试、降级、缓存、超时、幂等、状态写回或网络副作用的函数，必须在 docstring 中说明这些行为。
- 任何对外公开方法的返回值如果要被多个模块依赖，必须保持结构稳定，不能临时往 dict 里堆字段。

### 注释和 Docstring 规范

- 注释解释“为什么这样做”，不要重复代码表面含义。
- 复杂业务规则、历史兼容逻辑、临时 workaround 必须写明原因。
- 公开模块、公开类、公开服务、复杂策略类、Agent / RAG / Tool 核心对象默认应提供 docstring。
- docstring 遵循 PEP 257：
  - 使用三引号双引号 `"""`。
  - 单行 docstring 写成一句话并以句号结尾。
  - 多行 docstring 使用“摘要行 + 空行 + 详细说明”结构。
  - 不要在 docstring 中重复函数签名。
- 复杂公开函数、服务方法、adapter 方法默认使用 Google 风格分节，按需使用：
  - `Args:`
  - `Returns:`
  - `Raises:`
  - `Side Effects:`
- 如果函数包含降级、缓存、重试、超时、幂等、副作用或状态写回，docstring 必须明确说明，而不是让调用方通过读实现猜测。
- 非公开函数不强制要求 docstring，但当逻辑、约束或副作用不直观时，应在 `def` 下方立即补一条简短注释说明原因或边界。
- 公开函数在以下情况需要 docstring：
  - 参数含义不直观。
  - 返回值包含业务语义。
  - 存在副作用。
  - 存在降级、重试、缓存、超时、并发控制。
  - 属于 Agent / RAG / Tool 核心链路。
- 临时兼容逻辑需标明迁移方向，不要只写 `TODO`。
- 禁止留下无责任人的模糊注释，例如“以后优化”“暂时这样”。

### 命名规范

- 变量、函数、模块使用 `snake_case`。
- 类名使用 `PascalCase`。
- 常量使用 `UPPER_SNAKE_CASE`。
- 私有方法和私有变量使用 `_leading_underscore`。
- 模块文件名优先体现角色或领域，例如 `route_policy.py`、`chat_service.py`、`traffic_result_builder.py`，避免抽象但无信息量的命名。
- 布尔变量使用明确语义：
  - `is_enabled`
  - `has_context`
  - `should_retry`
  - `can_fallback`
- 集合变量命名要体现容器语义：
  - 列表优先使用 `*_list` 或复数名词。
  - 集合优先使用 `*_set`。
  - 映射优先使用 `*_map`、`*_by_id`、`*_by_key`。
  - ID 列表优先使用 `*_ids`。
- 避免无意义命名：
  - 禁止 `data`、`info`、`obj`、`tmp` 承载核心业务含义。
  - 禁止 `process`、`handle`、`do_xxx` 表达复杂业务流程。
- 缩写只允许使用团队内稳定且无歧义的领域缩写；新增缩写前应先确认仓库内已有用法是否统一。
- Agent 状态字段命名必须稳定、明确，不允许临时塞入含义模糊的 key。
- 领域概念命名应统一，例如 session、turn、message、plan、step、route、tool_call 不要混用同义词。
- 集合变量优先表达集合语义，列表用复数名词或 `*_list`，集合用 `*_set`，映射用 `*_map`、`*_by_id`、`*_by_key`，ID 列表用 `*_ids`。
- 布尔变量必须带判断语义，例如 `is_`、`has_`、`should_`、`can_`、`needs_`、`allow_`，禁止用 `flag`、`status`、`state` 这类空泛名字。
- 路由、策略、规则、上下文、记忆、检索、工具调用这类核心概念必须全仓库命名一致，不能在不同模块里用同义词混写。

### 类和服务规范

- 一个类只承担一个主要职责。
- Service 类负责业务编排，不直接承担底层 HTTP、数据库 SQL、Prompt 模板拼接等细节。
- Client / Adapter 类负责外部系统适配，不承载业务决策。
- Repository 类只负责持久化读写，不承载业务规则。
- Node 类只负责 Agent 图中的节点编排，不承载大量领域规则。
- Policy / Strategy 类负责可替换的业务判断规则。
- Builder / Assembler 类负责组装复杂对象或上下文。
- 如果一个类同时承担“编排、计算、转换、持久化、外部调用”中的三类及以上职责，必须优先拆成协作对象。
- 任何被多个测试直接依赖的大类，都应优先保持接口稳定，再做内部拆分。

### 结构治理红线

- 新功能默认先找归属模块，再找实现入口；找不到归属时，先补设计，再补代码。
- 不能因为“本次改动小”就继续往大文件里直接塞代码；小改动也必须遵守职责边界。
- 如果某个文件已经承担主要业务链路，新增功能优先通过提取 helper、service、policy、builder 或 adapter 实现，而不是继续扩展原文件。
- 任何为了绕过拆分而新建的“临时函数”如果后续被复用，必须尽快提升为清晰命名的协作模块。
- 发现模块边界不清时，优先通过重命名、提取函数、提取类、提取子模块来澄清边界，而不是继续增加条件分支。
- Renderer / Formatter 类负责把结构化结果转换为文本。
- Validator / Resolver 类负责校验或补齐参数。

### 模块划分规范

- 模块命名应直接表达职责；看到文件名应能判断它更像 `policy`、`service`、`adapter`、`repository`、`builder` 还是 `node`。
- API 层只处理 HTTP 请求、响应、依赖注入和状态码。
- Application 层负责任务编排，例如一次 chat turn 的生命周期。
- Agent 层负责图编排、计划、路由、调度、节点协议。
- Domain 层负责交通、路线、服务区、报表等业务规则。
- Infrastructure 层负责 LLM、RAGFlow、MCP、工具、HTTP 客户端等外部系统适配。
- Persistence 层负责数据库模型和 repository。
- Schemas 层负责 API DTO，不应直接作为领域模型在内部到处传递。
- Core 层只放配置、日志、异常、通用基础设施。
- 包级 `__init__.py` 只暴露稳定接口或轻量 re-export，不承担业务编排职责。
- 禁止 Domain 层依赖 FastAPI、LangGraph、API schemas。
- 禁止 Infrastructure 层反向依赖 Application 层。
- 禁止 API 层直接调用底层 Client 绕过 Service。
- 禁止新增承载业务逻辑的万能模块，例如：
  - `utils.py`
  - `common.py`
  - `helpers.py`
  - `misc.py`
- 只有在逻辑同时满足“跨领域复用、纯函数、无副作用、无业务语义”时，才允许放入通用工具模块。
- 新增功能落地前，必须先回答以下问题：
  - 这段代码属于哪一层。
  - 它的上游调用方是谁。
  - 它的下游依赖是谁。
  - 它是否会把业务规则带进不该承载规则的层。
  - 它是否会导致新的反向依赖或循环依赖。

### Agent / RAG / Tool 代码规范

- Planner 只负责识别意图和生成执行计划，不直接执行工具、检索或回答。
- ArgumentResolver 只负责参数解析、补齐和规范化。
- Scheduler 只负责选择下一步执行的 step。
- Router 只负责把计划或 step 映射到节点。
- Node 只负责读取状态、调用服务、写回结果。
- Answer 相关逻辑必须拆分为：
  - context assembly
  - prompt selection
  - LLM invocation
  - postprocess
  - fallback
- RAG 相关逻辑必须拆分为：
  - query rewrite
  - retriever
  - rerank / filter
  - citation / source formatting
  - no-answer fallback
- Tool / MCP 相关逻辑必须拆分为：
  - tool discovery
  - schema validation
  - execution
  - result normalization
  - audit logging
- 不允许在 Prompt 模板中隐藏复杂业务分支；业务分支应在代码中显式表达。
- Prompt 模板应集中管理，避免散落在节点、服务和 client 中。

### 大文件治理规则

- 修改大文件前，先判断本次改动是“追加功能”还是“提取结构”。
- 对超过 800 行的文件，默认策略是只减不增。
- 如确实需要在大文件中修 bug，应保持改动最小，并记录后续拆分方向。
- 新功能不得直接塞进以下结构热点文件，除非用户明确要求：
  - `app/agent/planner.py`
  - `app/agent/argument_resolver.py`
  - `app/agent/nodes/answer_node.py`
  - `app/agent/nodes/traffic_node.py`
  - `app/clients/llm_client.py`
  - `app/services/chat_service.py`
  - `app/mcp/manager.py`
- 对这些文件的优先动作是：
  - 提取 policy。
  - 提取 domain service。
  - 提取 adapter。
  - 提取 builder / renderer。
  - 补充 characterization tests。

### 数据结构和返回值规范

- 跨模块传递的数据优先使用明确类型：
  - dataclass
  - Pydantic model
  - TypedDict
  - Enum
- 不要在多个模块之间传递含义不明的裸 dict。
- 对 Agent 状态这类共享结构，新增字段必须说明：
  - 写入方。
  - 读取方。
  - 生命周期。
  - 是否持久化。
  - 是否可暴露给日志或客户端。
- 状态字段不允许一字段多义。
- 返回值不应同时承担“结果”和“控制流”两种含义；必要时拆成 result 与 status。
- 共享状态结构调整时，优先通过集中定义的类型、schema 或 TypedDict 变更，不要在多个文件里零散约定隐式字段。

### 错误处理和日志规范

- 外部系统错误必须在 adapter/client 层转换为统一异常。
- 业务层不直接暴露 provider 原始异常给客户端。
- 日志必须有可排查字段，例如 request_id、session_id、turn_id、node、duration_ms。
- 禁止在日志中打印完整 prompt、messages、用户隐私、密钥、token、完整工具返回。
- 可预期失败应返回稳定错误码或 fallback，不应抛出不明异常。
- 重试必须有次数、间隔、超时和日志，不允许无限重试。

### 测试规范

- 重构前必须先补行为保护测试。
- 修复 bug 时应补回归测试，除非用户明确要求只做临时修复。
- 复杂业务规则应优先写表驱动测试。
- Agent 链路应保留 golden cases。
- 新增模块应尽量能脱离 FastAPI、LangGraph、真实 LLM、真实 RAGFlow 独立测试。
- 涉及外部系统调用时，应使用 fake、mock 或 adapter contract test。

### Codex 执行约束

- Codex 不得把多个职责的新功能一次性塞入单个文件。
- Codex 修改前应先判断目标文件是否超过 500 行；超过时优先提出拆分方案。
- Codex 对超过 800 行的热点文件进行改动时，应优先提取而不是追加。
- Codex 不得为了快速完成任务绕过现有分层。
- Codex 不得擅自创建与任务无关的工具文件、脚本文件或临时文件。
- Codex 完成结构性改动后，应说明：
  - 新增或调整了哪些边界。
  - 哪些旧入口保持兼容。
  - 哪些模块后续仍需拆分。
  - 运行了哪些验证。

## Git commit 提交规范

- commit 信息使用中文。
- commit 类型：
  - `feat`：添加新特性。
  - `fix`：修复 bug。
  - `docs`：仅仅修改了文档。
  - `style`：仅仅修改了空格、格式缩进、标点等，不改变代码逻辑。
  - `refactor`：代码重构，没有加新功能或者修复 bug。
  - `perf`：增加代码进行性能测试。
  - `test`：增加测试用例。
  - `chore`：改变构建流程，或者增加依赖库、工具等。

## Commit 信息格式

```text
feat: 添加了xx功能，实现了xxxx
- xxxx
- xxxx
```

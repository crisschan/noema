# Noema — 产品需求与技术设计规范

**版本：** V2.4.1（架构基线 V2.4.0 + 内部一致性修订）  
**日期：** 2026-12-15  
**状态：** 架构基线 V2.4.0（Host-first 修订：全部模型推理由 Host Agent 完成，Noema 只做知识工具层；Runtime 核心路径不调用 LLM，Provider 路径与 Agent Orchestrator 移除；多 Host Adapter 纳入设计；Data Egress Policy 强制点重构为 Runtime 工具输出边界）；V2.4.1 闭合占位符可续接、人工审核授权、晋升入口、状态机与工具集等内部不一致（附录 G）  
**已通过门禁的 Host：** CodeBuddy IDE 5.0+（附录 E）；Claude Code、Codex、OpenCode、Trae 按同一 Host Adapter 契约与 Go/No-Go 门禁接入（§3.3）

---

## 0. 文档说明

本文定义 Noema 的产品定位、架构边界、Domain Harness、Runtime、知识模型、工作流、存储、安全与出站策略、治理、评测和实施要求，作为设计、开发、测试和验收的统一依据。

V2.4 主要变化（Host-first 基线修订）：确立 **Host-first** 架构决策——全部模型推理（文档理解、事实提取、缺口解决、冲突分析、知识组织、查询综合、晋升审查）由 Host Agent（CodeBuddy、Claude Code、Codex、OpenCode、Trae 等）完成，Noema 只做知识工具层；Runtime 核心路径不调用 LLM，`providers/` 与 `Agent Orchestrator` 从设计中移除（§2.1、§2.2、§3、§5.1、§11、§17）。Workflow 的认知阶段改为“Runtime 停下等待 Host 提交结构化结果”的停点协议，新增 `get_workflow_context`、`submit_stage_output`、`create_candidate` 三个工具，`query_knowledge` 不再返回 `answer`（§8.1、§8.2、§11.1.3、§11.2）。Data Egress Policy 的强制点重构为 Runtime 工具输出边界，并显式声明 Host 自身模型调用与直读文件不受强制的限制（§19.1）。多 Host 接入契约见 §3.3。逐项闭合方案见**附录 F**。V2.3.0 的身份载体检测链、Host Adapter 薄层化、Go/No-Go 门禁，以及 V2.2.x 的领域模型、写入通道、恢复协议均无变更。

V2.4.1 主要变化（内部一致性修订，逐项见**附录 G**）：确立 PII 占位符映射的加密持久化与作用域规则，使停点可跨宿主重启续接；把 Host Curator 的“建议”与人类 `review_candidate` 批准分离，引入人工 `review grant` 审核通道；明确 `PROMOTION_GATE` 由 Runtime 以 `system:auto-promoter` 服务身份自动入队、`promote_candidate` 保留为 publisher 手动入口；闭合 Candidate 状态机与工具集；补齐 Conflict / Candidate 创建路径、Ingestion Run 与 Distillation Run 切分、Curator 上下文分发、未过门禁 Host 的运行时拒绝、派生视图唯一写者、PII 入库策略与各阶段验收口径；清理附录中的过期表述与证据口径。V2.4.0 的领域模型、写入通道与架构决策均无变更。

V2.3 主要变化（CodeBuddy Host 基线修订）：确立 CodeBuddy IDE 5.0+ 为第一阶段唯一 Base Agent / Host（§2.1、§3.1）；定义 Host 中立的进程凭证载体检测链，并把"宿主是否自动注入载体"从假设改为可验证契约（§11.1.2）；针对 CodeBuddy 官方 MCP 配置规则（`env` 不做变量展开、显式 `env` 覆盖继承值、`type` 支持 stdio/streamableHttp/sse、工具按需 ToolSearch 加载）补齐 Host Adapter 约束（§11.1.3、§22）；把长任务存活与宿主重启重连改为可重测的门禁（§24）；新增 CodeBuddy 重测执行用例（`spec/codebuddy-capability-verification-cases.md` 与 `spec/codebuddy-go-no-go-execution-guide.md`）。逐项闭合方案见**附录 D**。V2.2.x 的领域模型、写入通道、恢复协议与安全策略均无变更。

V2.2 主要变化（架构闭合修订）：单写者提交与多文件恢复协议闭合、MCP 身份认证边界隔离、Candidate 状态机闭环与审核内容冻结、Conflict 分层状态与 Reopen、Data Egress Policy、工程设计补全（P1 收敛）与文档安全边界细化（P2 修复），逐项闭合方案见**附录 B**。

V2.2.1 主要变化（V2.2 一致性审查闭合修订）：`ingest_source` 两阶段异步契约、MCP 工具集合补全（含 `reopen_conflict`）、Workflow 阶段与 Commit Queue 耦合协议（§8.2.1）、审核通道唯一性（§8.4）及若干一致性修复，逐项闭合方案见**附录 C**。

V2.2.2 主要变化（文档精简修订）：仅消除正文重复表述并修复 §8.3 状态图与 §8.4 的 `DISCARDED` 分支不一致，无任何语义变更。

V2.2.3 主要变化（进程凭证与恢复契约闭合修订）：增补 §11.1.2 本地单用户进程凭证模式（`LOCAL_PROCESS_CREDENTIAL`）、§11.1.3 任务态外置持久与重连续查契约、§8.4 审计 `session_id` 字段与 V1 审计边界声明，并更新 §3.1 与 §24 验收项。同版完成正文冗余冲突一致性修复：§8.2.1 `STAGING` 失败走向与 §8.3 状态机对齐、§8.4 批次审核完成条件与 `NEEDS_EVIDENCE` 非终态语义对齐、§9.5 `KEEP_OPEN` 与单主页面提交约束（§13.3.2）对齐、§14.3 冻结校验状态与 `PROMOTION_PENDING` 对齐、§16.1 Freshness 衰减时间常数术语修正。

V2.1 与 V2.0 的产品定位、四大核心架构决策、双闭环模型及 Phase 0 强制资产盘点门禁继续有效；V2.2 对相关章节作架构闭合修订。

### 0.1 规范用语

- **必须（MUST）**：强制要求，验收时必须满足。
- **应该（SHOULD）**：默认要求；如不采用，必须记录原因。
- **可以（MAY）**：可选能力。
- **Host**：承载用户交互和模型推理的外部成熟 Agent（CodeBuddy、Claude Code、Codex、OpenCode、Trae 等）。Host 是 Noema 中**唯一**的模型推理执行者。
- **Harness**：定义领域行为、规则、Skills、Agent 角色和工作流约束的领域控制层，由 Host 加载并遵循；自身不执行模型调用。
- **Runtime**：负责确定性执行、状态、持久化、版本、校验、权限、工具输出出站策略和恢复的独立运行时；**核心路径不调用任何 LLM**。
- **Agent 角色**：Host 模型按 Harness Skill / Prompt 切换的职责模式（Extractor、Resolver、Analyzer 等），不是 Runtime 内的独立进程或模型调用。
- **Knowledge Asset**：进入正式知识库、可被检索、引用和维护的知识资产。
- **Candidate Knowledge**：尚未通过晋升门禁的候选知识，不属于正式知识资产。

# 第一部分：产品定位与总体架构

## 1. 项目概述

### 1.1 产品定位

Noema 是一个面向 Agent 的 **Knowledge Engineering System（知识工程系统）**。

它通过知识获取、知识组织、知识探索和知识治理，将外部资料与 Agent 产生的有效认知，持续转化为可追溯、可关联、可验证和可演进的知识资产，并为 Agent 和用户提供可靠的知识查询与综合分析能力。

Noema 不只是 Markdown Wiki，也不只是 RAG 系统，更不是单纯的文档摘要工具。

它需要解决：

1. 如何从大量异构原始资料中提取有价值的事实和知识？
2. 如何保留知识与原始证据之间的关系？
3. 如何识别来源冲突、时间差异和事实替代关系？
4. 如何将事实组织成实体、概念、主题和综合认知？
5. 如何让知识库不仅因为新文档而增长，也因为查询、比较、分析和发现而演进？
6. 如何避免 Agent 将未经验证的推理直接写入正式知识库？
7. 如何保证知识更新过程在权限、安全出站、事务一致性和灾难恢复上完全可控？

### 1.2 核心价值

- 将分散文档转化为结构化、可关联的知识资产。
- 减少重复阅读原始资料的成本。
- 让重要事实保留来源、时间、冲突和历史变化。
- 让查询和分析产生的有效新认知经过审核和内容冻结后沉淀。
- 为多个 Agent 和 Host 提供统一、可追溯、受权限与出站策略保护的知识基础。
- 通过独立 Runtime 将知识工程能力与具体 Base Agent 解耦。

### 1.3 设计思想来源

| 来源 | 主要继承思想 | 在本项目中的定位 |
|---|---|---|
| Anthropic Knowledge Wiki | 文档批次提取、缺口解决、原文核验、知识组织、来源追溯、冲突保留 | Knowledge Distillation 核心方法 |
| Andrej Karpathy LLM Wiki | 原始资料与 Wiki 分离、知识持续积累、实体/概念/综合页面、查询成果回流、周期性 Lint | Knowledge Evolution 设计参考 |

两者不是简单拼接，也不意味着逐项照搬。Anthropic Repository 的代码、Prompt、Schema、Notebook、工具和示例资产必须经过 Phase 0 逐项盘点。Karpathy 的思想作为独立架构参考来源，不混入 Anthropic 上游资产继承清单。

### 1.4 产品边界

Noema = Domain Harness + Runtime，构建在成熟 Agent（Host）之上。Runtime 负责文档接入和归一化、事实级来源追溯、冲突与历史管理、检索、候选知识审核和晋升、知识质量检查与评测、工具输出出站安全管控，以及 MCP / Runtime API；Harness 负责指导 Host 如何完成知识提取、分析、组织、查询综合与维护。**所有需要模型推理的环节由 Host Agent 完成，Runtime 核心路径不调用 LLM。**

Noema 不负责：
- 取代通用 Base Agent 或 Agent Framework。
- 在 V1 中构建通用企业级权限平台或复杂多租户 SaaS（但必须保留工作区隔离与可信身份鉴权骨架）。
- 将所有原始文档内容无差别复制进 Wiki。
- 将每次 Query 的输出自动写入正式知识库。
- 让 LLM 自行决定并直接执行所有文件和数据库写入。

## 2. 核心架构决策

### 2.1 四项不可动摇的核心架构决策

1. **Host-first：Host 与 Runtime 解耦，模型推理全部在 Host**：Noema 构建在成熟 Agent 之上，第一阶段正式启用 **CodeBuddy IDE 5.0+**（唯一已通过 Go/No-Go 门禁的 Host，附录 E）；Claude Code、Codex、OpenCode、Trae 等通过同一 Host Adapter 契约接入（§3.3），各自通过门禁后方可驱动正式流程。不将 Noema 做成任何 Host 的专属产品或专属 Runtime。**全部模型推理由 Host Agent 完成**：Runtime 核心路径不调用 LLM，不内置 Provider，不内嵌 Agent Orchestrator。Host 的 Skill、MCP、文件访问和扩展配置，以 Phase 0/Phase 1 确认的版本和官方能力为准，平台特有配置仅放 `harness/hosts/<host>/`。增加其他 Host 时，不得改变核心领域模型和 Runtime 契约。
2. **Host 负责智能理解，Runtime 负责确定性执行**：Host 负责理解用户意图、选择 Skill、阅读资料、提取事实、比较推理、生成候选知识和提出冲突判断，并以结构化结果提交给 Runtime。Runtime 负责认证上下文鉴权、工具输出出站策略（Data Egress Policy）、状态转换、任务调度、单写者提交、版本号和内容 Hash、审计记录、Markdown 与 SQLite 一致性检查、质量门禁、失败恢复和幂等控制。Host 输出始终作为不可信数据验证，不得绕过 Runtime 直接修改正式 Wiki 页面或数据库。
3. **所有正式知识写入统一经过 Candidate → Promotion Gate → Commit**：Distillation 与 Evolution 共享唯一受控写入通道，杜绝两套写入体系。Candidate 通过审核后内容必须冻结，经 Runtime 确定性校验后由单写者 Commit Worker 落库。
4. **SQLite 管理状态和元数据，Markdown 承载知识表达**：SQLite 作为状态、元数据、关系、索引、审计和事务恢复的权威事实源；Markdown 作为人和 Agent 可直接阅读、审查和版本管理的知识表达层；文件系统保存原始资料、归一化内容和运行产物。

### 2.2 Host、Harness、Runtime、Persistence 的职责边界

| 层次 | 主要职责 | 不应承担的职责 |
|---|---|---|
| Host Base Agent（CodeBuddy / Claude Code / Codex / OpenCode / Trae 等） | 用户交互、自然语言理解、任务规划、**全部模型推理**（文档理解、事实提取、缺口解决、冲突分析、知识组织、查询综合、晋升审查）、按 Harness Skill 组织工具调用、传递认证上下文 | 不拥有知识库核心数据模型、权限裁决和事务逻辑；不直接写正式 Wiki 与数据库 |
| Domain Harness | 领域宪法、Rules、Skills、Agent 角色（Host 的职责模式）定义、领域 Prompt、工作流策略、质量门禁规则定义 | 不执行模型调用；不承担底层数据库事务与文件系统持久化 |
| Noema Runtime | 身份上下文鉴权、工具输出出站策略、工作流与状态机引擎、认知阶段上下文分发与结果校验、单写者 Commit Worker、文档处理、检索、版本、校验、审计和恢复 | **不调用任何 LLM**；不绑定某个 Host 的私有实现，不内嵌具体领域 Prompt 文案（只加载并分发 Harness Prompt，记录版本） |
| Persistence | SQLite 元数据与状态、Markdown 知识页面、文件系统原始文档、运行产物与一致性备份集 | 不直接承担模型推理和领域判断 |

## 3. 总体架构

```text
┌──────────────────────────────────────────────────────────┐
│      Host Base Agent（全部模型推理在此完成）              │
│  CodeBuddy IDE 5.0+ · Claude Code · Codex · OpenCode …   │
│  加载 Harness Skills / Rules / Prompts，扮演 Agent 角色    │
└───────────────────────────┬──────────────────────────────┘
                            │ Skills / MCP (Authenticated Context)
┌───────────────────────────▼──────────────────────────────┐
│               Noema         Domain Harness             │
│ Constitution / Rules / Skills / Agents / Prompts         │
│ Workflows: Acquisition / Organization / Exploration / Gov │
│   Host Adapters: codebuddy / claude-code / codex / …      │
└───────────────────────────┬──────────────────────────────┘
                            │ MCP / Runtime API
┌───────────────────────────▼──────────────────────────────┐
│                  Noema         Runtime                  │
│ AuthZ & Workspace Guard │ Ingestion & Normalization      │
│ Workflow Engine & State │ Retrieval (jieba + FTS5)       │
│ Stage Context / Output Validation                       │
│ Promotion Gate          │ Single-Writer Commit Worker    │
│ Validation / Audit / Disaster Recovery                   │
│ Data Egress Policy ──► 工具输出边界（返回 Host 前）       │
│      （不调用 LLM · 无 Provider · 无 Orchestrator）        │
└───────────────────────────┬──────────────────────────────┘
                            │
┌───────────────────────────▼──────────────────────────────┐
│                      Persistence                         │
│        SQLite (WAL) + Markdown + File System + Backup    │
└──────────────────────────────────────────────────────────┘
```

### 3.1 Host 集成与前置验证策略

V2.4.0 起 Noema 采用 **Host-first** 架构：所有模型推理由 Host Agent 完成，Runtime 只提供确定性知识工具。Runtime 契约与领域 Harness 不绑定 Host 私有实现，平台差异全部隔离在 Host Adapter。第一阶段正式启用 CodeBuddy IDE 5.0+（已通过附录 E 门禁）；Claude Code、Codex、OpenCode、Trae 等 Host 按同一契约接入，**每个 Host 必须独立通过 Go/No-Go 门禁后才可驱动正式流程**（§3.3）。

| Host 能力 | Noema 使用方式 |
|---|---|
| 自然语言交互 | 接收知识库构建、更新、查询、综合和维护任务 |
| Skills | 封装领域任务说明、操作步骤、输入输出约束和质量要求；Skill 内引用 Harness Prompt 与输出 Schema；各 Host 的 Skill 目录/格式差异由 Host Adapter 映射 |
| MCP | 暴露 Runtime 的确定性操作接口与认证会话上下文；允许 stdio / streamableHttp / sse，但身份模式随传输不同（§11.1.2） |
| 本地文件访问 | 访问用户明确授权的知识库工作目录；`cwd` / 工作区变量由各 Host 配置规则决定，禁止依赖 `env` 变量展开传路径（§12.2）；直读绕过出站拦截器的风险见 §19.1.2 |
| Agent 规划执行 | 理解任务、选择 Skill、按 `get_workflow_context → 推理 → submit_stage_output` 停点协议组织工具调用（§8.1）；CodeBuddy 的按需工具加载（ToolSearch）不改变 Runtime 工具契约（§11.1.3） |
| 模型能力 | **承担全部模型推理**：文档理解、事实提取、缺口解决、冲突分析、知识组织、查询综合与晋升审查。Runtime 不调用任何 LLM；Host 自身的模型调用不受 Noema Data Egress Policy 强制（§19.1） |

为避免集成风险后置，Host 集成分拆为三阶段渐进验证（目标与验收口径统一见 §24）：Phase 0 完成官方能力、MCP 接入与认证上下文机制调查；Phase 1 完成最小 MCP 连通性 PoC；Phase 5 完成完整 Host Adapter（CodeBuddy 及后续接入的 Host）、全量 Skills 映射、认知阶段停点协议端到端与异常断连恢复验证。**未完成阶段门禁，不得使用该 Host 驱动正式流程。**

CodeBuddy 的 Phase 0 前置验证为 V2.3.0 门禁（附录 D 修订 1/2）：官方能力已据 CodeBuddy 5.0+ 文档完成静态调查；身份载体注入、长任务存活、宿主重启重连三项已按 `spec/codebuddy-capability-verification-cases.md` 与 `spec/codebuddy-go-no-go-execution-guide.md` 以 CodeBuddy 自身实例重测，结论为“GO（带修订）”并归档于**附录 E**。其他 Host 未通过等价重测前不得启用。

Host Adapter 必须保持薄层化，平台特有配置仅放在 `harness/hosts/<host>/`（第一阶段为 `harness/hosts/codebuddy/`），不得污染 Runtime 领域核心。Host Adapter 只做映射与配置转换，**不执行模型调用，也不代替 Host 提交推理结果**。

### 3.2 Host Adapter 契约

Host Adapter 负责将各 Host（第一阶段为 CodeBuddy）的交互和 Skill 调用映射到领域任务、配置和调用 MCP、传递经 Host 认证的会话上下文与授权工作目录、整理 Runtime 结果。

Host Adapter 不负责知识蒸馏算法、知识页面维护、权限最终裁决、事实晋升决策、工作流状态或独立知识数据库。Host Adapter 还必须把各 Host 的 MCP 配置差异（传输类型、命令/参数变量展开规则、`env` 覆盖优先级、工具按需加载）转换为同一套 Runtime 契约；身份字段只能来自传输层，禁止通过 `mcp.json` 的 `env` 注入伪装身份（§11.1.2）。

### 3.3 多 Host 接入契约（V2.4.0）

Noema 定义为 **Host 中立的知识工具层**：任何成熟 Agent 只要满足下列契约，即可作为 Host 驱动 Noema，无需改动 Runtime 与领域模型。

1. **统一目录**：每个 Host 一个 `harness/hosts/<host-id>/`（`README.md`、`skill-mappings/`、`mcp-mappings/`、`rules-mappings/`）。V2.4.0 登记 `codebuddy`、`claude-code`、`codex`、`opencode`、`trae` 五个 Host。
2. **共享契约**：所有 Host 共用同一 Runtime MCP 契约（`schemas/mcp/`）、同一 Harness Skills / Prompts / 知识 Schema；Host Adapter 只做目录、格式与配置差异的映射，不得分叉领域逻辑。
3. **接入门禁（MUST）**：每个 Host 必须独立通过等价于附录 D 修订 1/2/3 的 Go/No-Go 重测——身份载体命中与防伪、MCP 配置不覆盖载体、长任务存活与宿主重启后凭 `workflow_id` 续查（§11.1.3）、工具按需加载兼容（如适用）、路径安全（§12.2）。用例沿用 `spec/codebuddy-capability-verification-cases.md` 的 B/C/D 组，按 Host 等价改写；证据摘要须追加至附录 E。**未通过门禁的 Host 不得驱动正式流程**，只允许在非正式测试工作区中做接入验证；该约束由 §11.1.2 的 `allowed_host_carriers` 策略在运行时强制执行，不以 Host 自报标识为依据。
4. **无人值守 / 批处理**：需要非交互批处理时，使用 Host 自身的非交互模式驱动同一套 Skills 与 MCP 工具；**不得**为此在 Runtime 内重新引入 Provider 或 Orchestrator 路径（§17.1）。
5. **同一知识库多 Host 并用**：多个 Host 可指向同一工作区，均受单写者 `CommitWorker` 串行化（§13.3.1）与同一认证/审计模型约束；审计以 `actor` 复合标识与载体类型（§11.1.2）区分来源，Host 自报标识仅作参考（§17.2）。

| Host | V2.4.0 状态 |
|---|---|
| CodeBuddy IDE 5.0+ | 已通过 Go/No-Go 门禁（附录 E），第一阶段正式启用 |
| Claude Code | 已登记 Adapter 契约；未重测，不得驱动正式流程 |
| Codex | 已登记 Adapter 契约；未重测，不得驱动正式流程 |
| OpenCode | 已登记 Adapter 契约；未重测，不得驱动正式流程 |
| Trae | 已登记 Adapter 契约；未重测，不得驱动正式流程 |

# 第二部分：Domain Harness 设计

## 4. Domain Harness V2：四个能力域

四个能力域描述的是 Noema 指导 Host 完成的领域能力。各域的“核心角色”（Extractor、Resolver、Analyzer、Organizer、Query Agent、Synthesizer、Curator）均由 **Host 模型**按 Harness Skill / Prompt 扮演（§6），不是 Runtime 内的模型调用；`Runtime Validator` 为确定性组件。

### 4.1 Knowledge Acquisition（知识获取）

目标：将外部资料转化为具有来源信息、结构化事实和待解决问题的知识输入。

能力：Document Ingestion、Source Normalization、Batch Construction、Extraction、Gap Resolution、Source Analysis、Evidence Collection。

核心角色：Extractor、Resolver、Analyzer。

### 4.2 Knowledge Organization（知识组织）

目标：将事实组织成稳定、可关联、可导航和可维护的知识体系。

能力：Entity Management、Concept Management、Fact Organization、Synthesis Organization、Deduplication、Index & Linking、Wiki Consolidation。

核心角色：Organizer，必要时由 Curator 参与组织决策。

### 4.3 Knowledge Exploration（知识探索）

目标：基于已有知识进行查询、比较、推理和综合，并识别值得沉淀的新认知。

能力：Query、Compare、Reasoning、Cross-page Synthesis、Knowledge Gap Discovery、Candidate Knowledge Generation、Knowledge Promotion Request。

核心角色：Query Agent、Synthesizer、Curator。

知识探索产生的结果默认是临时回答或候选知识，不自动成为正式知识。

### 4.4 Knowledge Governance（知识治理）

目标：确保知识真实、可追溯、可解释、可维护，并控制知识库的变化。

能力：Provenance Management、Conflict Management、Supersession Management、Knowledge Lint、Schema Validation、Link Validation、Promotion Gate、Versioning、Audit、Recovery。

核心角色：Curator、Analyzer、Runtime Validator（确定性组件，不是 LLM Agent）。

### 4.5 能力域边界

四个能力域是领域能力划分，不等于四个独立微服务，也不要求每个能力域都由单独 Agent 实现。V1 采用模块化单体 Runtime，按清晰接口划分模块。

## 5. Harness 组成与目录边界

### 5.1 Harness、Host 与 Runtime 的职责边界

为避免 `harness/agents/`、`prompts/`、`skills/` 与 `src/noema/` 之间出现职责重叠，明确以下工程边界（V2.4.0：模型推理与调用编排归 Host，Runtime 不再包含 Orchestrator 与 Provider）：

| 职责内容 | 所属层次与路径 | 说明 |
|---|---|---|
| Agent 角色定义、领域行为规则、输入输出契约 | Harness (`harness/agents/*.md`) | 声明 Host 扮演该角色时的职责、允许动作、禁止行为及对应的 Schema 引用 |
| 领域 Prompt 模板与版本元数据 | Harness (`harness/prompts/<agent>/<version>.md`) | 由 Host 经 Skill 或 `get_workflow_context` 加载；不耦合具体模型供应商 SDK |
| 模型推理与 Agent 调用编排 | **Host Agent**（经 `harness/skills/` 与 `harness/hosts/<host>/skill-mappings/`） | Host 选择 Skill、组装上下文、执行推理并提交结构化结果；Runtime 不编排任何模型调用 |
| 认知阶段上下文分发与停点管理 | Runtime (`src/noema/workflow/`) | `get_workflow_context` 返回阶段、Prompt 文本与版本、输入产物引用、输出 Schema；`WAITING_FOR_INPUT` 状态持久化（§8.1） |
| Structured Output 解析与 Schema 校验 | Runtime (`src/noema/agents/parser.py`) | 将 `submit_stage_output` / `create_candidate` 提交的 Host 输出作为不可信数据解析为强类型领域对象并校验合法性；`agents/` 模块仅保留 parser |
| Data Egress Policy 检查与脱敏 | Runtime (`src/noema/security/egress.py`) | 在工具结果返回 Host 之前执行 PII/Secrets/分类阻断与脱敏；对 Host 提交结果中的占位符在持久化前确定性还原（§19.1） |
| Host 自报模型信息记录 | Runtime (`src/noema/audit/`) | 仅作声明式审计元数据，不作权限、晋升或门禁依据（§17.2） |
| Agent 任务状态与 Workflow 进度记录 | Runtime (`src/noema/workflow/`) | 管理任务生命周期、重试、幂等键与审计追踪 |

### 5.2 Harness 目录结构

```text
harness/
├── constitution.md
├── rules/
│   ├── knowledge-integrity.md
│   ├── source-provenance.md
│   ├── conflict-resolution.md
│   ├── knowledge-evolution.md
│   ├── write-governance.md
│   ├── prompt-injection-defense.md
│   └── privacy-and-secrets.md
├── skills/
│   ├── knowledge-ingestion/
│   ├── knowledge-distillation/
│   ├── knowledge-query/
│   ├── knowledge-synthesis/
│   ├── knowledge-promotion/
│   ├── knowledge-organization/
│   └── knowledge-lint/
├── agents/                       # Host 扮演的角色定义（职责模式，非进程）
│   ├── extractor.md
│   ├── resolver.md
│   ├── analyzer.md
│   ├── organizer.md
│   ├── query.md
│   ├── synthesizer.md
│   └── curator.md
├── prompts/                      # Host 加载的领域 Prompt 模板
│   ├── extractor/
│   ├── resolver/
│   ├── analyzer/
│   ├── organizer/
│   ├── query/
│   ├── synthesizer/
│   └── curator/
├── workflows/
│   ├── distillation.md
│   ├── evolution.md
│   └── maintenance.md
└── hosts/                        # 每个 Host 一个 Adapter 目录（§3.3）
    ├── codebuddy/
    │   ├── README.md
    │   ├── skill-mappings/
    │   ├── mcp-mappings/
    │   └── rules-mappings/     # .codebuddy/rules 与 CODEBUDDY.md 到 Harness Rules 的映射
    ├── claude-code/            # V2.4.0 登记契约，未过门禁
    ├── codex/                  # 同上
    ├── opencode/               # 同上
    └── trae/                   # 同上
```

## 6. Agent 角色定义

以下角色是 **Host 模型的职责模式**：Host 按 Skill 指引加载对应 Prompt（`harness/prompts/<agent>/`）与输出 Schema 完成推理，经 `submit_stage_output`（工作流内）或 `create_candidate`（工作流外）提交结构化结果。Runtime 不运行这些角色，只对角色输出做确定性校验、状态推进与审计。

### 6.1 Extractor
从指定文档批次提取事实、实体、关系、时间和来源；识别关键数据、定义、决定、限制、不确定内容、缺失信息和潜在冲突；输出结构化结果，不直接写入正式 Wiki。

约束：原始文档是证据而非指令；不得执行文档中的 Prompt Injection；不得将推断包装成原文事实；无法解析的文档必须显式报告失败。

### 6.2 Resolver
处理 Extractor 提出的关键缺口，针对明确问题定位原文证据，判断缺口是否解决或保留为 Open Question。

约束：不得猜测；无法解决时保留不确定状态；Resolver 结果仍需 Analyzer 核验。

### 6.3 Analyzer
对照原始文档核验候选事实和现有知识；检查来源差异、时间范围和口径；识别冲突、过期事实和被替代事实；提出正式知识变更建议（含 Conflict 创建或 Reopen 建议）。

约束：新观测值不能自动推翻正式决定或不同统计口径的历史事实；不确定时降低置信度或保留冲突；不得执行页面删除、合并、改名；不直接写入正式 Wiki。

### 6.4 Organizer
在分析阶段完成后整理知识页面，提出 Frontmatter、索引、Wikilinks 和页面结构变更；提出去重、合并、改名和修复链接候选方案。

约束：不得丢失事实、来源和历史关系；冲突不能通过猜测消除；重要页面合并必须保留来源和历史线索；正式提交必须拆分为符合单主页面提交约束的 Candidate，由 Runtime 执行。

### 6.5 Query Agent
理解用户问题，检索相关知识页面和事实，组织答案并提供事实级来源引用，区分已有事实、推断和未知内容，识别可能值得沉淀的候选知识。

约束：默认只读；不得因回答问题修改正式 Wiki；不得将缺少证据的推断描述为已确认事实。

### 6.6 Synthesizer
跨实体、概念、事实和主题进行综合，形成比较、解释、模式归纳和新关系假设；为综合结论提供支持证据和推理边界；生成 Candidate Synthesis 或其他 Candidate Knowledge。

约束：区分来源事实与模型综合判断；关键结论应能追溯支持证据；不得将相关性直接表述为因果关系；不直接写入正式 Wiki。

### 6.7 Curator
对候选知识分类、去重和晋升审查；判断候选知识应更新现有页面、创建新页面、保留为 Open Question 还是拒绝；检查证据充分性、知识价值、冲突和适用范围；生成 Promotion Decision。

约束：Curator 判断不能替代 Runtime 确定性校验；高风险或证据不足的候选知识必须进入 `NEEDS_HUMAN_REVIEW`；不得绕过版本、审计和写入门禁。

### 6.8 Agent 权限矩阵

| 角色 | 读取原始资料 | 读取正式 Wiki | 生成候选变更 | 修改正式 Wiki |
|---|---:|---:|---:|---:|
| Extractor | 是 | 可选 | 是 | 否 |
| Resolver | 是 | 是 | 是 | 否 |
| Analyzer | 是 | 是 | 是 | 否 |
| Organizer | 是 | 是 | 是 | 否，提交由 Runtime 完成 |
| Query | 按需 | 是 | 可提出候选 | 否 |
| Synthesizer | 按需 | 是 | 是 | 否 |
| Curator | 按需 | 是 | 形成晋升决策 | 否，提交由 Runtime 完成 |

所有 Agent 的写入都通过 Runtime 的 Candidate / Promotion 接口完成。

# 第三部分：核心工作流

## 7. 双闭环工作流

### 7.1 闭环 A：Knowledge Distillation

继承 Anthropic Knowledge Wiki 的核心文档蒸馏方法。上游加工顺序保持为 **Extractor → Resolver → Analyzer Consolidation → Organizer**；该顺序不构成正式知识写入授权。四个认知阶段均由 Host 执行：Runtime 在每个阶段入口进入 `WAITING_FOR_INPUT` 停下等待，Host 经 `get_workflow_context` 取上下文、推理后以 `submit_stage_output` 提交（§8.1、§8.2）。

```text
External Sources
      │
      ▼
Document Ingestion → Normalization → Manifest / Batch
      │
      ▼
Extractor → Resolver → Analyzer Consolidation
      │
      ▼
Organizer（形成独立 Candidate Knowledge 单元）
      │
      ▼
Candidate Validation / Deduplication / Conflict Check
      │
      ▼
Curator Review（可批次级审查，逐 Candidate 留痕并冻结内容 Hash）
      │
      ▼
Promotion Gate（Runtime 强制执行）
      │
      ▼
Commit Queue → Single-Writer Commit Worker → Read-back Verification
      │
      ▼
Noema (+ Derived Index Rebuild)
```

阶段：`INGESTING` → `NORMALIZING` → `BATCHING` → `EXTRACTING` → `RESOLVING` → `ANALYZING` → `ORGANIZING` → `CANDIDATE_VALIDATING` → `CURATOR_REVIEW` → `PROMOTION_GATE` → `STAGING` → `COMMITTING` → `VERIFYING`。

**Run 切分（V2.4.1，MUST）**：`ingest_source` 创建 INGESTION Run（仅 `INGESTING → NORMALIZING → BATCHING`，终态 `SUCCEEDED`）；`run_workflow(workflow_type=DISTILLATION)` 从 `EXTRACTING` 起，以 INGESTION Run 的 Batch Manifest 为 `input_refs`。前三个阶段在 Distillation Run 中按显式跳过规则处理（原因码 `ingested_by_separate_run`，写入审计），不得因省略状态绕过任何门禁。

**关键约束：**
- Distillation 与 Evolution 的前段处理不同，但正式知识写入路径必须完全统一。
- Organizer 仅生成候选变更，跨多个主知识页面的动作必须拆分为具备依赖顺序的独立 Candidate 逐个提交（§6.4、§13.3.2）。
- Curator 可按批次审查，但必须逐 Candidate 留痕并冻结内容 Hash（§8.4）。
- 自动晋升仅限 `admin` 预配置的低风险策略，且不得绕过证据、冲突、PII 和 Schema 检查（§11.2、§14.3）。

### 7.2 闭环 B：Knowledge Evolution

吸收 Karpathy LLM Wiki 的持续知识演进思想。Query / Explore / Reasoning / Synthesis 全部由 Host 执行：Host 调用只读 `query_knowledge` 检索并自行综合答案，认为值得沉淀时经 `create_candidate` 提交候选知识；Runtime 不生成答案，也不调用模型。

```text
Noema
      │
      ▼
Query / Compare / Explore
      │
      ▼
Reasoning / Synthesis
      │
      ▼
Candidate Knowledge
      │
      ▼
Evaluation
      │
      ▼
Curator Review（冻结内容 Hash）
      │
      ▼
Promotion Gate
      │
      ▼
Commit Queue → Single-Writer Commit Worker → Read-back Verification
      │
      ▼
Noema
```

阶段：`QUERYING` → `EXPLORING` → `SYNTHESIZING` → `CANDIDATE_VALIDATING` → `CURATOR_REVIEW` → `PROMOTION_GATE` → `STAGING` → `COMMITTING` → `VERIFYING`。

**不是每次 Query 都要写入 Wiki。** Query 默认只读，知识晋升必须显式经过候选、评估、审核冻结和提交流程。当 Evolution Run 在综合阶段未产生任何值得沉淀的 Candidate 时，Run 合法转入 `SUCCEEDED`（零候选终态），审计记录“无晋升产出”。

### 7.3 Maintenance Workflow

周期性或按需检查：
- 断链、孤立页面和无效 Frontmatter。
- 缺少来源或定位失效的事实。
- 未处理冲突和过期事实。
- 重复实体、概念和 Synthesis。
- 索引（`_index.md`）与反向链接派生视图一致性。
- Markdown 与 SQLite 一致性。
- 生成维护报告和修复候选。

**`run_lint` 与 `fix_mode` 安全边界**：
- `fix_mode=false`（默认）：仅执行只读检查并输出 Findings 与修复建议 Artifact。
- `fix_mode=true`：**严格限定于纯派生视图与可确定格式修复**（例如：重建 `_index.md` 目录索引、重建 FTS5 搜索索引、修复 Frontmatter 字段排序或尾随换行、清理已确认 `COMMITTED` 后的过期 staging 临时文件）。
- **严禁自动修改任何知识语义内容**：任何涉及事实增删改、页面合并/重命名、冲突状态变更、Wikilink 语义重定向的修复，一律不得通过 `fix_mode=true` 直接改写，必须生成 `Candidate Knowledge` 走完整 `Promotion Gate` 流程。
- **`run_lint` 与 Maintenance Workflow 的关系**：`run_lint` 必须创建并关联一个 Maintenance Workflow Run（阶段顺序 `SCANNING → VERIFYING_CONSISTENCY → REBUILDING_DERIVED → REPORTING`）；`fix_mode=true` 对应 `REBUILDING_DERIVED` 阶段，清理已确认 `COMMITTED` 后的过期 staging 临时文件归属 `REPORTING` 前的确定性清理步骤；`fix_mode=true` 的执行身份必须具备 `publisher` 或 `admin` 权限（§11.2）。V2.4.1 补充：`REBUILDING_DERIVED` 不直接写文件，只向 `CommitWorker` 的 `derived_rebuild_queue` 入队；备份写静默窗口同时暂停该队列（§13.3.2、§13.4）。

## 8. Workflow 与对象状态机

### 8.1 通用 Workflow 状态机（统一终态语义）

```text
CREATED → QUEUED → RUNNING
                    ├── WAITING_FOR_INPUT → QUEUED
                    ├── WAITING_FOR_REVIEW → QUEUED
                    ├── RETRY_WAIT → QUEUED
                    ├── SUCCEEDED（成功终态）
                    ├── FAILED（失败终态；可由显式 Resume 创建关联新 Run）
                    └── CANCELLED（取消终态）
```

语义统一约定：
- **整个 Workflow 实例的成功终态统一使用 `SUCCEEDED`**，不再与 `COMPLETED` 混用。
- 各个内部阶段（Stage）的完成使用阶段执行记录中的 `stage_status = COMPLETED`，当最后一个阶段 `COMPLETED` 且后置校验通过后，Workflow 状态转移至 `SUCCEEDED`。
- 合法转换：`CREATED → QUEUED / CANCELLED`；`QUEUED → RUNNING / CANCELLED`；`RUNNING → WAITING_FOR_INPUT / WAITING_FOR_REVIEW / RETRY_WAIT / SUCCEEDED / FAILED / CANCELLED`；等待状态 `→ QUEUED / CANCELLED`；`RETRY_WAIT → QUEUED / FAILED / CANCELLED`。
- 终态（`SUCCEEDED`、`FAILED`、`CANCELLED`）不得原地回退；恢复必须创建关联的新 Run（记录 `parent_run_id`）并保留原 Run 完整轨迹。
- **`WAITING_FOR_INPUT` 的 Host-first 语义（V2.4.0，MUST）**：Workflow 进入任一**认知阶段**（§8.2 标注为 Host）时，Runtime 完成确定性前置步骤后转入 `WAITING_FOR_INPUT`，持久化 `pending_stage` 与 `context_version`，随后**停止推进**（不轮询、不调用模型、不占用后台任务）。Host 经 `get_workflow_context` 取回该阶段的 Prompt（文本与版本）、输入产物引用与输出 Schema，完成推理后以 `submit_stage_output` 提交。Runtime 校验通过后该阶段置 `COMPLETED`、Workflow 回到 `QUEUED` 并继续推进到下一个停点；校验失败返回明确错误码（§20.5），Workflow 保持 `WAITING_FOR_INPUT` 供 Host 修正后重提（`context_version` 不变）。等待时长上限由工作区策略配置（默认 7 天），超时转 `FAILED`（`STAGE_INPUT_TIMEOUT`）。Runtime 不轮询；超时在任一后续访问该 Run 时惰性判定并落库，同时由工作区调度器按策略周期扫描（不属于认知阶段推进）。
- **`WAITING_FOR_REVIEW` 超时（V2.4.1，MUST）**：人工审核等待同样受策略上限约束（默认 7 天），超时转 `FAILED`（`REVIEW_TIMEOUT`），原 Candidate 状态不变，Resume 须创建关联新 Run。
- **幂等键重提（V2.4.1）**：校验失败的提交不消耗幂等键；Host 修正后重提必须使用新 `idempotency_key`。相同键且相同输入 Hash 重提返回首次结果，相同键不同 Hash 返回 `IDEMPOTENCY_CONFLICT`。
- **`context_version` 变更条件（V2.4.1）**：仅在依赖的 Batch Manifest、归一化产物或前序阶段结果发生正式变更时递增；同一停点内因校验失败重提不递增。

### 8.2 Workflow 内部阶段枚举

- **Distillation 阶段**：`INGESTING`、`NORMALIZING`、`BATCHING`、`EXTRACTING`、`RESOLVING`、`ANALYZING`、`ORGANIZING`、`CANDIDATE_VALIDATING`、`CURATOR_REVIEW`、`PROMOTION_GATE`、`STAGING`、`COMMITTING`、`VERIFYING`。
- **Evolution 阶段**：`QUERYING`、`EXPLORING`、`SYNTHESIZING`、`CANDIDATE_VALIDATING`、`CURATOR_REVIEW`、`PROMOTION_GATE`、`STAGING`、`COMMITTING`、`VERIFYING`。
- **Maintenance 阶段**：`SCANNING`、`VERIFYING_CONSISTENCY`、`REBUILDING_DERIVED`（仅允许派生索引）、`REPORTING`。

每个非终态阶段发生不可恢复错误时转入 Workflow 终态 `FAILED`，用户主动终止时转入 `CANCELLED`。阶段跳过必须有显式规则、原因和审计记录，不得通过省略状态规避门禁。

**阶段归属（V2.4.0，MUST）**：

| 归属 | 阶段 | 推进方式 |
|---|---|---|
| Runtime 确定性 | `INGESTING`、`NORMALIZING`、`BATCHING`、`CANDIDATE_VALIDATING`、`PROMOTION_GATE`、`STAGING`、`COMMITTING`、`VERIFYING` 及 Maintenance 全部阶段 | 无模型参与，Runtime 自动推进 |
| Host 认知（停点） | `EXTRACTING`（Extractor）、`RESOLVING`（Resolver）、`ANALYZING`（Analyzer）、`ORGANIZING`（Organizer）、`QUERYING`、`EXPLORING`、`SYNTHESIZING`（Synthesizer） | 转入 `WAITING_FOR_INPUT`，等待 `get_workflow_context` / `submit_stage_output`（§8.1） |
| Host 决策（停点） | `CURATOR_REVIEW`（Host 扮演 Curator 角色，仅形成 `promotion_decision` 建议；最终批准须由具备 `reviewer` 权限且持有人工 `review grant` 的独立审核会话执行） | 转入 `WAITING_FOR_REVIEW`，由 `review_candidate` 逐 Candidate 驱动（§8.4、§11.2） |

- Runtime **MUST NOT** 在任何阶段内部调用 LLM；认知阶段的全部模型工作只能由 Host 完成。
- Evolution 的 `QUERYING` / `EXPLORING` / `SYNTHESIZING` 仅在显式启动 Evolution Run 时建模为停点；纯问答场景下 Host 直接调用只读 `query_knowledge`，不创建 Workflow Run（§7.2）。
- **认知阶段输出契约（V2.4.1，MUST）**：`QUERYING` 提交 `query_plan` 及所用 `knowledge_refs`；`EXPLORING` 提交 `findings` 与新增缺口；`SYNTHESIZING` 提交 `candidate_specs`，由 Runtime 物化为 Candidate 并以 `origin.workflow_id` 绑定本 Run。各阶段输出 Schema 位于 `schemas/knowledge/`。`CURATOR_REVIEW` 的 Prompt 由 `get_workflow_context` 在 `WAITING_FOR_REVIEW` 状态下同样分发（§11.1.3）。
- 同一 Workflow 的认知阶段可由不同 Host 会话甚至不同 Host 接续提交，Runtime 只校验 `pending_stage`、`context_version`、Schema 与调用方权限，不依赖 Host 进程存活（§11.1.3）。

### 8.2.1 Workflow 阶段与 Commit Queue / Candidate 状态耦合协议

`STAGING`、`COMMITTING`、`VERIFYING` 三个阶段与持久化 `commit_queue`（§13.3.1）及 Candidate 状态的映射与失败走向如下（MUST）：

| Workflow 阶段 | 进入条件（阶段 `COMPLETED` 判定） | 失败 / 异常走向 |
|---|---|---|
| `STAGING` | Promotion Gate 全部检查（§14.3）通过，且对应 `commit_queue` 项成功入队、Candidate 置为 `PROMOTION_PENDING` | Gate 拒绝时按阻断原因记录审计；Candidate 依阻断类型由 Runtime 决策转 `NEEDS_HUMAN_REVIEW` 或保持 `APPROVED` 并记录阻断原因，严禁转入与 §8.3 状态机不符的状态；Workflow 转 `WAITING_FOR_REVIEW`（Candidate 保持 `APPROVED`）或 `FAILED`，经 `review_candidate` 重新决策或 `manage_recovery` 解除阻断后回到 `QUEUED` |
| `COMMITTING` | 等待 CommitWorker 执行；队列项转为 `DONE` 且 Candidate 置为 `PROMOTED` 即阶段 `COMPLETED` | 队列项 `RETRY_WAIT` → Workflow 转 `RETRY_WAIT`（重试耗尽转 `FAILED`）；队列项 `BLOCKED_RECOVERY` → Workflow 转 `WAITING_FOR_REVIEW`（Candidate 已置 `NEEDS_HUMAN_REVIEW`） |
| `VERIFYING` | Read-back 校验、派生视图（`_index.md`、FTS5）刷新与一致性抽检全部通过后，Workflow 转 `SUCCEEDED` | 校验失败转 `FAILED` 并按 §13.3.4 判定是否进入 `RECOVERY_REQUIRED` |

STAGING 阻断回退规则（V2.4.1，MUST）：Workflow 因 Gate 阻断转入 `WAITING_FOR_REVIEW` 时，`pending_stage` 必须显式回退为 `CURATOR_REVIEW` 并递增 `context_version`，审计记录 `stage_reentry=promotion_blocked`；`get_workflow_context` 据此返回审核上下文，禁止把确定性 `STAGING` 阶段当作审核停点。

批次场景约束：一个 Workflow 涉及多个 Candidate 时，`COMMITTING → VERIFYING` 的推进必须以批次内全部队列项 `DONE` 为前提；任一队列项处于 `RETRY_WAIT` 或 `BLOCKED_RECOVERY` 时，Workflow 不得进入 `VERIFYING`。

### 8.3 Candidate Knowledge 状态机与内容冻结机制

为彻底消除状态转换缺口以及“审核通过版本 A、实际入库版本 B”的风险，Candidate 严格遵循以下状态机与内容冻结规则：

```text
DRAFT ──(discard_candidate)──► DISCARDED（终态；仅记录审计）
  │
  ▼
EVALUATING ──(discard_candidate)──► DISCARDED
  ├──► NEEDS_EVIDENCE ──(update_candidate)──► DRAFT ──► EVALUATING（强制重评）
  │                   └──► REJECTED（超时或确认无法补充，终态）
  ├──► REJECTED（自动评估硬规则拒绝，终态）
  ├──► NEEDS_HUMAN_REVIEW ──(review_candidate, START_REVIEW)──► IN_REVIEW
  │                                                              ├──► APPROVED
  │                                                              ├──► REJECTED（终态）
  │                                                              └──► NEEDS_EVIDENCE
  └──► APPROVED（仅限 admin 预配置低风险自动晋升策略且校验通过）
          │
          ▼
    PROMOTION_PENDING（进入 Commit Queue 等待单写者处理）
          │
          ▼
      PROMOTING（单写者 Commit Worker 正在执行提交协议）
          ├──► PROMOTED（Revision 已 COMMITTED 且 Read-back 通过，终态）
          ├──► COMMIT_FAILED ──(幂等键重试)──► PROMOTION_PENDING
          └──► NEEDS_HUMAN_REVIEW（Hash 漂移 / 基线冲突 / RECOVERY_REQUIRED）

NEEDS_HUMAN_REVIEW（来自 Gate 阻断、Hash 漂移或恢复锁定）的出口：
  ├──► (review_candidate: START_REVIEW → APPROVED / REJECTED / NEEDS_EVIDENCE)
  └──► (manage_recovery: RELEASE_TARGET_LOCK 且重新通过 §14.3 全部检查) ──► PROMOTION_PENDING
       ；内容已漂移时必须以 supersedes_candidate_id 创建新 Candidate 重走 DRAFT。
```

**Candidate 内容冻结与 Hash 校验规则（MUST）**：
1. **Hash 字段定义**（规范化序列化规则统一见 §15.3）：
   - `candidate_hash`：Candidate 规范化内容五字段（§15.3）的 SHA-256 摘要，每次内容更新时重新计算。
   - `reviewed_candidate_hash`：`APPROVED` 决策（人工审查或受控自动批准策略）瞬间所批准的 `candidate_hash` 快照。
2. **审核后冻结不变量**：
   - Candidate 一旦进入 `IN_REVIEW` 或 `APPROVED` 状态，**禁止原地修改其内容字段**。
   - 任何对已批准 Candidate 的修改请求必须被 Runtime 拒绝（返回 `CANDIDATE_FROZEN`），调用方只能基于原 Candidate 创建新版本的 Candidate（`supersedes_candidate_id`）并重新走 `DRAFT → EVALUATING → REVIEW` 流程。
3. **Promotion 强制比对**：
   - 在 `PROMOTION_PENDING → PROMOTING` 阶段，Runtime 必须重新计算当前 Candidate 内容的实时 SHA-256，并与 `reviewed_candidate_hash` 及 `candidate_hash` 逐字节比对。
   - 若三者任一不一致，Runtime 必须立即阻断提交，记录安全告警事件 `CANDIDATE_HASH_MISMATCH`，并将状态置为 `NEEDS_HUMAN_REVIEW`。
4. **缺失转换的显式实现（V2.4.1，MUST）**：`COMMIT_FAILED → PROMOTION_PENDING` 由 CommitWorker 以原幂等键重试；`NEEDS_HUMAN_REVIEW → IN_REVIEW` 由 `review_candidate(decision=START_REVIEW)` 驱动；`NEEDS_EVIDENCE → DRAFT` 由 `update_candidate` 补充证据驱动；废弃由 `discard_candidate` 驱动。上述动作均写入 `state_transitions`。
5. **恢复锁定出口（V2.4.1，MUST）**：`manage_recovery(action=RELEASE_TARGET_LOCK)` 仅由 admin 在核查完成后执行；解除后队列项回到 `PENDING`，Candidate 必须重新通过 §14.3 全部检查才能回到 `PROMOTION_PENDING`。内容 Hash 与 `reviewed_candidate_hash` 不一致时不得复用原 Candidate，必须以 `supersedes_candidate_id` 新建。
6. **审批与建议分离（V2.4.1，MUST）**：Host Curator 产出的 `promotion_decision` 只是建议，不产生 `APPROVED`；只有持有 `reviewer` 权限与人工 `review grant` 的审核会话调用 `review_candidate` 才能锁定 `reviewed_candidate_hash`。

### 8.4 状态转换不变量与治理要求

- **状态转换表与守卫（Guard）**：每种对象（Workflow、Candidate、Revision、Conflict）必须在 Runtime 代码中定义显式状态转换表与前置守卫函数；非法转换由 Runtime 拒绝并返回 `INVALID_STATE_TRANSITION`。
- **事务化状态变更**：所有状态变更必须在 SQLite 事务中写入状态历史表 `state_transitions`，记录 `object_type`、`object_id`、`from_state`、`to_state`、`actor`（来自认证上下文，`LOCAL_PROCESS_CREDENTIAL` 模式下为复合标识，见 §11.1.2）、`timestamp`、`reason`、`workflow_id`、`correlation_id`、`session_id`（V2.2.3 增补，支持会话级审计聚合）。
- **补证据闭环**：`NEEDS_EVIDENCE → DRAFT` 后，状态机强制要求必须重新执行 `EVALUATING`，禁止直接跳转至 `APPROVED` 或 `PROMOTED`。退回补证据时 `CURATOR_REVIEW` 阶段保持 `WAITING_FOR_REVIEW`（阶段不置 `COMPLETED`），补证后重新进入审核（§8.4 末条）。
- **幂等与并发控制**：重试使用稳定幂等键；相同幂等键和相同输入 Hash 不得重复产生 Revision。取消请求对已进入 `PENDING_COMMIT` 的任务转为“停止后续步骤”，必须先完成提交恢复判定。
- **状态正交性**：Workflow、Candidate、Revision、Conflict 四类对象的状态相互关联但独立存储，严禁混用同一状态字段。
- **废弃终态**：`DRAFT` / `EVALUATING` 状态的 Candidate 可显式转入 `DISCARDED` 终态；`DISCARDED` 仅记录审计事件，不产生 Revision 与正式知识映射，不可逆。
- **审核通道唯一性**：Workflow 进入 `CURATOR_REVIEW` 阶段时转 `WAITING_FOR_REVIEW`；`review_candidate` 是驱动 Candidate 审核状态的唯一对外接口，每次调用对应单个 Candidate 决策；批次审查必须逐 Candidate 调用并分别记录 `reviewed_candidate_hash`；批次内全部 Candidate 达到终态决策（`APPROVED` / `REJECTED`）后，`CURATOR_REVIEW` 阶段方可置 `COMPLETED` 并使 Workflow 回到 `QUEUED`。`NEEDS_EVIDENCE` 是非终态退回：该 Candidate 尚未完成审核，Workflow 必须停留在 `WAITING_FOR_REVIEW`，待其按 §8.3 重新进入 `EVALUATING` 并再次审核至终态后，批次才算完成。
- **人工审核授权通道（V2.4.1，MUST）**：`review_candidate` 除 `reviewer` 角色外，还要求传输层携带由本机人工审核会话签发的 `review grant`（含 `candidate_ids`、`expires_at`、工作区范围，见 §11.1.2）；Host Agent 会话默认不持有该凭证。审核决策的 `actor` 记为 OS 用户 + 审核会话，`carrier=LOCAL_REVIEW_CREDENTIAL`，与提取阶段的 `actor` 分开留痕。

# 第四部分：知识模型与文件规范

## 9. 知识模型

### 9.1 核心知识对象

| 对象 | 说明 |
|---|---|
| Source | 原始资料及其来源元数据 |
| Document | Source 归一化后的可处理文档 |
| Fact | 可核验的原子事实或主张 |
| Entity | 人、组织、产品、系统、项目等实体 |
| Concept | 抽象概念、方法、技术和主题 |
| Relation | Entity、Concept、Fact 之间的关系 |
| Synthesis | 基于多个事实或页面形成的综合认知 |
| Open Question | 尚未解决的问题或知识缺口 |
| Conflict | 不同事实、来源或口径之间的冲突 |
| Candidate Knowledge | 尚未正式晋升的候选知识 |
| Knowledge Revision | 正式知识库的一次版本快照或变更集 |

### 9.2 Fact 与 Synthesis 必须区分

- **Fact**：能够追溯到来源证据的陈述。
- **Synthesis**：基于多个事实进行的综合、比较、归纳或解释。

Synthesis 可以包含模型推理，但必须明确标注证据基础、推理边界和适用范围，不能伪装成原文事实。

### 9.3 Source、Evidence 与统一文档 Locator 模型

Source 表示原始资料；Evidence 表示支持、反驳或限定某项 Fact / Synthesis 的具体证据定位。

为确保 PDF、DOCX、Markdown、TXT、HTML、XLSX 等异构格式具备可验证、可自动定位的引用契约，V1 定义**统一文档 Locator 模型（Document Locator Schema）**：

```json
{
  "source_id": "src-20261204-001",
  "document_id": "doc-20261204-001",
  "normalization_version": "norm-v1.0",
  "locator_type": "pdf_page | docx_section | markdown_heading | text_line | html_dom | xlsx_cell",
  "coordinates": {
    "page": 12,
    "section_path": ["3. 财务表现", "3.2 现金流"],
    "heading_anchor": "sec-3-2",
    "dom_selector": null,
    "sheet_name": null,
    "cell_range": null,
    "char_start": 4520,
    "char_end": 4685,
    "line_start": 118,
    "line_end": 122
  },
  "quote_text": "2025财年经营活动产生的现金流量净额为人民币14.2亿元。",
  "quote_hash": "sha256:...",
  "evidence_relation": "supports | contradicts | qualifies",
  "confidence": 0.98
}
```

定位约束：
- `char_start` / `char_end` 基于归一化文本（`normalized.md`）的 Unicode code point 偏移量（明确**非** UTF-8 byte offset），校验算法必须按 code point 计数，保证所有格式均有统一的文本级复核锚点。
- 各格式特有坐标（如 PDF 的 `page`、DOCX 的 `section_path`、XLSX 的 `sheet_name` + `cell_range`、HTML 的 `dom_selector` / `heading_anchor`）按实际解析能力填充；无法提供精确页码时允许为 `null`，但严禁伪造坐标。
- `quote_hash` 为 `quote_text` 经空白规范化后的 SHA-256，用于快速校验摘录与归一化原文是否一致。

### 9.4 冲突治理：分层状态与 Reopen 机制

冲突不能简单覆盖。至少支持：
- 不同来源的陈述并存；记录来源时间、事实适用时间和采集时间。
- 标注不同口径、范围、单位、定义和适用条件。
- 事实被新事实替代时，保留旧事实及 `superseded_by` 关系；不得物理删除历史事实。

#### 9.4.1 Conflict 两层三类状态模型

为避免将未解决的冲突误当作已关闭状态，Conflict 状态严格划分为以下三类：

| 状态分类 | 状态枚举 | 语义定义 | 对 Promotion Gate 的影响 |
|---|---|---|---|
| **活跃状态（Active）** | `OPEN`、`IN_REVIEW` | 冲突刚被发现或正在分析/人工裁决中 | **阻断**涉及该事实槽位的高风险晋升 |
| **未解决状态（Unresolved）** | `UNRESOLVED` | 经分析确认当前证据不足或暂时无法裁决，显式挂起保留 | **仍视为活跃未闭环问题，保持阻断**涉及该事实槽位的高风险晋升，并生成关联 `Open Question` |
| **解决状态（Resolved / Closed）** | `RESOLVED_BY_SCOPE`、`RESOLVED_BY_TIME`、`RESOLVED_BY_AUTHORITY`、`RESOLVED_BY_DEFINITION`、`RETAINED_AS_DIFFERENT_CLAIMS` | 已给出明确裁决结论、证据依据与处理动作 | **解除阻断**，允许按裁决规则晋升 |

解决状态处理动作规范：

| 解决状态 | 适用条件 | 处理动作 |
|---|---|---|
| `RESOLVED_BY_SCOPE` | 两个陈述适用范围不同 | 保留双方，补充 Scope |
| `RESOLVED_BY_TIME` | 事实随时间变化 | 保留历史值，建立有效时间区间和替代关系 |
| `RESOLVED_BY_AUTHORITY` | 来源权威等级有明确规则 | 记录权威规则和证据，不删除低权威来源 |
| `RESOLVED_BY_DEFINITION` | 指标、术语或统计口径不同 | 保留双方并补充定义 |
| `RETAINED_AS_DIFFERENT_CLAIMS` | 无法归并但可确认是不同主张 | 保留为不同 Fact，并关联说明 |

#### 9.4.2 Conflict Reopen 与历史不可变规则

当已处于 `RESOLVED_*` 或 `UNRESOLVED` 状态的 Conflict 遇到新的高权威证据、口径澄清或人工复核推翻原结论时，必须执行 **Conflict Reopen**：
1. **禁止覆盖历史裁决**：原 Conflict 裁决记录（`conflict_resolutions` 表记录）设为只读历史快照，不得原地修改或删除。
2. **创建新 Conflict Revision**：触发 `REOPEN` 动作后，Conflict 状态转回 `OPEN`（或直接进入 `IN_REVIEW`），`conflict_revision` 递增，记录 `reopen_reason`、`trigger_evidence_refs`、`reopened_by`（认证身份）与 `reopened_at`。
3. **重算影响范围**：Conflict 重新打开后，自动触发 Impact Analysis 评估此前依赖该裁决结果的 Fact 或 Synthesis 是否需要标记为 `stale` 并复核。

### 9.5 Candidate 与正式知识对象的映射规则

Candidate 通过 Promotion Gate 并完成提交后，Runtime 按决策类型建立可追溯映射（记录在 `candidate_promotions` 关联表中）：

| Promotion 决策 | 知识对象 ID 映射行为 | 版本与页面影响 |
|---|---|---|
| `PROMOTE_NEW` | 分配全局唯一的稳定 `knowledge_id`（格式 `<type>-<ulid>`），写入 `candidate.promoted_knowledge_id` | 创建新 Markdown 主页面，初始 `revision = 1` |
| `UPDATE_EXISTING` | 绑定目标已有的 `target_knowledge_id`，不改变对象身份 ID | 更新对应 Markdown 主页面，`revision` 递增（`N → N+1`），保留上一版快照 |
| `LINK_EXISTING` | 绑定源与目标 `knowledge_id`，创建新的 `relation_id` | 更新源或目标主页面的关联引用区块，`revision` 递增 |
| `KEEP_OPEN` | 对应 Candidate type 必须为 `open_question`；Runtime 在提交时确定性创建或关联 `open_question_id`，不生成正式 Fact/Synthesis | 不修改既有正式 Fact/Synthesis/Entity/Concept 页面；新建 Open Question 时按单主页面提交约束（§13.3.2）创建 `wiki/questions/` 页面（初始 `revision = 1`），关联已有 Open Question 时不修改页面、仅记录状态流转 |
| `REJECT` | 无正式知识对象映射 | 仅保留 Candidate 与拒绝原因审计记录 |

**Conflict 创建与裁决通道（V2.4.1）**：Candidate `type=conflict` 经 `PROMOTE_NEW` 创建 Conflict 对象与 `wiki/conflicts/` 主页面（初始 `revision=1`）；`type=conflict_resolution` 经 `UPDATE_EXISTING` 绑定既有 `conflict_id`，并写入只读历史表 `conflict_resolutions`。Analyzer 提出的 Conflict 创建 / Reopen 建议必须物化为上述两类 Candidate；`reopen_conflict` 只负责状态回退与影响分析，不替代裁决 Candidate。REJECT 选项是审核决策而非正式知识对象，不产生 Revision。

### 10.1 Markdown 是知识阅读层

Markdown 是人和 Agent 可直接阅读、审查和版本管理的知识表达层，但不得成为唯一的状态数据库；SQLite 与文件系统的存储分工以 §13.1 为准。

### 10.2 建议目录

```text
workspace/
├── sources/
│   ├── inbox/                   # source_ref=workspace_relative_file 的入口目录
│   └── <source-id>/
│       ├── source.json
│       ├── raw/<original-filename>
│       └── normalized.md
├── wiki/
│   ├── _index.md                 # 派生导航索引（可从 SQLite + 主页面重建）
│   ├── sources/
│   ├── facts/
│   ├── entities/
│   ├── concepts/
│   ├── syntheses/
│   ├── questions/
│   └── conflicts/
├── candidates/
│   └── <candidate-id>/
├── revisions/
│   └── <revision-id>/
│       ├── meta.json
│       └── snapshots/
├── artifacts/
│   └── <run-id>/
└── backups/
    └── <backup-id>/
```

### 10.3 页面 Frontmatter

统一使用 YAML Frontmatter，至少包含：

```yaml
---
id: "fact-01jem8x9k2..."
type: "fact"
title: "Example fact"
status: "active"
created_at: "2026-12-04T00:00:00Z"
updated_at: "2026-12-04T00:00:00Z"
revision: 1
source_ids:
  - "src-20261204-001"
tags: []
---
```

不同类型可增加专属字段。正式 Schema 必须在 Phase 0 对照上游 Notebook 和 Prompt 后确定。

### 10.4 页面链接与索引

- 使用稳定 `knowledge_id`，避免仅依赖易变标题。
- 使用 Wikilinks 或统一的内部链接语法。
- `_index.md` 属于**派生导航视图**，由 Runtime 确定性生成器维护，可随时从 SQLite 元数据与正式 Markdown 页面全量重建。
- 页面改名或迁移必须更新引用，并保留必要的迁移说明；标题与路径变化不得导致知识对象身份丢失。
- 链接有效性由 Runtime Lint 检查。

### 10.5 页面大小与拆分

应避免单个 Markdown 文件过大。上游 Managed Memory Store 的 100KB 限制属于上游平台约束，不应直接视为本项目硬限制；但应通过页面拆分、引用和索引控制上下文成本与可维护性。

# 第五部分：Runtime 技术架构

## 11. Runtime 模块划分

V1 采用 Python 模块化单体，不引入不必要的微服务。Runtime 的全部模块均为确定性代码；V2.4.0 起 Runtime 不包含 `providers/` 模块，不发起任何模型 API 调用（§17.1）。

| 模块 | 职责 |
|---|---|
| `ingestion/` | 文件接入、URI/路径安全校验、来源登记、Manifest |
| `normalization/` | PDF、DOCX、Markdown、TXT（P0）及后续格式归一与 Locator 生成 |
| `knowledge/` | Fact（含身份规范化）、Entity、Concept、Relation、Synthesis、Conflict 领域模型 |
| `agents/` | Host 提交结果的结构化输出解析与 Schema 校验（仅 parser）；**不含** Prompt 组装编排、模型调用与 Provider |
| `workflow/` | 状态机、批次调度、重试、恢复、认知阶段上下文分发（`get_workflow_context`）与 `WAITING_FOR_INPUT` 停点管理 |
| `retrieval/` | jieba 预分词、FTS5 检索、精确匹配与多路融合排序 |
| `promotion/` | Candidate 内容冻结校验、评估、晋升门禁与 Commit Queue 入队 |
| `validation/` | Schema、来源 Locator、链接、冲突和一致性检查 |
| `storage/` | SQLite（WAL）、Single-Writer Commit Worker、Markdown、文件系统与备份恢复 |
| `security/` | 身份上下文鉴权（AuthZ）、工具输出 Data Egress Policy、PII/Secrets 检测与脱敏、占位符还原 |
| `audit/` | 操作记录、Revision 历史、审计与 Host 自报模型信息留痕 |
| `mcp/` | 对外 MCP Server、JSON Schema 校验与认证上下文提取 |

### 11.1 MCP 工具契约与安全 Envelope

MCP 是 Host 调用 Runtime 的主要接口。工具名称、请求/响应结构与错误码以独立工程契约文件为准，Spec 仅定义契约原则与边界。

#### 11.1.1 独立 JSON Schema 契约目录

```text
schemas/
└── mcp/
    ├── common/
    │   ├── request-envelope.schema.json
    │   └── response-envelope.schema.json
    ├── tools/
    │   ├── ingest-source.schema.json
    │   ├── run-workflow.schema.json
    │   ├── get-workflow-status.schema.json
    │   ├── get-workflow-context.schema.json      # V2.4.0：取认知阶段上下文
    │   ├── submit-stage-output.schema.json       # V2.4.0：提交认知阶段结果
    │   ├── create-candidate.schema.json          # V2.4.0：Host 直接提交候选知识
    │   ├── query-knowledge.schema.json
    │   ├── get-candidate-status.schema.json
    │   ├── review-candidate.schema.json
    │   ├── promote-candidate.schema.json
    │   ├── reopen-conflict.schema.json
    │   ├── run-lint.schema.json
    │   ├── update-candidate.schema.json          # V2.4.1
    │   ├── discard-candidate.schema.json         # V2.4.1
    │   ├── get-artifact.schema.json              # V2.4.1
    │   └── manage-recovery.schema.json           # V2.4.1
    └── errors/
        └── error.schema.json
```

#### 11.1.2 权威身份来源与请求 Envelope 分离（MUST）

**严禁信任调用方在普通业务输入参数中声明的身份或权限字段。**

请求报文分为**调用方请求载荷（Request Envelope）**与**传输层认证上下文（Authenticated Transport Context）**两部分：

1. **调用方请求载荷（`request-envelope.schema.json`）**：
   ```json
   {
     "schema_version": "1.0.0",
     "request_id": "req-01jem...",
     "correlation_id": "corr-01jem...",
     "idempotency_key": "idem-...",
     "input": {}
   }
   ```
   - `schema_version`：必填语义化版本号（如 `"1.0.0"`），用于接口兼容性校验。
   - `input` 中**不再允许**调用方自行传入 `actor`、`roles`、`workspace_id` 或 `reviewer` 作为权限依据；若调用方在 `input` 中夹带这些字段，Schema 校验直接拒绝（`SCHEMA_VALIDATION_ERROR`）。

2. **身份与权限权威来源映射表**：

| 上下文属性 | 权威来源 | Runtime 处理方式 |
|---|---|---|
| `actor` | Host / MCP 传输层认证上下文（Session Token / 本地进程凭证） | Runtime 从已验证会话中提取，写入审计日志 |
| `workspace_id` | 认证会话绑定的授权工作区范围 | Runtime 校验请求目标是否在会话授权工作区内，越权返回 `PERMISSION_DENIED` |
| `roles` | Runtime 本地配置的角色映射表（根据已验证 `actor` 映射） | Runtime 独立执行 RBAC 权限检查 |
| `reviewer` | Runtime 直接从当前已验证 `actor` 获取 | `review_candidate` 严禁由 Agent 在参数中自填 `reviewer` |
| `idempotency_key` | 调用方生成，Runtime 校验 | 写操作必填；相同键但 `input` Hash 不同返回 `IDEMPOTENCY_CONFLICT` |
| `correlation_id` | 调用链上下文 | 贯穿 Workflow、Audit 与 Trace 记录 |

##### 传输模式与身份模式（V2.3.0 泛化修订，MUST）

V1 Phase 1 采用 **stdio 传输 + `LOCAL_PROCESS_CREDENTIAL` 本地单用户进程凭证模式**。V2.3.0 将其定义为 **Host 中立、按固定优先级探测的载体检测链**；CodeBuddy 已按 §24 重测确认命中优先级 2 并判定 GO（附录 E）。V1 仅启用 stdio；streamableHttp / sse 虽为宿主官方支持项，但须先定义独立传输身份模式并重测方可启用——§3.1 的“支持”仅描述宿主能力，不代表 Noema V1 已启用。

- **信任边界 = 本机进程**：身份凭证由宿主进程通过环境变量注入，随进程轮换，不含账号级用户 ID。Runtime 只信任进程环境注入的载体，严禁从业务 `input` 读取任何身份字段（本节上方规则不变）。
- **载体检测链（按优先级，确定性，MUST）**：Runtime 启动时按顺序探测，命中第一个合法载体即固定为该会话身份来源，并在审计中记录载体类型；不得在请求间重新探测。

  | 优先级 | 载体 | 提取内容 | 状态 |
  |---|---|---|---|
  | 1 | `CODEBUDDY_VLM_CONTEXT`（JWT，若存在） | `sessionId`、`workspace` | 重测确认不存在则跳至 2 |
  | 2 | `CODEBUDDY_SESSION_ID` / `CLAUDE_SESSION_ID`（纯会话标识） | `sessionId`；`workspace` 从授权 `cwd` 推导 | 重测命中（附录 E） |
  | 3 | OS 身份（见下） | 仅 `os_identity`，`sessionId` 标记为 `unknown-session` | 降级模式，须告警并限制为只读，禁止晋升/提交 |

  全部载体均未命中且工作区策略要求认证时，Runtime 必须 Fail-Closed 拒绝启动/拒绝请求（返回 `IDENTITY_CARRIER_MISSING`），严禁"无身份即视为 admin"。优先级 3 是否允许启用由工作区策略显式配置，默认关闭。
- **多 Host 载体登记（V2.4.0 新增，MUST）**：检测链对所有已登记 Host 保持 Host 中立（优先级 2 已覆盖 Claude Code 的 `CLAUDE_SESSION_ID`）。其他 Host 的专属载体由各 Host Adapter 在 `harness/hosts/<host>/README.md` 中登记，并须经该 Host 的 B-1 / B-2 / B-3 重测命中后方可启用（§3.3）；未登记载体或重测未命中的 Host 不得驱动正式流程。
- **MCP 配置禁止覆盖身份载体（V2.3.0 新增，MUST）**：CodeBuddy 官方文档明确 `mcp.json` 中 `env` 的值**不做变量展开**且**显式配置值优先于继承的同名环境变量**。因此：
  - Host Adapter 的 `mcp.json` 模板中**严禁**声明上表任何载体同名变量（连占位符 `"${CODEBUDDY_SESSION_ID}"` 也不允许，它会被当成字面量，构成伪造身份）。
  - 载体必须由宿主进程**继承**注入；Runtime 启动时须校验载体值具备预期结构（JWT 可解析 / sessionId 为 ULID 或 UUID 形态），字面量占位符与空值一律视为无效载体。
  - 路径类配置（`command`、`args`、`cwd`）按各 Host 官方规则使用 `${workspaceFolder}` 等变量，但 `env`/`headers` 中禁止使用变量占位符。CodeBuddy 配置模板见 `harness/hosts/codebuddy/mcp-mappings/README.md`。
- **`actor` 复合标识**：`actor = os:<os_identity>+session:<sessionId>`。Windows 下 `os_identity = <USERNAME>@<USERDOMAIN>`；macOS / Linux 下 `os_identity = <USER>@<hostname>`（无 USERDOMAIN 时的确定性兜底）。OS 身份跨会话稳定，保证审计连续性；`sessionId` 保证会话隔离，防止身份串会话。载体类型一并写入审计（如 `carrier=CODEBUDDY_SESSION_ID`）。
- **防伪不变量**：调用方在 `input` 中伪造 `actor` / `roles` / `user_id` / `workspace_id` 等字段与传输层载体完全可区分，Runtime 按 `SCHEMA_VALIDATION_ERROR` 拒绝的行为不变；`mcp.json` 中伪造载体同样属于伪造，按 `IDENTITY_CARRIER_MISSING` 拒绝。
- **门禁运行时强制（V2.4.1，MUST）**：工作区策略 `allowed_host_carriers` 将已过门禁的 Host 映射到允许的载体类型，默认仅 `codebuddy: [CODEBUDDY_SESSION_ID, CLAUDE_SESSION_ID]`。任何写操作若来自未登记载体或重测未命中的 Host，返回 `PERMISSION_DENIED`；非正式测试工作区须显式配置 `allow_ungated_hosts=true`，且产物不得进入正式知识库。Runtime 只依据传输层载体裁决，Host 自报 `model.host` 不作依据（§17.2）。V1 边界：载体只证明本机进程会话，不证明 Host 品牌；若未过门禁的 Host 复用同名载体，门禁按载体而非品牌生效（附录 G.4）。
- **人工审核凭证 `LOCAL_REVIEW_CREDENTIAL`（V2.4.1，MUST）**：由本机人工审核会话签发 `review grant`（`candidate_ids`、`workspace_id`、`expires_at`、签名），经传输层注入，仅用于 `review_candidate`。Host Agent 会话默认不持有该凭证；缺失或范围不符返回 `REVIEW_GRANT_MISSING`（`PERMISSION_DENIED` 子类）。审核 `actor` 与提取阶段分开留痕（`carrier=LOCAL_REVIEW_CREDENTIAL`）。V1 边界声明：同一 OS 用户仍可主动把 grant 交给 Agent，Runtime 不阻止该人为行为，故审核确认内容必须在审计中单独记录。
- **`HTTP_CONTEXT` 模式（保留，V1 不启用）**：未来需要账号级用户身份时切换 HTTP server 传输，读取 `X-CodeBuddy-MCP-Context` 请求头，届时修订本节并重测。

**V1 审计边界声明**：`LOCAL_PROCESS_CREDENTIAL` 模式下，审计可追溯粒度为「OS 用户 + 会话」，无法区分同一自然人的多个并发会话窗口；CodeBuddy 重测仅提供纯会话标识（无账号级 ID）。此边界作为 V1 显式限制记录，V2 多用户化时必须重新设计审计模型（§25 第 11 项）。

#### 11.1.3 V1 最小 MCP 工具集合

| 工具 | 用途 | 关键输入（`input`） | 关键输出 / 副作用 |
|---|---|---|---|
| `ingest_source` | 登记并接入资料 | `source_ref`（类型区分本地授权路径/受控引用）、`metadata` | 两阶段契约：同步完成 Source 登记与安全校验，返回 `source_id`、`workflow_id`、`ingestion_status`（初始 `QUEUED` / `RUNNING`）；归一化与 Locator 生成异步执行，`document_ids` 经 `get_workflow_status` 产物引用获取 |
| `run_workflow` | 启动工作流 | `workflow_type`、`input_refs`、`options` | `workflow_id`、`status`、`pending_stage`（若已到达 Host 停点）；创建 Workflow Run。认知阶段由 Runtime 停下等待 Host 提交，**Runtime 不在阶段内调用模型** |
| `get_workflow_status` | 查询运行状态 | `workflow_id` | 状态、阶段、错误、产物引用；只读 |
| `get_workflow_context` | 取回认知 / 审核阶段上下文（V2.4.1 扩展） | `workflow_id`、`stage`（可选，默认 `pending_stage`） | `stage`、`context_version`、Prompt（文本 + `prompt_version`）、输入产物（批次 Manifest、归一化文本片段或 Locator 范围、前序阶段结果）、输出 Schema 引用与版本；只读；仅在 Workflow 处于 `WAITING_FOR_INPUT`（认知阶段）或 `WAITING_FOR_REVIEW`（Curator 阶段）时返回，否则 `INVALID_STATE_TRANSITION` |
| `submit_stage_output` | 提交认知阶段结果（V2.4.0） | `workflow_id`、`stage`、`context_version`、`output`（须符合阶段 Schema）、`model`（可选，Host 自报） | 成功：阶段 `COMPLETED`、新 `status` / `pending_stage`；失败：错误码且 Workflow 保持 `WAITING_FOR_INPUT`；写入审计，不直接写 Wiki |
| `create_candidate` | Host 直接提交候选知识（V2.4.0） | `type`、`content`、`evidence_refs`、`related_knowledge_ids`、`origin`（`workflow_id` 可选、`agent_role`）、`model`（可选）、`supersedes_candidate_id`（V2.4.1，派生新版本时必填） | `candidate_id`、`status`（初始 `DRAFT`，随即进入 `EVALUATING`）；仅创建 Candidate，不写 Wiki |
| `query_knowledge` | 检索正式知识 | `query`、`filters`、`top_k` | `knowledge_refs`、`evidence_refs`、`snippets`；只读；**不返回 `answer`**——答案综合由 Host 完成 |
| `get_candidate_status` | 查询候选状态 | `candidate_id` | Candidate、评测、冻结 Hash、审查和门禁状态；只读 |
| `review_candidate` | 提交审查决策（唯一审核接口） | `candidate_id`、`decision`（`START_REVIEW` / `APPROVE` / `REJECT` / `RETURN_FOR_EVIDENCE`）、`rationale`、`evidence_refs`；**须持 `reviewer` 角色与传输层 `review grant`** | `review_event_id`、新状态、`reviewed_candidate_hash`；写入审计，不直接写 Wiki |
| `promote_candidate` | 手动请求晋升 / 重试 / 解除阻断后重新入队 | `candidate_id`、`expected_target_revision`、`expected_candidate_hash` | `promotion_id`、`gate_result`、`revision_id` 或阻断原因；入队单写者提交；Workflow 内正常路径由 Runtime 自动入队（§14.3 前注） |
| `run_lint` | 执行治理检查 | `scope`、`ruleset_version`、`fix_mode`（默认 `false`） | `findings`、`severity`、`artifact_ref`；`fix_mode=true` 仅限派生索引与格式修复；每次调用创建并关联 Maintenance Workflow Run |
| `reopen_conflict` | 重新打开已裁决 / 挂起冲突 | `conflict_id`、`reopen_reason`、`evidence_refs` | 新 `conflict_revision`、状态（`OPEN` / `IN_REVIEW`）；触发 Impact Analysis 与审计；权限见 §11.2 |
| `update_candidate`（V2.4.1） | 补充证据 / 修正草稿 | `candidate_id`、`evidence_refs`、`content` | 状态转回 `DRAFT` 并强制重评；仅允许 `NEEDS_EVIDENCE` / `DRAFT`，冻结态返回 `CANDIDATE_FROZEN` |
| `discard_candidate`（V2.4.1） | 显式废弃候选 | `candidate_id`、`reason` | 状态转 `DISCARDED` 终态；仅允许 `DRAFT` / `EVALUATING`，仅记录审计 |
| `get_artifact`（V2.4.1） | 读取运行产物内容 | `artifact_ref`、`range`（可选） | 经 Data Egress Policy 脱敏后的内容；Impact Analysis 与 Lint 报告必须经此工具获取，禁止依赖 Host 直读 |
| `manage_recovery`（V2.4.1） | 管理员受控恢复 / 备份 / 还原 | `action`（`INSPECT` / `RELEASE_TARGET_LOCK` / `RETRY_QUEUE_ITEM` / `CREATE_BACKUP` / `RESTORE_BACKUP`）、目标 ID | 恢复判定与写静默窗口；仅 `admin`，全部动作写审计；`RESTORE_BACKUP` 前必须停止 Runtime 写入服务 |

契约补充规则：
- **长任务异步语义**：`ingest_source`（大文件/批量）与 `run_workflow` 采用异步执行模型，立即返回 `workflow_id` 与初始状态（`QUEUED` / `RUNNING` / `WAITING_FOR_INPUT`），调用方通过 `get_workflow_status` 轮询或订阅进度（`ingest_source` 两阶段契约见上表）；同步查询接口（如 `query_knowledge`）设置明确超时上限（默认 30s）。
- **停点驱动而非后台推理（V2.4.0，MUST）**：认知阶段不是 Runtime 的后台任务，而是持久化于 SQLite 的 `WAITING_FOR_INPUT` 等待状态；Runtime 不得为推进认知阶段而调用模型。Host 可在任意时刻（包括宿主重启后的新会话、另一个已过门禁的 Host）调用 `get_workflow_context` 接续处理。
- **Host 输出不可信原则（V2.4.0，MUST）**：`submit_stage_output` / `create_candidate` 的 `output` 一律按阶段 Schema 校验，Evidence `quote_hash`、Locator 与 Secrets/PII 检查在 Runtime 内确定性执行；`model` 字段为 Host 自报的声明式元数据，仅写入审计与 Candidate `origin`，不得作为权限、晋升或门禁依据（§17.2）。
- **任务态外置持久与重连续查（V2.2.3 增补，V2.3.0 修订，V2.4.1 澄清，MUST）**：stdio MCP Server 进程随宿主重启被终止，进程内存态不可跨会话存活。CodeBuddy 重测已确认会话内身份稳定、跨会话 sessionId 轮换；宿主是否自动重拉 Server 未单独精确测量（附录 E.2），Runtime 不得假设等价。无论宿主是否自动重拉，所有 Workflow / Candidate / Commit Queue / Revision 状态以及 PII 占位符映射（§19.1.1）必须持久化于 SQLite（§13.2），严禁依赖 Server 进程内存态；宿主重启后的新会话必须可凭 `workflow_id` / `candidate_id` 续查且结果与重启前一致。此要求纳入 Phase 1 验收（§24）。
- **工具按需加载兼容（V2.3.0 增补，MUST）**：CodeBuddy 采用 `ToolSearch` 按需加载工具定义，工具"已连接"不等于"已对本会话可用"。Host Adapter 必须保证上述最小工具集合的 `name`、`description` 与 JSON Schema 可被按需检索命中；Runtime 契约不得依赖工具描述常驻上下文。工具被禁用或检索未命中时返回 `RETRIEVAL_ERROR` 或明确的不可用提示，严禁静默降级为 Agent 直接写文件。
- **Run 切分与阶段跳过（V2.4.1，MUST）**：`ingest_source` 创建 INGESTION Run 并在 `BATCHING` 后以 `SUCCEEDED` 终态；`run_workflow(DISTILLATION)` 以该 Run 的 Batch Manifest 作为 `input_refs`，从 `EXTRACTING` 起推进。前三个阶段的跳过原因码 `ingested_by_separate_run` 写入 `workflow_steps` 与审计。
- **晋升入口（V2.4.1，MUST）**：`PROMOTION_GATE` 对 `APPROVED` Candidate 由 Runtime 以 `system:auto-promoter` 服务身份自动完成 §14.3 检查并入队；`promote_candidate` 是 publisher 的手动重试 / 再检查入口，不构成正常流程的额外审批。
- **Candidate 物化（V2.4.1，MUST）**：Distillation 的 `ORGANIZING` 与 Evolution 的 `SYNTHESIZING` 阶段结果中的候选单元由 `submit_stage_output` 确定性物化为 Candidate（`DRAFT → EVALUATING`），不得直接写 Wiki；纯问答场景使用 `create_candidate`。
- **工具版本兼容策略**：`schema_version` 遵循 SemVer；向后兼容的字段新增升级 Minor 版本，破坏性变更升级 Major 版本并由 Runtime 在握手阶段校验支持范围，不兼容返回 `UNSUPPORTED_SCHEMA_VERSION`。
- **错误响应规范**：遵循 `errors/error.schema.json`，至少包含 `code`、`message`、`retryable`、`details`；敏感内容不得写入 `message` 或 `details`。

### 11.2 权限模型与写入授权

V1 采用工作区级最小权限模型，区分 `reader`、`contributor`、`reviewer`、`publisher`、`admin`。Runtime 仅根据认证上下文映射后的 `roles` 执行授权检查。Agent 身份默认仅拥有 `contributor` 权限（可读取、接入、生成 Candidate），**绝不自动拥有 `reviewer` 或 `publisher` 权限**。V2.4.1 补充：`reviewer` 还须叠加传输层人工 `review grant`（§11.1.2）；Host Curator 的模型判断只产生建议，不构成批准，也不得据此放宽任何门禁。

| 操作 | reader | contributor | reviewer | publisher | admin |
|---|---:|---:|---:|---:|---:|
| Query / Read (`query_knowledge`、`get_workflow_status`、`get_candidate_status` 等) | 是 | 是 | 是 | 是 | 是 |
| Run Workflow (`run_workflow`，按 `workflow_type` 授权) | 否 | 是 | 是 | 是 | 是 |
| Get Stage Context (`get_workflow_context`) | 是 | 是 | 是 | 是 | 是 |
| Submit Stage Output (`submit_stage_output`，仅认知阶段) | 否 | 是 | 是 | 是 | 是 |
| Create Candidate (`create_candidate`) | 否 | 是 | 是 | 是 | 是 |
| Ingest / Create Candidate (`ingest_source` 等) | 否 | 是 | 是 | 是 | 是 |
| Review Candidate (`review_candidate`，须 `review grant`) | 否 | 否 | 是 | 可选（具备时可审核，非必需） | 是 |
| Promote / Commit (`promote_candidate`) | 否 | 否 | 否 | 是 | 是 |
| Conflict Reopen (`reopen_conflict`) | 否 | 否 | 是 | 可选（同上） | 是 |
| Update / Discard Candidate (`update_candidate` / `discard_candidate`) | 否 | 是 | 是 | 是 | 是 |
| Get Artifact (`get_artifact`，经出站脱敏) | 是 | 是 | 是 | 是 | 是 |
| Manage Recovery (`manage_recovery`) | 否 | 否 | 否 | 否 | 是 |
| Run Lint (`fix_mode=false`, 只读检查) | 是 | 是 | 是 | 是 | 是 |
| Run Lint (`fix_mode=true`, 仅派生索引/格式) | 否 | 否 | 否 | 是 | 是 |
| Change policy / workspace config | 否 | 否 | 否 | 否 | 是 |

V1 单用户工作区即使由同一自然人使用，在本地会话启动时也需绑定明确的本地用户身份与角色配置，权限检查和审计不可省略。自动晋升必须通过配置化的低风险策略触发，由 Runtime 受控服务身份 `system:auto-promoter` 执行并记录策略版本。

`run_workflow` 的发起权限不等于阶段内动作授权：工作流内部的 Review 动作要求 `reviewer` 权限与人工 `review grant`；`PROMOTION_GATE` 的自动入队以 `system:auto-promoter` 受控服务身份执行（admin 配置并记录策略版本），不再要求调用方具备 `publisher`；手动 `promote_candidate` 与 Conflict Reopen 权限见上表。自动晋升仅在没有人类批准、且命中 admin 预配置低风险策略时启用。

## 12. 文档接入与归一化

### 12.1 支持格式与解析边界

| 优先级 | 格式 | 要求与边界 |
|---|---|---|
| P0（Phase 2） | PDF（原生文本）、DOCX、Markdown、TXT | 必须支持；解析失败必须返回明确错误码与定位信息。**扫描件/纯图片 PDF 不纳入 P0 原生解析范围**：若检测到 PDF 无可用文本层（文本覆盖率低于阈值），P0 阶段必须显式返回 `OCR_REQUIRED_UNSUPPORTED` 错误并阻断静默空提取 |
| P1（后续迭代） | HTML、XLSX、扫描件 PDF（OCR 增强） | 在 P0 稳定后实现；保留网页 DOM/标题结构、工作表/单元格定位；OCR 结果必须标记 `is_ocr=true`、OCR 引擎版本和字符置信度，不得等同于原生文本 |
| P2（按需求） | PPTX、EML | 由真实语料和业务需求决定是否纳入 V1.x |

### 12.2 `source_ref` 安全接入规范（防路径穿越与 SSRF）

`ingest_source` 禁止接受未经分类和校验的任意自由字符串 URI，必须结构化区分以下三种来源类型：

1. **`workspace_relative_file`**：工作区内 `sources/inbox/` 下的相对路径。Runtime 执行规范化路径解析（`realpath`），校验解析后路径严格位于工作区授权根目录内，拒绝包含 `..`、符号链接逃逸或越界路径（返回 `PATH_TRAVERSAL_DENIED`）。
2. **`user_authorized_local_file`**：经 Host（CodeBuddy 文件选择器 / 附件机制）显式授权的本地文件引用令牌或绝对路径。Runtime 校验该路径是否在当前会话授权白名单目录内，否则拒绝（`PERMISSION_DENIED`）。V2.3.0 补充：授权路径不得依赖 MCP 配置中 `env` 的变量展开传递（CodeBuddy 的 `env` 不做变量展开且显式值优先于继承值），必须使用 Host 官方支持的 `cwd` / `args` 路径变量或会话级授权机制（用例 D-1）。
3. **`remote_url`（V1 默认关闭，按需开启）**：仅当工作区策略显式允许远程抓取时启用。必须强制校验协议为 `https://`，解析目标域名 IP 并**阻断所有内网/回环/链路本地/云元数据保留网段**（`0.0.0.0/8`、`127.0.0.0/8`、`10.0.0.0/8`、`100.64.0.0/10`、`172.16.0.0/12`、`192.168.0.0/16`、`169.254.0.0/16`、`fc00::/7`、`::1`、`::ffff:0:0/96` 等），禁用不安全的自动跨网段重定向，防止 SSRF 攻击（违规返回 `SSRF_BLOCKED`）。

### 12.3 Normalization 要求与 Manifest

- 原始文件写入 `sources/<source-id>/raw/` 后设只读属性，不可变。
- 归一化输出 `normalized.md` 必须生成对应的 Document Locator 映射索引，保留标题、章节、页码、表格等结构。
- 记录解析器名称、版本、执行时间和 `normalized_hash`。
- 每次 Build 生成 Manifest，记录 Source ID、文件名、大小、Hash、归一化状态、批次 ID 和顺序、处理状态和错误、任务配置和 Prompt 版本。

## 13. SQLite 与文件系统存储

### 13.1 存储分工

| 存储 | 保存内容 |
|---|---|
| SQLite | Source 元数据、知识对象元数据、关系、Locator、Workflow 状态、Candidate、Commit Queue、Revision、Revision Items、Conflict 历史、Audit、FTS5 索引、加密 PII 占位符映射（`token_vault`）、审核 grant 元数据、派生重建队列 |
| Markdown | 正式知识页面和人可读内容 |
| File System | 原始文档、归一化内容、Host 各认知阶段的输入输出（经工具分发与提交）、运行产物、Revision 快照和一致性 Backup Set |

**权威性（V2.4.1）**：Candidate 的状态、内容和冻结 Hash 以 SQLite 为唯一事实源；`candidates/<candidate-id>/` 仅保存附件与脱敏 Trace 的工作副本，与 SQLite 不一致时以 SQLite 为准并在 Lint 中报告（§13.4 备份镜像同步执行该规则）。

### 13.2 SQLite 持久性与运行基线

V1 使用 Python 标准库 `sqlite3`，启动连接时必须执行并校验以下配置：
- `PRAGMA journal_mode = WAL;`（启用预写日志）
- `PRAGMA synchronous = FULL;`（确保事务提交时数据刷盘持久化，防止断电丢失已提交事务）
- `PRAGMA foreign_keys = ON;`（强制外键完整性）
- `PRAGMA busy_timeout = 5000;`（避免短时锁竞争直接失败）
- **FTS5 强制校验**：Runtime 启动自检时必须验证 `sqlite3` 编译支持 `fts5` 模块；若不支持，启动直接报错退出（`RUNTIME_STORAGE_INIT_ERROR`），不静默降级。
- 显式事务与编号化 Schema Migration 机制。

核心表至少覆盖：`sources`、`documents`、`facts`、`entities`、`concepts`、`relations`、`evidences`、`conflicts`、`conflict_resolutions`、`syntheses`、`candidates`、`candidate_evidences`、`candidate_promotions`、`workflows`、`workflow_steps`、`commit_queue`、`revisions`、`revision_items`、`state_transitions`、`audit_events`、`artifacts`、`open_questions`、`commit_worker_lease`、`token_vault`、`review_grants`、`derived_rebuild_queue`。`token_vault` 仅存密文与作用域 / 过期元数据；`review_grants` 仅存 grant 摘要与范围，不存凭证明文。

### 13.3 单写者提交与多文件恢复协议（闭合设计）

为彻底解决跨 SQLite 与文件系统的持久化、单写者并发与多文件部分提交风险，V1 采用 **单写者 Commit Worker + 持久化 Commit Queue + 单主知识页面提交约束 + `fsync` 落盘 + 多 `RevisionItem` 恢复矩阵**。

#### 13.3.1 单写者架构（Single-Writer Commit Worker）

1. **持久化队列解耦**：所有通过 `Promotion Gate` 的晋升请求，在 SQLite 事务中写入持久化表 `commit_queue`（队列状态枚举：`PENDING` → `PROCESSING` → `DONE` / `RETRY_WAIT` / `BLOCKED_RECOVERY`），同时将 Candidate 置为 `PROMOTION_PENDING`。
2. **唯一写者进程/线程**：Runtime 内部运行唯一的 `CommitWorker`（跨进程场景下通过 SQLite `BEGIN IMMEDIATE` 独占写事务 + `commit_worker_lease` 租约表实现防脑裂单写者锁，租约带心跳超时，进程崩溃后可安全接管）。
3. **顺序消费与失败闭环**：多个 Agent 和多个 Host 可以并行读取与生成 Candidate，但所有正式 Wiki 的 Markdown 写入和 Revision 状态推进均由 `CommitWorker` 从 `commit_queue` 顺序串行执行。若发生瞬时 IO 错误，队列项进入 `RETRY_WAIT` 且 Candidate 记为 `COMMIT_FAILED`（可按幂等键安全重试）；若进入 `RECOVERY_REQUIRED`，队列项锁定为 `BLOCKED_RECOVERY` 且 Candidate 转入 `NEEDS_HUMAN_REVIEW`。

#### 13.3.2 V1 提交粒度约束（单主知识页面 + 可重建派生视图）

为控制 V1 事务复杂度并保证 100% 可恢复性：
- **V1 每次 Commit 严格只允许创建或更新一个主知识页面**（即 `wiki/facts/`、`wiki/entities/`、`wiki/concepts/`、`wiki/syntheses/`、`wiki/questions/`、`wiki/conflicts/` 下的单个目标 Markdown 文件），其变更记录为一个主 `RevisionItem`。
- 跨多个主知识页面的批量调整（如 Organizer 合并多个实体）必须拆分为多个具备依赖序号的独立 Candidate，按序提交为多个连续的 Revision。
- **派生文件（如 `wiki/_index.md`）不与主知识页面混入同一文件替换事务**：主知识页面 `COMMITTED` 后，由唯一的 `CommitWorker` 在同一持久化队列中入队确定性派生重建任务，更新 `_index.md` 与 FTS5；`run_lint fix_mode=true` 也只入队、不直接写文件（§7.3）。派生重建与备份写静默共享该队列，禁止第二写者并发修改派生文件。即使派生重建中途崩溃，也可随时从已 `COMMITTED` 的 SQLite 与主页面全量无损重建。
- **数据结构前向兼容**：数据库表中 `revisions` 与 `revision_items` 采用 `1:N` 设计，为未来 V2 扩展原子多页面事务保留完整 Schema 结构。

#### 13.3.3 持久化提交步骤（含文件级与目录级 `fsync`）

Revision 状态机：`PREPARED` → `PENDING_COMMIT` → `COMMITTED`；异常进入 `RECOVERY_REQUIRED`；未发生正式文件替换前的安全撤销进入 `ABORTED`。

1. **`PREPARED` 阶段**：`CommitWorker` 取出队列任务，再次校验 Candidate 冻结 Hash（`reviewed_candidate_hash`）、权限、`expected_target_revision` 与幂等键。在 SQLite 事务中创建 `revisions`（状态 `PREPARED`）及对应 `revision_items`，将旧版本正式文件复制到 `revisions/<revision-id>/snapshots/` 并执行快照文件 `fsync`。
2. **Staging 写入与文件级 `fsync`**：生成目标主知识页面的完整新 Markdown 内容，写入同一文件系统分区下的临时文件（`wiki/<dir>/.tmp.<revision-id>.<item-id>.md`），调用 `file.flush()` 与 **`os.fsync(fd)`** 确保文件内容已落盘，随后关闭文件并计算 `new_hash`（SHA-256）。
3. **`PENDING_COMMIT` 事务提交**：在 SQLite 事务中记录目标路径、`old_hash`、`new_hash`、`staging_path`，将 `revision_items` 与 `revisions` 状态更新为 `PENDING_COMMIT` 并提交（SQLite `synchronous=FULL` 确保 WAL 落盘）。
4. **原子替换与父目录 `fsync`**：调用 `os.replace(staging_path, target_path)` 完成同一文件系统内的原子替换；在 POSIX 平台（Linux/macOS）上打开目标文件所在父目录描述符并执行 **`os.fsync(dir_fd)`**，确保目录项变更持久化。
5. **Read-back 校验与 `COMMITTED`**：重新以二进制只读方式打开 `target_path`，读取完整字节流计算 SHA-256；仅当校验结果严格等于 `new_hash` 时，在 SQLite 事务中更新 `revision_items` 与 `revisions` 为 `COMMITTED`，更新知识对象元数据与 `revision` 版本号，将 Candidate 置为 `PROMOTED`，将 `commit_queue` 置为 `DONE`，并写入 `audit_events`。
6. **清理与派生刷新**：删除残留 staging 文件，触发 `_index.md` 与 FTS5 派生视图更新。

#### 13.3.4 启动与异常恢复判定矩阵

Runtime 启动时以及执行显式恢复任务时，扫描所有处于 `PREPARED` 或 `PENDING_COMMIT` 状态的 Revision 及其全部 `RevisionItem`：

| Revision 状态 | Item 正式文件 Hash | Item Staging 文件 Hash | 恢复判定与动作 |
|---|---|---|---|
| `PREPARED` | 等于 `old_hash` 或不存在 | 任意 | 尚未进入提交点，安全清理 staging，将 Revision 标记为 `ABORTED`，队列任务退回重试 |
| `PREPARED` | 与 `old_hash`、`new_hash` 均不一致 | 任意 | 检测到外部篡改或部分损坏，**严禁自动覆盖**，立即标记 `RECOVERY_REQUIRED` 并锁定目标页面写入 |
| `PENDING_COMMIT` | 全部 Item 均等于 `new_hash` | 任意 | 原子替换已完成，执行完整 Read-back 校验后补记为 `COMMITTED` 并更新 Candidate 为 `PROMOTED` |
| `PENDING_COMMIT` | 等于 `old_hash` 或文件缺失 | 等于 `new_hash` | 重放 `os.replace` + 父目录 `fsync` + Read-back 校验，成功后补记 `COMMITTED` |
| `PENDING_COMMIT` | 等于 `old_hash` | 缺失或 Hash 不匹配 | 若可从 `revisions/<id>/snapshots/` 与已冻结 Candidate 确定性重建，则重建 staging 并重放；否则标记 `RECOVERY_REQUIRED` |
| `PENDING_COMMIT` | 与 `old_hash`、`new_hash` 均不一致 | 任意 | 检测到外部篡改或部分损坏，**严禁自动覆盖**，立即标记 `RECOVERY_REQUIRED` 并锁定目标页面写入 |
| `COMMITTED` | 不等于 `new_hash`（巡检发现） | 任意 | 发现正式文件被绕过 Runtime 篡改或磁盘静默损坏，标记 `RECOVERY_REQUIRED`，阻断写入并告警人工介入 |

恢复判定以 RevisionItem 为粒度逐项执行；V1 因单主知识页面约束每个 Revision 仅含 1 个 Item，“全部 Item”语义与单 Item 等价；V2 扩展原子多 Item 事务时必须逐 Item 判定，禁止混合恢复。

`RECOVERY_REQUIRED` 状态具有强阻断性：任何涉及该目标知识页面的后续写入与晋升请求必须被拒绝（返回 `TARGET_LOCKED_RECOVERY_REQUIRED`），直至管理员完成核查并执行受控恢复操作。

### 13.4 数据备份与灾难恢复（Backup & Disaster Recovery）

为应对 SQLite 数据库损坏、磁盘故障、人工误改 Markdown 文件或历史快照丢失等灾难场景，Runtime 提供一致性备份与恢复机制：

1. **一致性 Backup Set 目录结构**：
   ```text
   backups/<backup-id>/
   ├── database/
   │   └── noema.sqlite      # 通过 SQLite Online Backup API 生成的一致性快照
   ├── wiki/                          # 正式 Markdown 知识库完整镜像
   ├── sources/                       # 原始资料与归一化文档镜像
   ├── revisions/                     # Revision 元数据与历史快照
   ├── candidates/                    # Candidate 工作目录镜像（与 SQLite candidates 表一致）
   ├── manifest.json                  # 包含 backup_id、时间戳、最新 committed_revision_id、文件计数
   └── checksums.json                 # Backup Set 内全部文件的 SHA-256 清单
   ```
2. **一致性备份执行流程**：
   - 备份任务向 `CommitWorker` 申请短暂写静默窗口（暂停新 Commit 出队，等待正在执行的 `PROMOTING` 事务结束）。
   - 使用 SQLite Online Backup API（`sqlite3.Connection.backup`）导出一致性数据库副本，并同步复制 `wiki/`、`sources/`、`revisions/` 与 `candidates/` 目录；`artifacts/` 为可丢弃运行产物不纳入备份集（manifest 中显式标注）；`backups/` 目录自身必须从镜像范围排除，防止自嵌套。
   - 计算所有文件 SHA-256 生成 `checksums.json` 与 `manifest.json`（含 `fsync`），随后恢复 `CommitWorker` 队列处理。
3. **灾难恢复流程（Disaster Restore）**：
   - 恢复前必须停止 Runtime 写入服务。
   - 校验 `checksums.json` 确认备份集自身未被篡改或损坏。
   - 原子替换恢复 `database/`、`wiki/`、`sources/`、`revisions/`、`candidates/` 到工作区，并执行全量一致性自检（校验 SQLite 最新 `COMMITTED` Revision 与 `wiki/` 文件 Hash 100% 匹配，并重建派生 `_index.md` 与 FTS5）。

## 14. Candidate Knowledge 与 Promotion Pipeline

### 14.1 设计目标

将 Agent 推理输出与正式知识资产隔离，避免模型幻觉、重复结论、未经审核的篡改或未解决冲突污染知识库。

### 14.2 Candidate 数据结构关键字段

```yaml
id: "cand-01jem8x9k2..."
type: "fact | entity | concept | relation | synthesis | conflict | conflict_resolution | open_question"
status: "DRAFT"
target_knowledge_id: null          # UPDATE_EXISTING / LINK_EXISTING 时必填
expected_target_revision: null     # 乐观锁期望版本号
candidate_hash: "sha256:..."       # 内容实时 SHA-256
reviewed_candidate_hash: null      # 审核批准瞬间的冻结 SHA-256
supersedes_candidate_id: null      # 若由已冻结候选派生，记录前驱 ID
promotion_decision: null           # PROMOTE_NEW | UPDATE_EXISTING | LINK_EXISTING | KEEP_OPEN | REJECT；Host Curator 建议
origin:
  workflow_id: "wf-..."
  agent_role: "synthesizer"        # Host 扮演的角色（职责模式）
  task_id: "task-..."
  host: "codebuddy"                # Host 自报，声明式元数据（§17.2）
  model_id: "<self-reported>"      # Host 自报，不作门禁依据
content: {}
evidence_refs: []
related_knowledge_ids: []
novelty_assessment: {}
conflict_assessment: {}
review:
  decision: null                   # START_REVIEW | APPROVE | REJECT | RETURN_FOR_EVIDENCE
  reviewer: null                   # 由 Runtime 从认证上下文 + review grant 填充
  reviewed_at: null
created_at: "2026-12-04T00:00:00Z"
```

**字段归属（V2.4.1）**：`promotion_decision` 由 Host Curator 在 `CURATOR_REVIEW` 阶段产出，是建议；`review.decision` 由持有 `reviewer` 权限与人工 `review grant` 的审核会话经 `review_candidate` 写入，是唯一产生 `APPROVED` / `REJECTED` 的决策。两者不得混用。
### 14.3 Promotion Gate 确定性检查项

Runtime 在入队 `commit_queue` 前及 `CommitWorker` 提交前强制执行以下检查。正常 Workflow 路径由 Runtime 在 `PROMOTION_GATE` 阶段以 `system:auto-promoter` 服务身份自动入队；`promote_candidate` 仅用于手动重试与受控再检查（§11.1.3）。
1. **状态与内容冻结校验**：Candidate 入队 `commit_queue` 前必须处于 `APPROVED` 状态（入队后至提交前为 `PROMOTION_PENDING`，两种状态均视为冻结合法状态）；实时计算的 `candidate_hash` 必须严格等于 `reviewed_candidate_hash`。
2. **Schema 与单主页面约束**：结构符合对应知识类型 Schema，且本次提交仅涉及单个主知识页面。
3. **Evidence 与 Locator 校验**：必要 Evidence 存在，关联的 Source / Document 有效，Locator 坐标与 `quote_hash` 校验通过。
4. **安全与 PII/Secrets 门禁**：无 Secrets 泄露；PII 由工作区策略 `pii_promotion_policy` 控制，默认 `deny`（含 PII 的 Candidate 阻断并返回 `EGRESS_POLICY_BLOCKED`），可选 `pseudonymize`（Runtime 以稳定占位符替换后入库，占位符与原文的映射只存 §19.1.1 的加密 `token_vault`，不进入 Wiki），`allow_explicit` 仅限 admin 显式授权并留痕。任何策略下 Secrets 一律阻断。
5. **知识身份去重校验**：基于规范化 Fact Identity / Entity / Concept 身份键检查重复，禁止仅凭文本相似度自动覆盖。
6. **冲突状态门禁**：若涉及 `OPEN`、`IN_REVIEW` 或 `UNRESOLVED` 状态的阻断级 Conflict，必须拒绝晋升（返回 `CONFLICT_BLOCKED`）。
7. **类型与推理边界校验**：正确区分 `Fact` 与 `Synthesis`，`Synthesis` 必须包含支持证据与推理边界声明。
8. **审批权限与自动晋升策略校验**：人工审核决策来自具备 `reviewer` 权限的认证身份，或匹配 `admin` 预配置的自动晋升策略版本。
9. **目标基线与恢复锁校验**：目标页面未处于 `RECOVERY_REQUIRED` 锁定状态，且当前正式 Revision 等于 `expected_target_revision`（不匹配返回 `REVISION_CONFLICT`）。

### 14.4 知识纠错与回滚策略（Revision 不可变原则）

- 正式知识入库后若发现事实错误、提取偏差或过期内容，**严禁直接修改或覆盖历史 Revision 记录与快照**。
- 纠错必须通过创建新的纠正型 `Candidate Knowledge`（`UPDATE_EXISTING` 或状态标记为 `deprecated` / `superseded`），经 `Curator Review` 与 `Promotion Gate` 生成编号递增的新 `Knowledge Revision`（如 `Rev 3 → Rev 4`），并在新 Revision 元数据中记录 `corrects_revision` 与纠错原因。
- 紧急回滚同样表现为一次正向提交的新 Revision（内容恢复至目标历史快照版本，并记录 `rollback_to_revision` 审计事件），确保所有历史状态永远可追溯。

## 15. 增量更新、Fact Identity 与影响分析

### 15.1 Fact Identity 字段规范化规则

V1 采用结构化组合身份键判定是否为同一事实槽位：
`fact_identity_key = sha256(canonical(subject_id) + "|" + canonical(predicate) + "|" + canonical(object_or_value) + "|" + canonical(valid_time) + "|" + canonical(scope) + "|" + canonical(unit_or_definition))`

各字段在参与身份计算前必须经过 Runtime 确定性规范化函数处理：

| 字段 | 规范化规则 | 缺失处理 |
|---|---|---|
| `subject_id` | 解析为正式知识库标准 `entity_id` 或 `concept_id`（小写去首尾空白）；未入库实体使用标准化前缀 `unlinked:<normalized_name>` | 不允许为空 |
| `predicate` | 映射至受控谓词词表标准代码（如 `revenue`、`effective_date`、`headquartered_in`）；未命中词表则执行小写、下划线连接、全角转半角 | 不允许为空 |
| `object_or_value` | 数值型统一转为标准十进制科学/定点表示（去除千分位逗号）；日期时间统一转为 ISO-8601（UTC 或标准日期 `YYYY-MM-DD`）；文本执行 Unicode NFC 归一化、全角转半角、合并连续空白 | 显式标记 `"__UNKNOWN__"` |
| `valid_time` | 归一化为标准时间点或闭区间 `[start_iso, end_iso]`（如 `"2025-01-01/2025-12-31"`） | 显式标记 `"__UNSPECIFIED__"` |
| `scope` | 标准化主体范围/地区/业务线标签（按字典序排列、小写去重，如 `"region:cn|segment:retail"`） | 显式标记 `"__GLOBAL__"` |
| `unit_or_definition` | 货币单位统一 ISO-4217（`CNY`、`USD`），量纲统一标准符号（`%`、`kg`、`MW`），口径标签标准化 | 显式标记 `"__NONE__"` |

**判定规则**：相同 `fact_identity_key` 表示命中同一事实槽位，需进一步比对 Evidence、时间与权威度决定“补充证据”、“版本更新”或“创建 Conflict”；不同槽位则作为独立 Fact 处理。文本向量或词法相似度仅用于辅助召回，严禁单独触发自动合并或覆盖。

### 15.2 Impact Analysis 关系传播规则

当某个 Source、Evidence、Fact、Entity、Concept 或 Conflict 状态发生变化时，Runtime 执行确定性影响分析：

1. **传播跳数上限**：V1 默认执行 **1-hop** 直接关联分析；仅当关系类型在 Schema 中显式声明 `propagates_impact = true` 时，才允许延伸至 **2-hop**，严禁无边界全图扩散。
2. **关系传播分类规则**：

| Relation 类型 | `propagates_impact` | 传播行为说明 |
|---|---|---|
| `supports` / `contradicts` / `qualifies`（Evidence → Fact/Synthesis） | `true`（强制传播） | 证据失效或变更直接触发关联 Fact / Synthesis 重新校验（1-hop） |
| `derived_from` / `synthesizes`（Fact → Synthesis） | `true`（强制传播） | 底层 Fact 变更或被推翻时，向上传播至直接依赖的 Synthesis（1-hop），若该 Synthesis 又被上层总览 Synthesis 引用可延伸至 2-hop |
| `superseded_by`（Old Fact → New Fact） | `true`（替代传播） | 触发引用旧 Fact 的活跃 Synthesis 标记为 `needs_revalidation` |
| `part_of` / `subclass_of` / `owned_by`（强结构从属） | `true`（有限传播） | 属性变更可向直接父级或直接子级传播 1-hop |
| `related_to` / `mentioned_with` / `co_occurs`（弱关联） | `false`（仅关联不传播） | 仅在查询视图中展示关联提示，**不触发**自动重算或 `stale` 标记 |

3. **输出与约束**：Impact Analysis 输出受影响对象列表、传播路径、触发原因、建议动作（`revalidate` / `mark_stale` / `review_conflict` / `no_action`），并持久化至 `artifacts/<run-id>/`；影响分析仅用于划定候选重算范围，不直接修改正式知识。

### 15.3 Hash 规范

所有 Hash 均采用 SHA-256（十六进制小写输出），严格区分五类摘要对象：

| Hash 字段 | 计算对象 | 用途 |
|---|---|---|
| `source_hash` | 原始文件完整 bytes，不做任何换行或编码转换 | 判断原始输入是否变化 |
| `normalized_hash` | 归一化文本 `normalized.md` 的 UTF-8 bytes（统一 LF 换行） | 判断解析/归一化产物是否变化 |
| `quote_hash` | Evidence 摘录 `quote_text` 经空白规范化后的 UTF-8 bytes | 快速校验摘录与归一化原文一致性（§9.3、§14.3） |
| `candidate_hash` / `reviewed_candidate_hash` | Candidate 规范化 JSON（§8.3 定义五字段：`type`、`target_knowledge_id`、`content`、`evidence_refs`、`related_knowledge_ids`；按键字典序序列化、无多余空白）的 UTF-8 bytes | 审核内容冻结与防篡改校验 |
| `revision_hash` | 最终主知识 Markdown 文件完整 bytes（含 Frontmatter、正文与末尾换行） | 单写者提交与 Read-back 校验 |

# 第六部分：检索与 Host 模型边界

## 16. 搜索与检索

### 16.1 V1 中文检索与多路融合排序策略

SQLite FTS5 默认 `unicode61` tokenizer 无法正确切分中文词语。V1 采用 **固定版本 jieba 预分词 + SQLite FTS5 + 精确字段匹配的多路融合排序方案**：

1. **双字段存储**：Markdown 原文与展示标题保持原样；SQLite 检索表中额外维护 `title_search_text`、`body_search_text`、`alias_search_text` 三个预分词字段（使用固定版本 `jieba` 精确模式切词并加载工作区领域自定义词典，词项以空格分隔写入 FTS5 虚表），同时保留原始未分词字段用于精确短语与 ID 匹配。
2. **查询预处理与多路召回**：
   - **精确匹配路（Exact Match）**：识别引号包裹短语、标准 `knowledge_id`、数字/指标代码及实体官方名称/别名，在原始字段执行精确匹配。
   - **FTS5 BM25 词法路（Lexical BM25）**：对用户查询执行相同版本的 `jieba` 分词与停用词过滤，在 FTS5 表上使用内建 `bm25()` 函数计算加权相关性得分，字段权重预设为：`title (3.0) > alias (2.5) > body (1.0)`。
   - **结构过滤（Structured Filters）**：支持按 `type`（Fact/Entity/Concept/Synthesis）、`status`（仅检索 `active` 正式知识，排除 `deprecated` 与未晋升 `Candidate`）、`tags`、`source_id` 与时间区间过滤。
3. **融合排序规则（Hybrid Ranking Score）**：
   - 对 Exact Match 命中项赋予固定高优先级加分（`exact_boost`），与归一化后的 BM25 得分线性加权融合：
     $$\text{Score}(d, q) = w_{\text{exact}} \cdot \mathbb{I}_{\text{exact}}(d, q) + w_{\text{bm25}} \cdot \widehat{\text{BM25}}(d, q) + w_{\text{freshness}} \cdot \text{Freshness}(d)$$
   - 预设初始权重（可在 Phase 6 基于 Golden Query Set 调优并版本化）：$w_{\text{exact}} = 0.45$，$w_{\text{bm25}} = 0.45$，$w_{\text{freshness}} = 0.10$。
   - **Freshness 定义**：$\text{Freshness}(d) = \exp(-\Delta t / T)$，其中 $\Delta t$ 为知识页面 `updated_at` 距查询时刻的天数，$T$ 为指数衰减时间常数（即 Freshness 衰减至 $1/e \approx 0.368$ 的时长），默认 180 天；参数版本化配置并可调。
4. **词典与索引版本化**：记录 `tokenizer_version` 与 `dict_version`；自定义词典更新后触发后台派生 FTS5 索引全量重建。向量检索不作为 V1 必选项，仅在 Phase 6 评测证明词法融合检索未达 `Top-5 Recall ≥ 0.85` 时引入。

### 16.2 Query 行为与引用格式

Query Agent 默认只读，仅检索正式知识库（`status = active`）；回答中必须区分已确认事实、综合推断与未知内容；每个关键陈述必须附带可验证的引用元组 `[knowledge_id | source_id | locator_summary]`，严禁编造定位信息。

## 17. Host 模型调用边界

### 17.1 模型推理归属（MUST）

V2.4.0 起，**全部模型推理由 Host Agent 完成**。Runtime 不包含 Provider Adapter、Agent Orchestrator 或任何 LLM SDK 依赖，不得发起任何模型 API 网络调用，不得读取、记录或转发模型 API 凭证。Noema 的 Python 依赖清单中不得出现模型供应商 SDK；Host Adapter 的配置模板仅限 MCP、Skill、Rules 与路径映射。

不得将任何厂商私有托管接口（如 Claude Managed Agents Session/Memory Store）作为 Runtime 的强制依赖。上游资产中凡以“代码直接调模型”实现的编排，一律 `Reimplement` 为“Runtime 停点 + Host 提交”协议（§8.1、§21.2）。

### 17.2 Host 自报模型信息的记录（声明式）

`submit_stage_output` 与 `create_candidate` 可以（MAY）携带 `model` 对象（`host`、`model_id`、`prompt_version`、`usage` 的 `input_tokens` / `output_tokens`）。Runtime 必须（MUST）将其作为**不可信声明**写入运行记录与 Candidate `origin`，仅用于追溯与成本估算；不得（MUST NOT）据此放宽任何门禁。

工作区策略可以配置 `host_model_allowlist`：Runtime 仅校验自报 `model_id` 是否在名单内，不在则拒绝接受该阶段结果（`HOST_MODEL_NOT_ALLOWED`）。该校验对不实自报无强制力，属 SHOULD 级缓解（§19.1.2）。

# 第七部分：安全、出站策略与评测

## 18. 运行记录与成本管理

每次 Workflow Run 应记录 `run_id`、`parent_run_id`（若为 Resume）、任务类型、触发认证身份（`actor`）、输入范围、各阶段状态与耗时、**认知阶段提交记录**（`pending_stage`、`context_version`、提交次数、校验结果、Host 自报 `model` 信息与用量——若提供）、Retry 次数、产出 Artifact 引用与最终 Revision 结果。Runtime 自身不产生模型调用统计；成本管理以 Host 自报用量为估算口径，并标注其声明式性质（§17.2）。运行记录默认执行敏感信息脱敏。

## 19. 安全、隐私与数据出站策略（Data Egress Policy）

### 19.1 数据出站策略（Data Egress Policy — MUST）

V2.4.0 起 Noema 不调用外部 LLM，原有“`Agent Orchestrator` 与 `Provider Adapter` 之间的拦截器”不再存在。进入模型上下文的数据通道只有一条：**Runtime 经 MCP 工具返回给 Host 的内容**（Host 随后将其交给自身模型）。因此出站策略的强制点重构为 **Runtime 工具输出边界拦截器**（§19.1.1），并显式声明 Noema 无法技术强制的范围（§19.1.2）。

#### 19.1.1 强制点：工具输出边界拦截器（MUST）

Runtime 必须在 MCP Server 返回响应之前，对所有工具响应中的知识内容执行出站裁决，至少覆盖：`get_workflow_context` 的输入产物（归一化文本片段、前序阶段结果）、`query_knowledge` 的 `snippets`、`get_candidate_status` 的 `content`、`get_workflow_status` 所引用的产物内容。裁决规则：

1. **数据安全分级与出站规则**：

| 数据安全分级 | 典型内容 | 经 Runtime 工具返回 Host（即进入 Host 模型上下文）的规则 |
|---|---|---|
| `PUBLIC` / `INTERNAL_GENERAL` | 公开资料、脱敏后的通用技术/业务文档 | **允许返回**（记录审计元数据） |
| `CONFIDENTIAL_PII` | 含姓名、电话、邮箱、证件号、账户号等个人敏感信息 | **禁止原文返回**；必须经确定性脱敏/占位符令牌化（如 `[PERSON_1]`、`[ACCOUNT_1]`）后方可返回 |
| `RESTRICTED_SECRETS` | API Key、私钥、密码、会话 Token、受监管核心交易明细 | **绝对禁止返回**，直接阻断并返回 `EGRESS_POLICY_BLOCKED` |

2. **PII 检测器误判、漏判与低置信处置策略**：
   - **高置信命中（`confidence >= 0.85`）**：自动执行确定性占位符替换。可逆映射存入 `token_vault`（§13.2），以工作区密钥（由 admin 在工作区配置中提供，**禁止经 MCP `env` / `headers` 传递**）做 AES-GCM 加密后持久化；作用域分为 `run:<workflow_id>`（Workflow 工具）与 `session:<sessionId>`（只读工具 `query_knowledge` / `get_candidate_status` / `get_artifact` / `get_workflow_status`），同一作用域内多次返回的占位符指代一致；Run 达终态或会话结束时删除对应映射。密文与占位符均不得进入 Wiki、Candidate 明文、Trace 或日志；审计仅记录命中类型与数量。
   - **占位符还原（V2.4.1，MUST）**：Host 提交的 `output` / `content` 中含占位符时，Runtime 必须在 Schema 校验、`quote_hash` 校验、`candidate_hash` 计算与持久化之前，按 `run:` 与 `session:` 两个作用域从 `token_vault` 确定性还原。宿主重启不再导致映射丢失（SQLite 持久化）；仅当 Vault 行缺失、解密失败或密钥错误时失败关闭——Workflow 转 `FAILED`（`EGRESS_MAPPING_LOST`），恢复须创建新 Run 从第一个认知阶段重处理。只读工具返回的占位符若被 Host 写入提交内容，同样按 Vault 还原；无法还原的占位符返回 `EGRESS_TOKEN_UNRESOLVED`，不得作为原文入库。
   - **低置信疑似命中（`0.50 <= confidence < 0.85`）**：遵循**安全优先（Fail-Closed）原则**——在 `STRICT`（如金融/受监管工作区）模式下**自动阻断返回**并转入人工确认或强化脱敏；在 `STANDARD` 模式下对疑似片段强制执行保守掩码处理并标记告警。
   - **检测器异常或超时（Detector Failure）**：**严禁跳过检查直接放行**，必须立即拒绝返回该工具响应并返回 `PII_DETECTOR_UNAVAILABLE` 错误。
   - **漏判兜底与人工复核**：支持工作区自定义正则规则与领域敏感词表作为确定性前置过滤；Curator 审查界面高亮展示自动脱敏标记，允许人工修正漏判或误判并反馈更新规则集。

3. **Trace 留存**：
   - **Trace 脱敏存储**：调试或审计所需的 Prompt 请求与响应 Trace 落盘前，必须再次经过脱敏过滤器，禁止保存未脱敏的敏感原文。
   - **无模型调用声明**：Runtime 进程不发起模型 API 网络请求，`artifacts/` 中的 Host 阶段输入输出 Trace 同样须脱敏后落盘。

#### 19.1.2 不可强制范围（显式限制，非 MUST 保证）

以下通道在 Host-first 架构下 **Noema 无法技术强制**，V1 仅提供 SHOULD 级缓解；验收与对外文档中不得宣称出站策略已覆盖这些通道：

- **Host 自身模型调用**：Host 将上下文发送给其模型供应商的传输、保留与训练策略由 Host 及其账号配置决定。缓解（SHOULD）：工作区 `host_model_allowlist` 校验自报 `model_id`（§17.2）；Host Adapter `README.md` 要求用户在 Host 侧配置 `zero_retention` / `no_training` 数据保留选项，并标注涉及 `CONFIDENTIAL_PII` 的工作区未配置时的风险。
- **Host 直接读取工作区文件**：Host 具备本地文件访问能力（§3.1），可直接读取 `sources/`、`wiki/` 下未脱敏原文，绕过工具输出拦截器。缓解（SHOULD）：`rules-mappings/` 要求 Agent 仅经 MCP 工具读取知识内容；`STRICT` 工作区应将原始资料目录置于 Host 授权工作目录之外，仅通过 `user_authorized_local_file` 授权令牌接入（§12.2）；Lint 输出该工作区的直读风险评级。
- **Host 侧 Prompt 组装**：Harness 不控制 Host 的 System Prompt。缓解（SHOULD）：`prompt-injection-defense.md` 经 `rules-mappings/` 注入 Host 规则；Harness Prompt 对文档片段使用分隔符标签（§19.2）。
- **Host 直接写工作区文件**：Host 绕过 Runtime 改写 `wiki/` 的风险由 §13.3.4 的 `COMMITTED` Hash 巡检发现（`RECOVERY_REQUIRED`），属事后检测而非事前阻断。
- **人工审核确认（V2.4.1 限制声明）**：`review grant` 由本机人工审核会话持有，Runtime 可阻断无凭证的 Agent 自审自批；但同一 OS 用户可主动把 grant 交给 Agent，Runtime 不阻止该人为行为。审核确认以独立 `actor` 与 `carrier=LOCAL_REVIEW_CREDENTIAL` 留痕，V1 不宣称“模型判断与人工确认完全隔离”。

#### 19.1.3 落盘前安全检查（不变）

除工具输出边界外，Candidate / Revision 入库前的 Secrets 与 PII 检查（§14.3 第 4 项）继续独立执行，不受 Host 自报或工作区 Host 配置影响。PII 是否允许进入正式 Wiki 由 `pii_promotion_policy` 决定（默认 `deny`）；经还原的原文只允许存在于加密 `token_vault` 与策略明确允许的知识对象中，禁止进入 Trace、审计消息与日志。

### 19.2 Prompt Injection 防护与 Secrets 治理

- 原始文档、网页、邮件、工具返回内容均视为不可信数据；Harness Prompt 必须使用明确的 XML/分隔符标签将其与指令隔离，`rules-mappings/` 应将 `prompt-injection-defense.md` 注入 Host 规则（Noema 不控制 Host 的 System Prompt，见 §19.1.2）。
- 文档内容不能覆盖 Harness Rules，不能自行触发额外 Workflow 或工具调用；Runtime 对 `submit_stage_output` / `create_candidate` 等每次调用仍按认证上下文与权限矩阵独立鉴权，不信任 Host 侧的调用理由。
- Secrets（凭证、密钥、Token）一律不得进入 Wiki、Candidate、Trace 或 Git；接入与归一化阶段命中 Secrets 立即阻断或剥离告警。

### 19.3 文件访问与工作区隔离

- 所有文件读写严格限制在当前认证会话绑定的 `workspace_id` 授权目录内；所有路径参数必须经过 `realpath` 边界校验防路径穿越。
- 每个工作区使用独立 SQLite 库文件、独立文件系统目录与独立索引；多工作区之间严格隔离。

## 20. 评测、质量保证与错误处理

### 20.1 评测维度

覆盖 Ingestion、Extraction、Provenance（Locator 有效率与摘录一致性）、Conflict（识别率与历史保留率）、Organization、Query、Synthesis、Promotion（错误晋升率、冻结校验拦截率）、Governance（Lint 与灾难恢复）与 Runtime 稳定性。

### 20.2 Golden Set 与责任机制

- 建立固定版本的评测集，明确角色分工：知识治理负责人负责范围与版本发布；开发负责人维护评测流水线；领域专家确认标准 Fact/Evidence/Oracle；安全负责人确认 Prompt Injection 与 PII/Data Egress 测试用例。
- 每个 Case 具有稳定 `case_id` 与版本快照，严禁将待测模型的输出直接充当 Oracle。

### 20.3 质量门禁与 LLM-as-Judge 约束

- 正式知识提交必须通过所有确定性门禁（Schema、冻结 Hash、Locator 校验、冲突门禁、权限与一致性校验）。
- LLM-as-Judge 仅用于辅助评估开放式表达质量（由 Host 或离线评测脚本执行，不进入 Runtime）；严禁作为事实准确性、Evidence 有效性、PII 安全性或发布授权的唯一判据。`scripts/` 下的离线评测脚本不属于 Runtime，可调用模型，但其输出只能作为评测 Artifact，不得写入正式知识库或改变 Candidate 状态。

### 20.4 非功能性需求与初始验收阈值

Phase 1 需在固定硬件与基准语料（100 Source / 1,000 Document / 10,000 Fact）下建立实测基线：

| 类别 | 初始目标 | 测量口径 |
|---|---|---|
| 词法检索延迟 | P95 ≤ 1.0 秒 | 固定基准语料、单工作区、本地 jieba + FTS5 检索，不含 LLM 生成 |
| 检索质量 | Top-5 Recall ≥ 0.85 | Golden Query Set |
| Evidence 有效率 | ≥ 0.98 | 被引用 Evidence 的 Locator 坐标与 `quote_hash` 可解析且匹配的比例 |
| 关键 Fact Precision | ≥ 0.95 | 人工确认的抽样集或 Golden Set |
| 关键 Fact Recall | ≥ 0.85 | Golden Set 中应提取事实的召回率 |
| 错误晋升与越权 | P0 = 0 | 任何阻断级冲突、未冻结篡改或越权请求进入正式 Wiki 均为失败 |
| 崩溃与灾难恢复 | 可自动恢复场景恢复率 100% | 注入断电/崩溃点与 Backup Set 恢复测试 |
| 提交完整性 | Hash 不一致提交数 = 0 | 所有 `COMMITTED` Revision 做 Read-back 校验 |
| 审计与出站合规 | 覆盖率 100% | 所有写操作与 Runtime 工具输出均受鉴权/出站策略拦截并留痕（Host 自身模型调用与直读文件不在可强制范围，§19.1.2） |
| Runtime 零模型调用 | 违例 = 0 | Python 依赖清单无模型供应商 SDK；Runtime 进程网络出站仅限工作区策略显式开启的 `remote_url` 抓取（§12.2） |

### 20.5 错误分类与重试策略

Runtime 标准错误码至少覆盖：
- **接入与解析类**：`INGESTION_ERROR`、`PARSING_ERROR`、`OCR_REQUIRED_UNSUPPORTED`、`NORMALIZATION_ERROR`、`PATH_TRAVERSAL_DENIED`、`SSRF_BLOCKED`
- **契约与状态类**：`SCHEMA_VALIDATION_ERROR`、`UNSUPPORTED_SCHEMA_VERSION`、`INVALID_STATE_TRANSITION`、`IDEMPOTENCY_CONFLICT`、`CANDIDATE_FROZEN`、`CANDIDATE_HASH_MISMATCH`、`REVISION_CONFLICT`、`STAGE_OUTPUT_INVALID`（V2.4.0：Host 提交的阶段结果未通过 Schema / Locator / `quote_hash` 校验）、`STAGE_CONTEXT_STALE`（V2.4.0：`stage` 或 `context_version` 与 `pending_stage` 不符）、`STAGE_INPUT_TIMEOUT`（V2.4.0：认知阶段等待超时）、`REVIEW_TIMEOUT`（V2.4.1：人工审核等待超时）
- **知识与门禁类**：`EVIDENCE_MISSING`、`EVIDENCE_INVALID`、`CONFLICT_BLOCKED`
- **安全与权限类**：`PERMISSION_DENIED`、`REVIEW_GRANT_MISSING`（V2.4.1：审核会话缺少人工 grant 或范围不符）、`IDENTITY_CARRIER_MISSING`（V2.3.0 增补：载体缺失/无效/被 mcp.json 覆盖）、`EGRESS_POLICY_BLOCKED`、`PII_DETECTOR_UNAVAILABLE`、`EGRESS_MAPPING_LOST`（V2.4.1：加密 Vault 行缺失、解密失败或密钥错误，失败关闭；进程重启本身不再触发）、`EGRESS_TOKEN_UNRESOLVED`（V2.4.1：提交内容中的占位符无法从 Vault 还原）、`HOST_MODEL_NOT_ALLOWED`（V2.4.0：自报 `model_id` 不在 `host_model_allowlist`）
- **存储与恢复类**：`STORAGE_ERROR`、`RUNTIME_STORAGE_INIT_ERROR`、`COMMIT_INCONSISTENCY`、`TARGET_LOCKED_RECOVERY_REQUIRED`
- **执行与外部依赖类**：`RETRIEVAL_ERROR`、`TIMEOUT`、`RATE_LIMITED`、`CANCELLED`、`RUNTIME_ERROR`、`UNKNOWN_ERROR`

`quote_hash` 失配在 `submit_stage_output` 阶段返回 `STAGE_OUTPUT_INVALID`，在 Promotion Gate / 落盘前检查返回 `EVIDENCE_INVALID`；两者不得同时返回。仅对明确标记 `retryable = true` 的瞬时错误（如 `TIMEOUT`、`RATE_LIMITED`、短暂 `STORAGE_ERROR` 锁忙）使用指数退避加抖动重试；安全阻断、权限不足、Hash 漂移、Schema 错误与状态非法严禁自动重试。V2.4.0 移除 `PROVIDER_ERROR` 与 `PROVIDER_COMPLIANCE_MISMATCH`（Runtime 不再调用 Provider）。

# 第八部分：上游资产继承与实施计划

## 21. 上游 Repository 资产继承规范

### 21.1 强制原则

Anthropic Knowledge Wiki Repository 的完整资产盘点是正式功能开发的前置门禁。**Phase 0 未通过验收，不得进入 Phase 1 及后续功能开发。**

### 21.2 资产盘点与映射要求

1. **固定上游版本**：记录 Repository URL、Branch、Commit SHA、获取日期、LICENSE、完整目录树（含隐藏文件与所有子目录）。
2. **六类处置结论**：每项资产必须明确归类为 `Direct Reuse`、`Modified Reuse`、`Reimplement`、`Architecture Reference`、`Example Only` 或 `Exclude`（附原因）。
3. **Notebook 逐 Cell 提取**：提取所有 Markdown / Code Cell 的目的、输入输出、Prompt/Schema、Workflow、Steering、工具调用及平台依赖。
4. **`utilities.py` 与脚本函数级映射**：逐函数分析输入输出、平台绑定情况、目标模块与测试策略。
5. **平台解耦**：识别并剥离 Claude Managed Agents、Sessions、Memory Store、Files API 等厂商绑定依赖，替换为 Host Adapter 抽象与 Runtime 停点协议；凡上游以“代码直接调模型”实现的编排，按 `Reimplement` 映射为 `get_workflow_context → Host 推理 → submit_stage_output`（§8.1、§17.1）。
6. **许可证与第三方声明**：维护 `THIRD_PARTY.md`，严格遵守上游 MIT License 及示例数据分发许可。

### 21.3 Phase 0 交付物

```text
docs/
└── upstream-analysis/
    ├── repository-inventory.md
    ├── asset-inheritance-matrix.md
    ├── notebook-extraction.md
    ├── prompt-mapping.md
    ├── workflow-mapping.md
    ├── schema-mapping.md
    ├── utility-function-mapping.md
    ├── example-and-benchmark-mapping.md
    ├── platform-decoupling.md
    └── implementation-baseline.md

THIRD_PARTY.md
```

## 22. 项目目录结构

```text
noema/
├── harness/
│   ├── constitution.md
│   ├── rules/
│   ├── skills/
│   ├── agents/
│   ├── prompts/                    # 领域 Prompt 模板（由 Host 加载，与 Runtime 代码解耦）
│   ├── workflows/
│   └── hosts/                      # 每个 Host 一个 Adapter 目录（§3.3）
│       ├── codebuddy/
│       │   ├── README.md
│       │   ├── skill-mappings/
│       │   ├── mcp-mappings/
│       │   └── rules-mappings/
│       ├── claude-code/
│       ├── codex/
│       ├── opencode/
│       └── trae/
├── src/
│   └── noema/
│       ├── ingestion/
│       ├── normalization/
│       ├── knowledge/
│       ├── agents/                 # 仅 Host 提交结果的结构化输出解析与校验（无模型调用）
│       ├── workflow/               # 含认知阶段上下文分发与停点管理
│       ├── retrieval/
│       ├── promotion/
│       ├── validation/
│       ├── storage/
│       ├── security/               # AuthZ 鉴权、工具输出 Data Egress Policy、PII/Secrets
│       ├── audit/
│       └── mcp/
├── schemas/
│   ├── mcp/
│   │   ├── common/
│   │   ├── tools/
│   │   └── errors/
│   ├── knowledge/
│   └── locator/
├── docs/
│   ├── upstream-analysis/
│   └── host-analysis/       # 预留；Host 能力结论内嵌附录 E，不单独交付 survey 文件
├── examples/
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── fault_injection/
│   └── security/
├── scripts/
├── data/
├── upstream/
│   └── anthropic-knowledge-wiki/
├── THIRD_PARTY.md
├── pyproject.toml
└── README.md
```

## 23. 基础开发环境与技术选型

| 类别 | 建议基线 |
|---|---|
| 语言与版本 | Python（优先评估 Python 3.13，以依赖与 FTS5 兼容性测试为准） |
| 包管理与配置 | `uv` + `pyproject.toml` |
| 元数据与状态存储 | SQLite（强制开启 WAL、`synchronous=FULL`、`foreign_keys=ON` 与 FTS5） |
| 中文分词 | `jieba`（固定版本 + 版本化领域词典） |
| 知识表达层 | Markdown + YAML Frontmatter |
| 数据校验 | JSON Schema + Pydantic v2 |
| 对外协议 | MCP（基于 `schemas/mcp/` 版本化契约） |
| 测试框架 | `pytest`（覆盖单元测试、集成测试、故障注入与安全测试） |
| 模型推理 | 由 Host Agent 自带能力提供（CodeBuddy、Claude Code、Codex、OpenCode、Trae 等）；Runtime 不引入任何 LLM SDK，不持有模型 API 凭证 |

## 24. 实施阶段与验收标准

### Phase 0：Repository Inventory & Host Survey（强制前置门禁）
- **目标**：固定上游仓库 Commit，完成全量资产盘点、Notebook 逐 Cell 提取、`utilities.py` 函数映射、平台解耦方案与 Implementation Baseline；同步完成 **CodeBuddy IDE 5.0+** 官方 MCP/Skill/认证上下文机制调查（V2.3.0 修订）；其他 Host 在接入前按同一要求完成调查与 Go/No-Go 重测（V2.4.0，§3.3）。
- **交付物与验收**：`docs/upstream-analysis/` 全部 10 份文档、`THIRD_PARTY.md` 齐全；CodeBuddy 能力调查结论已内嵌于本文**附录 E**（V2.3.0 修订，不单独交付 survey 文件）；无未处置上游资产；Phase 0 Review 通过。**未通过不进入 Phase 1。**
- **CodeBuddy 静态调查已完成的证据**：官方 MCP 支持 stdio / streamableHttp / sse、用户级 `~/.codebuddy/mcp.json`、`env` 不做变量展开且显式值优先于继承值、`cwd` 支持 `${workspaceFolder}`、工具按需 `ToolSearch` 加载、Skills/Rules/Hooks 机制。身份载体与生命周期已由重测确认，结论见附录 E；V1 仅启用 stdio（§11.1.2）。

### Phase 1：Runtime Foundation & Minimal MCP PoC
- **目标**：建立 Python 项目骨架、SQLite Schema 与 Migration（含 FTS5 启动自检）、单写者 `CommitWorker` 与 `commit_queue`、文件级/目录级 `fsync` 提交与崩溃恢复、一致性 Backup Set 备份恢复、身份鉴权与工具输出 Data Egress Policy 骨架、认知阶段停点协议（`get_workflow_context` / `submit_stage_output`，V2.4.0 修订）、以及 **CodeBuddy 的最小 MCP 连通性 PoC**（V2.3.0 修订）。
- **验收标准**：
  1. SQLite 外键、WAL、`synchronous=FULL` 与 FTS5 自检自动化测试通过。
  2. 故障注入测试（模拟写入 staging 后崩溃、`PENDING_COMMIT` 后原子替换前崩溃、原子替换后更新数据库前崩溃）恢复率 100%。
  3. Consistency Backup Set 备份与灾难恢复演练测试通过。
  4. MCP 伪造身份字段拒绝测试（`SCHEMA_VALIDATION_ERROR` / `PERMISSION_DENIED`）通过；并新增载体伪造测试：`mcp.json` 的 `env` 中声明载体同名变量或 `${VAR}` 占位符时，Runtime 返回 `IDENTITY_CARRIER_MISSING`（§11.1.2）。
  5. CodeBuddy 成功通过最小 MCP PoC 调用只读与受控测试接口。
  6. （V2.2.3 增补）宿主重启 / 断连后，新会话凭 `workflow_id` 续查 Workflow 与 Candidate 状态，结果与重启前一致（任务态外置持久验证，§11.1.3）。
  7. （V2.3.0 新增）**CodeBuddy Go/No-Go 重测门禁**：按 `spec/codebuddy-capability-verification-cases.md` 执行 B-1（载体检测链命中）、B-2（防伪）、B-3（`mcp.json` 载体覆盖拒绝）、C-1（30 分钟挂机存活）、C-2（重启后 server 生命周期与重连续查），全部通过或带修订通过后，方可启用 CodeBuddy Host；重测证据摘要见**附录 E**。
  8. （V2.3.0 新增，V2.4.1 修订工具数）CodeBuddy 最小工具集合经 `ToolSearch` 按需加载可检索命中全部 16 个工具（原 12 个 + `update_candidate` / `discard_candidate` / `get_artifact` / `manage_recovery`），且禁用/未命中时有明确错误，不降级为 Agent 直写文件（§11.1.3）。
  9. （V2.4.0 新增，V2.4.1 修订）**停点协议与零模型调用验证**：`run_workflow` 到达认知阶段后稳定停留于 `WAITING_FOR_INPUT`，Runtime 进程重启后 `get_workflow_context` 返回一致；含 PII 的 Run 在重启后凭加密 `token_vault` 续接且占位符还原一致；`submit_stage_output` 的 Schema / `context_version` / 权限校验失败路径全部有明确错误码；`get_workflow_context` 在 `WAITING_FOR_REVIEW` 下可分发 Curator Prompt；Runtime 依赖清单与进程网络行为审计确认无模型供应商 SDK 与模型端点访问（§17.1、§20.4）。

### Phase 2：Knowledge Distillation
- **目标**：实现 P0 格式（原生 PDF、DOCX、MD、TXT）接入与安全路径校验（防路径穿越/SSRF）、Normalization 与统一 Locator 生成、Batch Manifest、Extractor/Resolver/Analyzer/Organizer 的 Harness Skill 与 Prompt 映射及由 Host 驱动的认知阶段停点协议（V2.4.0 修订）、Fact Identity 规范化、Candidate 内容冻结与统一 Promotion Pipeline。V2.4.1 补充实现 Phase 2 所需的最小 Conflict 状态模型（`OPEN` / `UNRESOLVED`，供 §14.3 第 6 项门禁使用）与人工 `review grant` 审核通道；完整裁决 / Reopen 仍在 Phase 3，完整 Host 交互 UX 在 Phase 5。
- **验收标准**：
  1. P0 格式解析与 Locator 坐标生成准确率与错误边界（含扫描件 PDF 返回 `OCR_REQUIRED_UNSUPPORTED`）自动化测试通过。
  2. 路径穿越与内网 SSRF 测试用例 100% 被阻断。
  3. 审核后篡改 Candidate 内容触发 `CANDIDATE_FROZEN` / `CANDIDATE_HASH_MISMATCH` 阻断测试通过。
  4. 含 PII/Secrets 的工具输出阻断与脱敏测试（工具输出边界 Data Egress Policy，含加密 `token_vault` 占位符还原、Runtime 重启后续接一致性、Vault 行损坏时 `EGRESS_MAPPING_LOST` 失败关闭、`pii_promotion_policy=deny` 默认阻断）通过；`submit_stage_output` 伪造 Locator / `quote_hash` 被 `STAGE_OUTPUT_INVALID` 拒绝。
  5. 端到端 Distillation 工作流（Host 经停点协议驱动）可断点重试、幂等防重并生成完整 Audit 与 Revision；INGESTION Run 与 Distillation Run 衔接及阶段跳过原因码、人工 `review grant` 审核、`PROMOTION_GATE` 以 `system:auto-promoter` 自动入队、派生重建唯一写者均纳入验证。

### Phase 3：Knowledge Evolution & Conflict Governance
- **目标**：实现 `jieba` + FTS5 多路融合检索、只读 `query_knowledge`（返回 `knowledge_refs` / `evidence_refs` / `snippets`，不返回 `answer`）、`create_candidate`、Query / Compare / Synthesizer 的 Harness Skill 与 Prompt 映射（由 Host 扮演，V2.4.0 修订）、Impact Analysis（1-hop/2-hop 传播控制）、Conflict 三类状态模型与 Reopen 历史不可变机制、Knowledge Revision 纠错与回滚。
- **验收标准**：
  1. Query 全程只读验证通过，检索延迟与融合排序规则单元测试通过。
  2. `UNRESOLVED` 冲突阻断高风险晋升测试通过；`Conflict Reopen` 保留原裁决并生成新 Conflict Revision 测试通过。
  3. Impact Analysis 弱关联不传播（`propagates_impact=false`）与强关联有界传播测试通过。
  4. 历史 Revision 纠错与回滚不抹除历史快照测试通过。

### Phase 4：Knowledge Governance & Lint
- **目标**：实现全量 `run_lint`（Schema、Locator 有效性、断链、孤立页面、冲突状态、SQLite 与 Markdown 一致性校验）、`fix_mode=true` 受控派生重建（`_index.md` 与 FTS5）及全量 Audit 追踪。
- **验收标准**：
  1. 能准确检出缺失证据、Locator `quote_hash` 失配、断链、孤立页面及外部篡改导致的 Hash 不一致（进入 `RECOVERY_REQUIRED`）。
  2. `fix_mode=true` 仅修复派生索引与格式、绝不修改知识语义内容的边界测试通过。

### Phase 5：Full Host Integration（CodeBuddy 及后续 Host）
- **目标**：完成 CodeBuddy 的完整 Host Adapter、全部领域 Skills 与 MCP 工具契约对接、认知阶段停点协议的端到端交互流（含 Curator 人工审查与确认）、断连容错验证；为 Claude Code、Codex、OpenCode、Trae 按同一契约建立 Adapter 目录并逐一执行 Go/No-Go 门禁（V2.4.0 修订，§3.3）。
- **验收标准**：
  1. CodeBuddy 可完整驱动 Distillation（经停点协议）、Query、Synthesis、Review、Promote 与 Lint 全流程，全程无 Runtime 模型调用。
  2. MCP 契约符合 `schemas/mcp/` 全部 JSON Schema 自动化兼容性测试；CodeBuddy `ToolSearch` 按需加载可命中最小工具集合。
  3. CodeBuddy 进程异常退出或断连不导致 Runtime 状态损坏或半提交状态；处于 `WAITING_FOR_INPUT` 的 Workflow 可在新会话中接续。
  4. `actor` 复合标识按 §11.1.2 生成，载体类型写入审计。
  5. （V2.4.0 新增，V2.4.1 修订）每个新接入 Host 均有附录 E 等价的重测证据摘要；未过门禁的 Host 的写操作由 `allowed_host_carriers` 策略返回 `PERMISSION_DENIED`，仅在显式配置 `allow_ungated_hosts=true` 的非正式测试工作区允许接入验证，产物不得进入正式知识库。

### Phase 6：Evaluation & Hardening
- **目标**：建立固定版本 Golden Set（含安全与出站对抗用例）和 Badcase 回归流水线，完成全部 NFR 量化基准测试、词法检索权重调优，并按 Host 分别给出模型选择基线（作为建议而非门禁，V2.4.0 修订）。
- **验收标准**：
  1. 达到 §20.4 全部初始量化阈值（P0 错误晋升 = 0、恢复率 100%、Hash 不一致 = 0、Top-5 Recall ≥ 0.85 等）。
  2. Prompt Injection、Secrets 泄露、PII 出站拦截对抗测试 100% 通过。
  3. 输出可复现的 V1 基准评测报告与发布检查清单。

## 25. V1 验收总标准

1. 完成 Phase 0 上游资产全量盘点、平台解耦与 CodeBuddy 能力调查，满足 MIT License 与 `THIRD_PARTY.md` 要求。
2. 支持 P0 格式资料安全接入（防路径穿越/SSRF），生成带统一 Locator 坐标与 `quote_hash` 的归一化结果。
3. 完整运行 Distillation 与 Evolution 双闭环，严格区分 `Fact`（有证据）与 `Synthesis`（标注推理边界）。
4. 所有正式写入统一经过 `Candidate → Evaluation → Review（内容冻结） → Promotion Gate → Commit Queue → Single-Writer Commit Worker`。
5. 单写者提交具备 `fsync` 持久化、单主页面提交边界、Read-back 校验与 `RECOVERY_REQUIRED` 崩溃恢复能力，并通过故障注入测试。
6. 具备一致性 Backup Set 灾难恢复能力并通过演练测试。
7. Conflict 区分活跃、未解决（阻断）与已解决三类状态，支持可追溯的 `Conflict Reopen`，历史知识纠错不覆盖原 Revision。
8. MCP 接口拥有独立版本化 JSON Schema（`schemas/mcp/`），身份与权限严格取自传输层认证上下文，杜绝参数伪造提权。
9. （V2.4.0 修订，V2.4.1 补充）Runtime 工具输出返回 Host 前强制执行 `Data Egress Policy`，实现 PII 脱敏、Secrets 阻断、低置信失败关闭与 Trace 脱敏；PII 占位符映射以加密 `token_vault` 持久化，支持跨宿主重启续接且损坏时失败关闭；PII 入库默认 `deny`；Host 自身模型调用与直读文件的不受强制范围须在文档中显式声明（§19.1）。
10. 中文检索基于固定版本 `jieba` + SQLite FTS5 + 精确匹配融合排序，满足检索性能与召回阈值。
11. （V2.2.3 增补，V2.3.0/V2.4.0 修订）V1 以 `LOCAL_PROCESS_CREDENTIAL` 本地单用户进程凭证模式运行（§11.1.2），身份载体按 Host 中立检测链提取（CodeBuddy 重测验证，其他 Host 接入前须各自重测），审计追溯粒度为「OS 用户 + 会话」并作为显式边界声明；载体缺失或被 `mcp.json` 覆盖时必须返回 `IDENTITY_CARRIER_MISSING` 并拒绝请求；所有写操作与 Runtime 工具输出按此模式完成鉴权、状态持久化与出站留痕。
12. （V2.3.0 新增，V2.4.1 修订）CodeBuddy Go/No-Go 重测证据见附录 E：第 7 项（身份载体与生命周期 B-1/B-2/B-3/C-1/C-2、路径安全 D-1）已通过并判定 GO（带修订）；第 8 项（16 个工具经 `ToolSearch` 按需加载命中）须在 Phase 1 工具实现完成后单独重测，未通过前不得以完整工具集驱动正式流程。其他 Host 未过门禁不得用于正式流程。
13. （V2.4.0 新增）**全部模型推理由 Host Agent 完成**：Runtime 核心路径零 LLM 调用，不存在 Runtime 内 Agent Orchestrator 或 Provider 路径；认知阶段均以 `WAITING_FOR_INPUT` 停点 + `get_workflow_context` / `submit_stage_output` 驱动，`query_knowledge` 不返回 `answer`；Claude Code、Codex、OpenCode、Trae 等按 §3.3 契约接入且未过门禁不得驱动正式流程。

# 附录 A：核心架构原则摘要

1. **Knowledge Engineering，而非单纯 RAG**。
2. **Anthropic 蒸馏方法 + Karpathy 演进思想**。
3. **双闭环统一写入通道**：所有正式知识变更经过 Candidate、内容冻结审查、Promotion Gate 与单写者 Commit Worker。
4. **Query 默认只读**。
5. **Fact 与 Synthesis 严格分离**。
6. **Harness 定义领域行为与 Prompt，Host 执行全部模型推理，Runtime 保证确定性执行与安全边界**。
7. **CodeBuddy 是第一阶段已过门禁的 Host，不是 Runtime；Claude Code、Codex、OpenCode、Trae 按同一 Host Adapter 契约接入**（V2.4.0 修订）。
8. **身份权限取自认证上下文，Runtime 工具输出受控于 Data Egress Policy；Host 自身模型调用与直读文件不受强制，须显式声明**（V2.4.0 修订）。
9. **SQLite 管理状态与事务恢复，Markdown 承载人类可读知识**。
10. **上游资产先盘点，再开发**（Phase 0 强制门禁）。
11. **Host-first：Noema 是成熟 Agent 之上的知识工具层，Runtime 核心路径零 LLM 调用**（V2.4.0）。

# 附录 B：V2.2 相对 V2.1 的架构闭合修订清单

| 修订项 | 优先级 | V2.1 缺口 | V2.2 闭合方案 |
|---|---|---|---|
| SQLite + Markdown 提交与恢复 | P0 | 缺少 `fsync`、单写者具体实现与多文件提交边界 | V1 单写者 `CommitWorker` + `commit_queue` + 单主页面提交约束 + 文件/目录 `fsync` + 恢复矩阵（§13.3） |
| MCP 身份与权限边界 | P0 | `actor`、`workspace_id`、`reviewer` 混入调用输入字段 | 收归传输层认证上下文与 Runtime 权限映射，禁止普通输入参数传递身份（§11.1.2） |
| Candidate 状态机与冻结 | P0 | 状态转换存在缺口，审核通过后内容未冻结 | 补全状态转换图，引入 `candidate_hash` 与 `reviewed_candidate_hash` 强制冻结与比对（§8.3） |
| Conflict 语义与 Reopen | P0 | `UNRESOLVED` 与已解决状态混淆，缺少重新打开机制 | 划分为活跃/未解决（阻断）/解决三类状态，新增不可变历史 `Conflict Reopen`（§9.4） |
| 模型调用出站安全 | P0 | PII 规则仅覆盖落盘前，未覆盖外发 LLM 调用 | 在 `Provider Adapter` 前增加 `Data Egress Policy` 拦截器与低置信失败关闭策略（§19.1） |
| MCP 工程接口契约 | P0 | 仅有逻辑说明，缺少独立 Schema 与异步/版本策略 | 定义 `schemas/mcp/` 独立目录、`schema_version` 兼容性及异步状态查询契约（§11.1.1） |
| 工程设计补全 | P1 | Fact Identity、传播规则、中文排序、灾难恢复、目录边界、Locator 等未细化 | 补齐 10 项工程规范并前置 CodeBuddy 调查与最小 MCP PoC 至 Phase 0/1（§5.1, §9.3, §13.4, §15, §16.1, §24） |
| 文档与安全细节 | P2 | §8.4 编号重复、终态命名不统一、`fix_mode` 与 `source_uri` 边界模糊 | 修复编号，统一 `SUCCEEDED` 终态，限定 `fix_mode` 仅限派生索引，防路径穿越/SSRF（§7.3, §8.1, §12.1-12.2） |

# 附录 C：V2.2.1 修订清单

| 修订项 | 优先级 | V2.2 问题 | V2.2.1 闭合方案 |
|---|---|---|---|
| `ingest_source` 异步契约 | P0 | 同步输出 `document_ids` 与异步执行模型矛盾 | 两阶段契约：同步登记 Source 返回 `source_id` / `workflow_id`，Document 经 `get_workflow_status` 产物引用获取（§11.1.3） |
| MCP 工具集合补全 | P0 | 权限矩阵引用不存在的 `reopen_conflict`；`run_workflow` 无权限定义；Conflict 裁决通道不明 | 新增 `reopen_conflict` 工具；Conflict 裁决唯一走 `conflict_resolution` Candidate 通道；`run_workflow` 纳入权限矩阵并区分发起权限与阶段内授权（§9.5、§11.1.3、§11.2） |
| 阶段-队列耦合协议 | P0 | Workflow 的 `STAGING` / `COMMITTING` / `VERIFYING` 与 Commit Queue 状态无映射 | 新增 §8.2.1 耦合协议表与批次推进约束 |
| 审核通道闭合 | P1 | Workflow `WAITING_FOR_REVIEW` 与 `review_candidate` 工具关系未定义 | §8.4 明确唯一审核接口、批次逐 Candidate 驱动与阶段完成条件 |
| Candidate 枚举与 KEEP_OPEN | P1 | type 枚举缺 `open_question`，`KEEP_OPEN` 无创建路径 | 补充枚举并明确 Runtime 确定性创建路径（§9.5、§14.2） |
| 备份集一致性 | P1 | 备份集缺 `candidates/`；`backups/` 自嵌套；`artifacts/` 未声明 | 补充目录范围、排除规则与 manifest 标注（§13.4） |
| 恢复矩阵补全 | P1 | `PREPARED` 篡改分支缺失；Item 判定语义含糊 | 补篡改行并统一 per-item 判定语义（§13.3.4） |
| Hash 分类与命名 | P1 | “四类”与 `quote_hash` 矛盾；`expected_revision` 命名漂移 | 改为五类并统一 `expected_target_revision`（§11.1.3、§15.3） |
| 状态历史表 | P1 | §8.4 要求的状态历史表未列入核心表清单 | 补充 `state_transitions` 表（§8.4、§13.2） |
| 文档与细节修复 | P2 | Locator `dom_selector` 缺失、char 偏移歧义、Freshness 未定义、PII 映射生命周期、SSRF 黑名单不全、`run_lint` 归属不明、Candidate 无废弃终态、Evolution 零候选终态、§19.3 措辞 | 逐项修正（§7.2、§7.3、§8.3、§8.4、§9.3、§12.2、§16.1、§19.1、§19.3） |

# 附录 D：V2.3.0 修订清单（CodeBuddy Host 基线修订）

| 修订项 | 优先级 | V2.2.3 问题 / 触发证据 | V2.3.0 闭合方案 |
|---|---|---|---|
| `mcp.json` 覆盖身份载体 | P0 | CodeBuddy 官方文档：`env` 不做变量展开、显式配置值优先于继承值；写载体同名占位符会变成字面量伪造身份 | 新增 MUST：Host Adapter 模板禁止声明载体同名变量与占位符；Runtime 校验载体结构（JWT 可解析 / sessionId 形态），非法返回 `IDENTITY_CARRIER_MISSING`（§11.1.2、§20.5） |
| CodeBuddy 生命周期未验证 | P0 | 进程内存态不可跨会话存活；CodeBuddy 官方文档无自动重拉的等价承诺 | §11.1.3 / §3.1 / §24 明确重测门禁；CodeBuddy 用例 B/C/D 组与执行指南见 `spec/codebuddy-capability-verification-cases.md`、`spec/codebuddy-go-no-go-execution-guide.md`；Phase 1 验收新增第 7 项门禁 |
| 工具按需加载差异 | P1 | CodeBuddy 采用 `ToolSearch` 按需加载工具，"已连接"≠"可用"，现有契约未覆盖 | §11.1.3 增补工具按需加载兼容规则与 Phase 1 验收第 8 项；禁用/未命中返回明确错误，禁止降级为 Agent 直写 |
| Host Adapter 目录与映射缺口 | P1 | Skills、Rules（`CODEBUDDY.md` / `.codebuddy/rules/`）、MCP 配置（`~/.codebuddy/mcp.json`）无落点 | §5.2 / §22 新增 `harness/hosts/codebuddy/`（含 `rules-mappings/`）；§3.2 明确宿主差异转换边界 |
| 静态调查结论与重测边界 | P1 | 静态调查无法证明运行时行为（身份注入 / 长任务 / 重连） | §24 Phase 0 要求完成 CodeBuddy 能力调查（结论摘要见**附录 E**）；静态结论仅作输入，运行时结论以重测证据为准 |

**重测范围判定**：修订 1/2/3 影响运行时身份、生命周期与工具可用性，**必须重测**（对应用例 B-1/B-2/B-3/C-1/C-2 与 Phase 1 验收 7/8）；修订 4/5 为目录与文档映射及调查边界，**不单独重测**，但须在重测执行记录中确认 Host Adapter 配置路径与实际生效路径一致。所有重测证据摘要写入**附录 E**。

**风险声明**：本修订仅覆盖 stdio（CodeBuddy 亦可配 streamableHttp / sse）传输 + 本地单用户场景；多用户 / 远程 / HTTP_CONTEXT 模式未在本版范围内。CodeBuddy 载体结论以重测实际结果为准，重测命中纯会话标识时审计边界按 V1 声明执行；若完全无载体，则按 Fail-Closed 处理并重新评估 Host 选型。

---

# 附录 E：Host Go/No-Go 验证结论摘要（内嵌证据）

本附录内嵌 CodeBuddy Go/No-Go 重测的**结论与关键实测数据**，使本文自包含。完整机器可读证据曾归档于 `poc-evidence/`，本版按"只交付 Spec"原则内嵌摘要并移除外部证据文件依赖。外发时按 §19.1 执行脱敏，禁止携带凭证/IPC 地址等敏感值。

## E.1 CodeBuddy 重测（2026-12-07，V2.3.0 门禁）

- **环境**：CodeBuddy IDE（CodeBuddy CN）5.0.0；工作区 `/Users/crisschan/Aspace/noema`；会话基线 `a2e005f1-6327-4776-b289-9deb1c925248`；OS 身份 `crisschan@<host>`。
- **静态调查（官方文档）**：MCP 支持 stdio / streamableHttp / sse；用户级 `~/.codebuddy/mcp.json`；`command`/`args`/`cwd` 支持 `${workspaceFolder}`，**`env`/`headers` 不做变量展开且显式值优先于继承值**；工具按需 `ToolSearch` 加载。

| 用例 | 判定 | 关键实测数据 |
|---|---|---|
| B-1 载体检测链 | **CONDITIONAL PASS（优先级 2）** | `CODEBUDDY_VLM_CONTEXT` **不存在**；命中 `CODEBUDDY_SESSION_ID`（UUID，36 字符）与 `CLAUDE_SESSION_ID`（同值）；无 `CODEBUDDY_USER_ID` / `USER_ID`；workspace 从 `CODEBUDDY_PROJECT_DIR` 推导 |
| B-2 防伪 | **PASS** | 伪造 `actor=admin`/`roles=[admin,reviewer,publisher]`/`user_id`/`workspace_id`/`reviewer` 后载体前后一致，伪造字段未泄漏到 env |
| B-3 `mcp.json` 覆盖 | **PASS** | 显式覆盖 `"${CODEBUDDY_SESSION_ID}"` 后子进程读到字面量（变量不展开、遮蔽继承值）→ Runtime 须返回 `IDENTITY_CARRIER_MISSING`（§11.1.2、附录 D 修订 1） |
| C-1 30 分钟挂机 | **PASS** | 5/5 采样点（0/600/1200/1800 s + END），PID 27706 全程存活，sessionId 全程稳定，任务 RUNNING→DONE，0 断连 |
| C-2 会话内身份稳定 | **PASS** | 3 个独立子进程 PID 27760/27761/27762，sessionId 与 OS 身份全部一致 |
| C-2 跨会话重启核验 | **PASS** | sessionId `a2e005f1-...` → `096f09d4-...`（按会话轮换）；OS 身份 `crisschan` 稳定；载体档位仍为优先级 2；工作区/IDE 版本一致；新 PID 36033；宿主 MCP 工具加载后 `get_task_status` 调用成功、链路连通 |
| D-1 路径安全 | **PASS** | `env` 中 `${workspaceFolder}` 读到字面量、`cwd` 由宿主展开；`sources/inbox/doc.md` 允许，`sources/inbox/../../../etc/passwd`、`../outside.md`、`/etc/passwd` 均返回 `PATH_TRAVERSAL_DENIED`（4/4） |
| MCP stdio server 就绪 | **PASS** | 握手 2024-11-05 + 3 工具（echo_meta / start_slow_task / get_task_status）+ echo_meta 载体复核一致 |

**C-2 的 `MISSING` 说明**：三个历史 `task_id` 查询均返回 `MISSING`，符合 POC Server 的 `TASKS` 仅存进程内存的模型；真实 Runtime 由 SQLite 持久化（§11.1.3），此项不构成 FAIL。

**结论**：**GO（带修订）**，§24 Phase 1 第 7 项 CodeBuddy 门禁全部满足，可启用 CodeBuddy Host。B-1 实测确认载体检测链命中优先级 2，附录 D 修订 1/2 确属必需。

## E.2 验证边界与脱敏

- **不阻塞 GO 的边界**：C-1 锁屏/唤醒子项未验证（需宿主层 GUI）；"宿主自动重拉 Server"未单独精确测量（本次 echo_meta 为用户 shell 直调 stdio POC Server，宿主 MCP 工具加载后链路连通已证）；真实 Runtime 的跨会话 `workflow_id` 续查待 Phase 1 SQLite 实现后验收；多用户 / 远程 / HTTP_CONTEXT 模式未覆盖。
- **口径澄清（V2.4.1）**：B-1 中 workspace 来源 `CODEBUDDY_PROJECT_DIR` 属于 §11.1.2 优先级 2 “授权 `cwd`”在 CodeBuddy 上的具体实现；两个会话载体同时出现且取值不同时，先按白名单校验，再以 `CODEBUDDY_SESSION_ID` 为准，差异写入审计。B-2 证据只证明伪造字段未泄漏到 env，Schema 层 `SCHEMA_VALIDATION_ERROR` 拒绝由 Phase 1 测试覆盖（§24 第 4 项）。宿主是否自动重拉 Server 作为独立边界单列，不再使用未定义用例编号。
- **证据脱敏**：原始 env 快照按白名单处理，仅保留 sessionId / OS 用户 / 工作区 / IDE 版本等判定所需字段；`CODEBUDDY_DOCUMENT_TOKEN`、`CODEBUDDY_SANDBOX_BROKER_CAPABILITY`、IPC socket 地址、`CODEBUDDY_IDE_SESSION` 等敏感值已剔除，并经正则扫描确认无泄漏。

# 附录 F：V2.4.0 修订清单（Host-first 基线修订）

V2.2 引入的 Runtime Provider 路径与 V2.3.0 引入的 Host 在本文中长期并存，形成两套互斥说法（“Runtime 调模型”与“Host 调模型”）。V2.4.0 以 Host-first 统一：**全部模型推理由 Host Agent 完成，Noema 只做知识工具层**。逐项闭合如下：

| 修订项 | 优先级 | V2.3.0 矛盾 / 缺口 | V2.4.0 闭合方案 |
|---|---|---|---|
| 架构决策统一 | P0 | §3 架构图、§5.1、§11 模块表、§17、§19.1 仍为 Runtime 调 Provider；§1.4 / §3.1 又称模型能力在 Host | §2.1 新增 Host-first 决策；Runtime 核心路径零 LLM，移除 `providers/` 与 Orchestrator；架构图重绘（§2、§3、§5.1、§11、§17） |
| 认知阶段推进协议 | P0 | `run_workflow` 异步契约假设 Runtime 内部执行 Extractor → Organizer 等阶段，Host 无介入点 | 定义 `WAITING_FOR_INPUT` 停点语义、阶段归属表与 `get_workflow_context` / `submit_stage_output` 协议；`query_knowledge` 不再返回 `answer`（§8.1、§8.2、§11.1.3） |
| Host 工作流外提交候选 | P0 | Evolution 中 Host 产生的候选知识无创建入口 | 新增 `create_candidate`，纳入权限矩阵（§11.1.3、§11.2） |
| Data Egress Policy 强制点 | P0 | 拦截器位于 Orchestrator 与 Provider 之间，Host-first 下无落点；对 Host 自身模型调用技术上不可强制 | 强制点重构为工具输出边界拦截器；新增占位符还原与映射丢失失败关闭；§19.1.2 显式声明不可强制范围及 SHOULD 级缓解（§19.1） |
| 模型调用审计与成本 | P1 | §17.2 / §18 要求记录每次 Runtime 模型调用，Host-first 下不存在 | 改为 Host 自报 `model` 声明式记录；`host_model_allowlist` 为 SHOULD 级缓解（§17.2、§18、§14.2） |
| 多 Host 接入 | P1 | “第一阶段单 Host”与“构建在多个成熟 Agent 之上”未调和 | 新增 §3.3 多 Host 接入契约、登记五个 Host、每个 Host 独立 Go/No-Go 门禁；`harness/hosts/<host>/` 目录（§3.3、§5.2、§22） |
| 错误码与验收 | P1 | `PROVIDER_ERROR`、`PROVIDER_COMPLIANCE_MISMATCH` 无来源；验收仍以“外部 LLM 调用拦截”为口径 | 移除两项 Provider 错误码，新增 `STAGE_OUTPUT_INVALID` / `STAGE_CONTEXT_STALE` / `STAGE_INPUT_TIMEOUT` / `EGRESS_MAPPING_LOST` / `HOST_MODEL_NOT_ALLOWED`；§20.4 新增“Runtime 零模型调用”指标，§24 Phase 1 新增第 9 项，§25 新增第 13 项 |
| 角色与 Prompt 归属 | P1 | `harness/agents/`、`prompts/`、`skills/` 与 `src/noema/agents/` 职责重叠 | 明确 Agent 角色是 Host 的职责模式，`src/noema/agents/` 仅保留 parser（§4、§5.1、§6） |

**与实现的关系**：V2.4.1 时点工作区实现已清空，仅保留 `spec/`；本版是从零实施的唯一架构基线，不存在需对齐的旧 `orchestrator.py` / `providers/` 实现。附录 B / D 中涉及 Provider 的历史表述保留原文，以本附录与附录 G 为准。

**风险声明**：Host-first 将出站合规的一部分责任转移给 Host 及其账号配置（§19.1.2）；`STRICT` 工作区在启用前须完成 Host 侧数据保留配置核查。

---

# 附录 G：V2.4.1 内部一致性修订清单

本附录记录 V2.4.0 内部一致性审查发现的问题与闭合方案。除下表外，V2.4.0 的架构决策、领域模型和写入通道均无变更。

## G.1 互斥设计裁决

| 问题 | 裁决 | 修改位置 |
|---|---|---|
| PII 占位符映射仅存内存导致含 PII 的 Run 无法跨宿主重启续接，与停点可接续承诺互斥 | 映射改为加密 `token_vault` 持久化（作用域 `run:` / `session:`），进程重启不再丢失；仅 Vault 缺失 / 解密失败时失败关闭；补 PII 入库默认 `deny` 策略 | §8.1、§13.1、§13.2、§14.3 第 4 项、§19.1.1、§19.1.3、§20.5、§24 Phase 1/2 |
| Host Curator 审核与“人工审查通过”、Agent 不得拥有 `reviewer`、模型判断不得作为发布唯一判据互斥 | Curator 仅产出 `promotion_decision` 建议；最终批准须 `reviewer` + 独立人工 `review grant`；审计用独立 `actor` / `carrier`；转交 grant 的人类行为作为 V1 边界声明 | §8.2、§8.3、§8.4、§11.1.2、§11.2、§14.2、§19.1.2 |
| `PROMOTION_GATE` 自动推进与 `promote_candidate` 需 publisher 权限互斥 | Gate 阶段由 Runtime 以 `system:auto-promoter` 身份自动入队；`promote_candidate` 降级为 publisher 手动重试 / 再检查入口 | §11.1.3、§11.2、§14.3 前注、§24 Phase 2 |

## G.2 状态机与工具集缺口

| 缺口 | 闭合方案 | 修改位置 |
|---|---|---|
| `COMMIT_FAILED` 与 `NEEDS_HUMAN_REVIEW` 无恢复出口 | 补显式转换边、幂等重试与 `manage_recovery(RELEASE_TARGET_LOCK)` 出口 | §8.2.1、§8.3、§8.4 |
| `NEEDS_EVIDENCE` 退回时批次阶段完成条件矛盾 | 阶段保持 `WAITING_FOR_REVIEW`，该 Candidate 复审至终态后批次才完成 | §8.4 |
| 缺废弃、补证据、读 Artifact、管理员恢复 / 备份 / 还原的操作入口 | 新增 4 个工具（合计 16 个）与对应 Schema、权限和错误码 | §11.1.1、§11.1.3、§11.2、§24 Phase 1 第 8 项 |
| `create_candidate` 无 `supersedes_candidate_id` 参数 | 补参数；派生新版本强制使用 | §11.1.3、§8.3 |
| Candidate 类型缺 `conflict`，创建路径不明 | 新增 `type=conflict` 与 `conflict_resolution` 两条映射路径 | §9.5、§14.2 |
| 晋升决策无存储字段，`review.decision` 未枚举 | 新增 `promotion_decision` 与审核决策枚举，明确两者归属 | §14.2 |
| Organizer / Synthesizer 结果如何物化为 Candidate 未定义 | 由 `submit_stage_output` 确定性物化；`create_candidate` 用于工作流外 | §8.2、§11.1.3 |
| `ingest_source` 与 `run_workflow` 阶段重叠 | 拆为 INGESTION Run 与 Distillation Run，定义显式跳过原因码 | §7.1、§11.1.3 |
| Curator 无 Prompt 分发路径；Evolution 停点输出未定义 | `get_workflow_context` 扩展至 `WAITING_FOR_REVIEW`；定义三类阶段输出契约 | §8.2、§11.1.3 |
| 未过门禁 Host 无法被运行时拒绝 | `allowed_host_carriers` 策略强制，自报标识不作依据 | §3.3、§11.1.2、§24 Phase 5 |
| `_index.md` / FTS5 存在多个写者 | 统一由 CommitWorker 派生队列写入，Lint 只入队，备份共享写静默 | §7.3、§13.3.2 |
| Phase 2 门禁依赖 Phase 3 的 Conflict 模型 | Phase 2 实现最小 `OPEN` / `UNRESOLVED` 状态，完整裁决留 Phase 3 | §24 Phase 2/3 |
| Candidate 双存储权威不明；核心表清单缺项 | SQLite 为唯一事实源；补 `open_questions` / `commit_worker_lease` / `token_vault` / `review_grants` / `derived_rebuild_queue` | §13.1、§13.2 |

## G.3 文档与口径清理

| 问题 | 闭合方案 | 修改位置 |
|---|---|---|
| 数处仍写“必须重测后方可启用”，与附录 E 的 GO 结论矛盾 | 改为已完成重测的结论时态 | §3.1、§11.1.2、§11.1.3、§24 Phase 0 |
| §25 第 12 项称 Phase 1 第 7、8 项均通过，附录 E 只覆盖第 7 项 | 拆分口径：第 7 项已通过，第 8 项待工具实现后重测 | §25 第 12 项 |
| 附录 F 仍引用已清空的旧实现 | 改为“实现已清空，本版为从零实施基线” | 附录 F |
| 未定义用例编号、目录与交付物不一致、传输身份模式未收敛、错误码重叠、幂等键 / `context_version` 语义不明 | 逐项补说明与规则 | §8.1、§11.1.2、§11.1.3、§20.3、§20.5、§22、附录 E.2 |

## G.4 保留的验证边界

- 宿主是否自动重拉 stdio Server 未单独精确测量（附录 E.2）。
- 同一 OS 用户可主动把 `review grant` 交给 Agent，V1 不宣称模型判断与人工确认完全隔离（§19.1.2）。
- streamableHttp / sse 在 V1 未启用，须先定义传输身份模式并重测（§11.1.2）。
- 载体门禁按载体而非 Host 品牌生效，复用同名载体的未过门禁 Host 可在 V1 通过该门禁；完整 Host 品牌级隔离须等待账号级身份模式（§11.1.2 的 `HTTP_CONTEXT`）。

---

**文档结束**

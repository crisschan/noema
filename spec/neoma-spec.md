# Noema V1 Architecture Finalization Specification

**文件名：** `neoma-spec.md`  
**版本：** 1.1.0  
**日期：** 2026-12-30  
**状态：** Architecture Finalization Baseline / Implementation Handoff  
**V1 Reference Host：** WorkBuddy Desktop Workbench  
**项目定位：** Host-independent Knowledge Engineering Domain Agent

---

## 0. 文档目的、效力与术语

本文是 Noema V1 的唯一实施规格，汇总架构边界、领域对象、文件契约、Tools 契约、状态机、Host 适配、资产继承、实施顺序和验收要求。实现者应按本文实现，不得自行改变已确认的领域语义或安全边界。若实现发现本文存在真正的矛盾或无法执行的约束，应先报告并提出最小修订，不得静默绕过。

### 0.1 规范用语

- **MUST / 必须**：强制要求，违反即不符合规格。
- **SHOULD / 应该**：默认要求；偏离时须记录理由并经项目负责人确认。
- **MAY / 可以**：可选能力，不构成 V1 验收前置条件。
- **Domain Agent**：Noema 提供的知识工程领域能力资产及其确定性 Tools。
- **Host Agent**：承载 Domain Agent、提供模型推理和任务执行环境的外部 Agent 产品/工作环境，例如 WorkBuddy、Claude Code、Codex。
- **Implementation Model**：负责生成、修改和测试代码的模型，例如 GLM 5.4 / GLM 5.3。它不是 Host Agent，也不是 Noema 运行时组件。
- **Host Contract**：Domain Agent 对 Host 能力的通用要求与交互契约。
- **Host Adapter**：将通用 Host Contract 映射到特定 Host 原生机制的适配层。
- **Domain Harness**：Constitution、Rules、Skills、Logical Agent Roles、Workflow Guidance、Schemas、Prompts 等领域资产。
- **Tool**：Noema 唯一的领域操作实现与暴露单元，负责输入校验、业务规则、Repository 访问和结构化结果。
- **Repository**：Noema 正式文件化数据仓库，根目录为 `data/`。
- **Candidate**：唯一的 Knowledge 变更单元，也是 Knowledge 写入的唯一入口。
- **Workflow**：由 Host Agent 驱动、由 Tools 记录状态的任务执行记录，不是工作流引擎。

### 0.2 架构权威顺序

发生资料冲突时，按以下优先级处理：

1. 本文 1.1.0 中明确的 MUST 约束及明确记录的已确认决策；
2. 当前 Noema V1 架构讨论中已确认的决策；
3. 旧版《Noema_V1_架构决策与设计基线》，仅作为背景参考；
4. 上游《Noema的需求》（V2.4.x，文件 `Noema的需求.md`，即原 `noema-spec-v2.4.0.md`）仅作为上游资产和历史设计参考；
5. 实施模型、Host 产品默认行为或实现者推断。

旧规格中的独立 Runtime API 层、SQLite/FTS5、向量检索、Embedding、Reranker、复杂 Workflow Engine、独立 Commit Worker、模型 Provider/Orchestrator 等，不属于当前 V1 架构，除非本文明确重新纳入。

### 0.3 已确认的核心原则

1. Domain Agent 与 Host 解耦，Host 可替换。
2. Domain Layer 不包含 Host 专属语义；Host Adapter 不得改变领域语义、数据契约、状态机和安全边界。
3. Tools 是唯一领域操作实现和暴露单元，不存在独立 Runtime API 层或 Tool Gateway。
4. 正式 Repository 的所有写入必须经 Tools；Host 不得直接修改正式数据。
5. Knowledge 的 CREATE / UPDATE / DELETE 必须经过 Candidate。
6. Knowledge Markdown 是唯一权威数据源；Index 可选、派生、可重建。
7. Runtime/Tools 不调用 LLM、不做语义判断、不调度 Agent Roles。
8. 单写者；写操作串行化；查询可并发且不能读到不完整文件。
9. 不引入数据库、分布式锁、消息队列或异步 Commit Worker。
10. 日志全部可关闭，日志管理完全外置。

---

# 第一部分：产品定位与总体架构

## 1. 产品定位与 V1 范围

Noema 是面向 Agent 的 Knowledge Engineering Domain Agent。它使 Host Agent 能够以一致、可追溯、受治理的方式接收资料、形成证据、检索知识并通过受控变更流程演进知识资产。

### 1.1 V1 实际交付能力

- Source：原始资料快照、元数据、Hash、派生文本提取结果。
- Evidence：引用单一 Source 的结构化证据，保留 Provenance。
- Knowledge：正式 Markdown 知识对象及动态有效性检查。
- Knowledge Retrieval：确定性关键词检索、过滤、排序和完整对象返回。
- Candidate：Knowledge CREATE / UPDATE / DELETE 变更提案、Review、Commit、验证和恢复诊断。
- Workflow：Host Agent 任务生命周期记录。
- Diagnostics：对领域对象、引用链和 Repository 一致性进行诊断，不自动修复。
- Host Adaptation：一个 Reference Adapter，证明通用 Host Contract 可实施。

V1 Domain Harness 只交付一个完整的 `Knowledge Retrieval Skill`。其他领域能力的底层对象与 Tools 可以存在，但不因此交付 Acquisition、Evolution、Maintenance 等独立 Skill 空壳。未来扩展可以在有完整端到端流程后增加 Skill。

### 1.2 V1 明确不做

- 自有 LLM Provider、模型路由、推理服务或 Agent Orchestrator；
- 通用 Workflow Engine、DAG、Queue、Worker、异步 Commit；
- SQLite、关系数据库、FTS5、向量数据库、Embedding、Reranker；
- 语义检索、自动语义去重、自动冲突裁决、自动知识晋升；
- 知识图谱、本体系统、Tag Registry；
- 多租户 SaaS、企业级 RBAC、分布式锁、复杂事务系统；
- 自动级联删除、回收站、通用版本回滚；
- Noema 内部日志轮转、归档、保留周期和清理管理；
- Noema 主动抓取网页或提供通用上传服务；
- 强制要求 Host 提供 Sub-Agent、多 Agent 或原生审批 UI。

## 2. 总体架构

```text
┌─────────────────────────────────────────────────────────────┐
│ Host Agent                                                   │
│ LLM reasoning · User interaction · Planning · Orchestration │
└──────────────────────────────┬──────────────────────────────┘
                               │ Host-native invocation
┌──────────────────────────────▼──────────────────────────────┐
│ Noema Domain Agent / Domain Harness                          │
│ Constitution · Rules · Skills · Logical Roles                 │
│ Workflow Guidance · Schemas · Prompts                         │
└──────────────────────────────┬──────────────────────────────┘
                               │ Generic Host Contract
┌──────────────────────────────▼──────────────────────────────┐
│ Host Compatibility Layer + Host Adapter                      │
│ Capability · Asset · Tool · Context · Execution · File · UI   │
└──────────────────────────────┬──────────────────────────────┘
                               │ Tool calls
┌──────────────────────────────▼──────────────────────────────┐
│ Noema Tools                                                   │
│ Source · Evidence · Knowledge · Candidate · Workflow          │
│ Validation · Domain logic · Repository access · Diagnostics   │
└──────────────────────────────┬──────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│ Internal modules + File Repository (`data/`)                 │
│ Atomic file operations · ID registry · Optional index         │
└─────────────────────────────────────────────────────────────┘
```

### 2.1 Domain Agent / Host / Implementation Model

三者必须严格区分：

- Domain Agent 是 Noema 的领域能力资产，不绑定特定 Host 或模型供应商。
- Host Agent 负责模型推理、自然语言理解、任务规划、Skills 执行和工具编排。
- Implementation Model 只参与工程开发，不进入 Noema 运行时架构。

### 2.2 Host Agent 职责

Host Agent MUST：

- 理解用户意图并选择适当领域工作流；
- 加载并遵循 Constitution、Rules、Skills 和 Schemas；
- 负责复杂文档理解、证据语义判断、知识组织、冲突分析和结果解释；
- 负责 Retrieval Query 理解、关键词提取、改写和检索策略；
- 按 Workflow Guidance 自主规划、调用 Tools 并维护 Workflow 状态；
- 所有正式数据写入均通过 Tools。

Host Agent MUST NOT：

- 直接修改 `data/` 中的正式对象或系统记录；
- 自行分配 S/E/K/C/W ID；
- 绕过 Candidate 写入或删除 Knowledge；
- 将模型判断伪装成 Runtime 已验证事实；
- 把 Host 自身的执行状态等同于 Noema Workflow 状态。

### 2.3 Tools 职责

Tools MUST：

- 定义正式输入/输出契约并自行校验；
- 执行确定性领域规则、状态转换和引用校验；
- 通过统一 Repository 文件访问模块读写 `data/`；
- 生成 ID、时间戳和 Hash；
- 保证写入串行化、原子替换和状态检查；
- 返回统一 Envelope、稳定错误码和结构化 Warning；
- 需要时产生 Execution/Audit 结构化日志信息。

Tools MUST NOT：

- 调用 LLM、解释自然语言或做语义质量判断；
- 调度 Agent Roles、执行 Workflow Guidance 或编排 Host；
- 被 Host Adapter 复制实现；
- 形成独立 Runtime API、Tool Gateway 或第二套业务契约。

---

# 第二部分：Domain Harness 与 Host Contract

## 3. Domain Harness 资产

Domain Harness 由以下资产组成：

| 资产 | 职责 | 边界 |
|---|---|---|
| Constitution | Noema 使命、最高原则、核心不变量 | 不包含具体操作步骤 |
| Rules | 领域规则、职责边界、架构约束 | 不是操作手册 |
| Skills | 可执行领域工作流程 | 不按 Tool 数量拆分 |
| Agent Roles | 逻辑角色职责、输入输出、判断边界 | 不等于独立 Agent 实例 |
| Workflow Guidance | Host 如何组织任务阶段 | 不等于 Runtime Workflow 状态机 |
| Schemas | Tool 与领域数据契约 | 不由 Prompt 临时定义 |
| Prompts | 特定任务提示模板 | 不得覆盖 Rules/Schemas |
| Host Adapter | Host 机制映射 | 不得改变领域语义 |

### 3.1 V1 Logical Agent Roles

V1 只定义两个逻辑角色：

**Knowledge Researcher**
- 明确用户查询意图；
- 确定检索范围和关键词；
- 选择、调整检索策略；
- 判断检索覆盖是否足够；
- 决定是否需要进一步检索。

**Knowledge Analyst**
- 分析检索结果相关性；
- 识别知识间关联与冲突；
- 评估证据充分性与局限；
- 组织和解释检索结果。

两者是职责定义，不要求一对一映射成 Sub-Agent。Host 支持 Sub-Agent 时可以独立映射；不支持时由同一个 Host Agent 按角色职责执行。角色权限边界不因映射方式改变。

### 3.2 V1 Skill

V1 唯一交付的完整 Skill：`knowledge-retrieval`。

输入：用户查询目标、可选 Knowledge Type、可选 Tags 和可选结果数量/分页控制。  
输出：命中的完整 Knowledge 对象、有效性信息、检索范围/限制说明和面向用户的分析结果。

推荐流程：

1. Knowledge Researcher 解析意图，生成一个或多个关键词；
2. 检查关键词非空，确定可选 Type/Tags 过滤条件；
3. 调用 `search_knowledge`；
4. 若结果不足，Researcher 调整关键词或过滤条件并再次检索；
5. Knowledge Analyst 分析结果相关性、关联、冲突、证据充分性和局限；
6. 必要时调用 `get_knowledge` 或 `get_knowledge_diagnostics` 获取具体对象/诊断；
7. 输出结论，明确区分 Knowledge 原文、Runtime 返回的有效性事实和 Agent 分析判断。

Skill MUST 不得将 `search_knowledge` 的词法匹配排名描述为语义相关性排名。Skill 不负责创建或修改正式 Knowledge。

### 3.3 Workflow Guidance 与 Runtime Workflow

- Workflow Guidance 是静态 Domain Harness 资产，指导 Host 如何组织任务。
- Runtime Workflow 是动态执行记录，由 Workflow Tools 管理状态。
- Host 理解 Guidance，自主决定阶段、调用 Skill/Tools 和状态转换。
- Runtime 不解释 Guidance、不调用 LLM、不调度角色。
- Guidance 阶段不要求与 Runtime Workflow 状态一一对应。

## 4. Host Contract

Host Contract 必须从第一版开始保持 Host-neutral。WorkBuddy 是 Reference Host，不得把 WorkBuddy 私有机制写进 Domain Layer。

### 4.1 七个契约领域

1. **Capability**：Host 能力声明和 Required/Optional/Conditional 能力检查。
2. **Asset Binding**：Rules、Skills、Schemas、Prompts 等资产如何加载、定位和版本绑定。
3. **Tool Binding**：Noema Tools 如何注册、调用、传递结构化参数和结果。
4. **Context**：任务输入、上下文边界、结果传递和跨阶段连续性。
5. **Execution**：Agent 自主规划、Skills 执行、工具调用和任务控制。
6. **File Access**：约定输入文件访问和正式 Repository 保护。
7. **Interaction**：用户确认、授权、澄清和结果呈现。

### 4.2 Capability 分级

- **Required**：核心运行必须支持。
- **Optional**：不支持不影响核心能力。
- **Conditional**：某个 Skill/Workflow 执行前必须满足，否则不得执行该任务。

V1 初始能力：

| 等级 | 能力 |
|---|---|
| Required | Domain Rules 加载；Skills 加载与执行；Tools 调用；任务输入和结果传递；约定 Repository 文件访问；Agent 自主规划和编排；正式 Repository 写保护（所有写入只能经 Tools） |
| Optional | 跨会话持久记忆；Sub-Agent/Multi-Agent；Host 原生 Skill 自动发现；Host 原生用户审批 UI |
| Conditional | 用户确认与授权；多文件批量输入；后台任务与异步执行（仅在具体工作流声明需要时） |

OS 级沙箱/进程隔离不作为所有 Host 必须具备的通用能力；但正式 Repository 写保护是 Required。若某 Host 无法阻止 Host Agent 直接修改正式数据，Adapter 必须通过目录暴露/权限配置/运行方式确保写操作只能走 Tools；无法满足时不得通过 Conformance。

### 4.3 Capability Manifest

每个 Adapter MUST 提供机器可读 Manifest，至少包括：

- `host_id`、`adapter_version`、`domain_agent_version`；
- Required / Optional / Conditional 能力支持状态；
- Asset Binding 方式；
- Tool Binding 方式；
- Context 和 Execution 能力；
- File Access 能力与 Repository 写保护方式；
- Interaction 能力；
- 不支持能力和限制说明。

能力声明必须来自实际探测/验证，不得根据 Host 产品名称推定。Required 缺失则 Adapter 不合格；Conditional 能力缺失时，相关 Skill/Workflow 禁止启动；Optional 缺失可继续运行并明确能力退化。

### 4.4 Adapter 约束与一致性测试

Adapter 只负责机制映射：资产加载、Tool 注册/调用、上下文传递、文件路径映射、用户交互桥接和能力报告。Adapter 不得实现或复制业务逻辑。

Conformance Test 至少覆盖：

- Asset Loading；
- Rule Preservation；
- Tool Contract Preservation；
- Context Isolation；
- Workflow Continuity；
- Repository Protection；
- Interaction/Authorization；
- Unsupported Capability Reporting。

新 Host 接入流程：Capability Declaration → Adapter Implementation → Conformance Tests → Domain Acceptance Tests → Compatibility Certification。

V1 只实现一个 WorkBuddy Desktop Workbench Reference Adapter，不要求同时交付第二 Host。

---

# 第三部分：Repository、ID 与持久化

## 5. Repository 物理结构

```text
noema/
├── domain/
│   ├── constitution.md
│   ├── rules/
│   ├── skills/
│   │   └── knowledge-retrieval/
│   ├── roles/
│   ├── workflows/
│   ├── schemas/
│   └── prompts/
├── tools/
│   ├── source/
│   ├── evidence/
│   ├── knowledge/
│   ├── candidate/
│   └── workflow/
├── adapters/
│   ├── host-contract/
│   └── workbuddy/
├── runtime/
│   ├── repository/
│   ├── validation/
│   ├── ids/
│   ├── diagnostics/
│   ├── logging/
│   └── indexing/
└── data/
    ├── sources/
    ├── evidence/
    ├── knowledge/
    ├── candidates/
    ├── workflows/
    └── system/
        ├── id_registry.json
        ├── deletion_records/
        │   ├── sources/
        │   ├── evidence/
        │   └── knowledge/
        └── index/
```

`data/` 是正式 Repository 根目录。日志、缓存、临时文件不得放入 `data/`。Index 目录可以不存在。

### 5.1 对象物理粒度

| 对象 | 存储形式 | 说明 |
|---|---|---|
| Source | 独立目录 | `source.yaml`、`original.*`、可选 `extracted.md` |
| Evidence | 独立 Markdown | YAML Frontmatter + Body |
| Knowledge | 独立 Markdown | YAML Frontmatter + Body |
| Candidate | 独立 JSON | 一个 Candidate 对应一个 Knowledge Change |
| Workflow | 独立 JSON | 动态任务状态记录 |
| System Records | 按类型独立 JSON | ID Registry、Deletion Records、可选 Index |

每个对象独立存储，方便读取、校验、备份和诊断。

### 5.2 权威数据与 Index

- Source 原始快照及其元数据是 Source 权威记录。
- Evidence Markdown 是 Evidence 权威记录。
- Knowledge Markdown 是 Knowledge 唯一权威记录。
- Candidate/Workflow JSON 是各自权威记录。
- Index 是派生、非权威、可删除/重建的数据。
- 不为 Source/Evidence/Candidate/Workflow 建立专用索引。
- V1 Index 仅服务 Knowledge Retrieval。
- Index 不自动创建；由用户主动创建/重建。
- Index 不存在时，Knowledge 读取和检索必须正常工作，检索回退到 Markdown 扫描。
- Index 存在时，Knowledge Commit 成功后尝试增量更新。
- Index 更新失败不得回滚 Knowledge Commit，返回 `INDEX_UPDATE_FAILED` Warning。
- Index 损坏/不一致可从 Knowledge Markdown 重建。
- Index 不得保存无法从 Knowledge 文件恢复的业务信息。

## 6. ID 规则与 Registry

### 6.1 命名空间

| 对象 | 前缀 | 示例 |
|---|---|---|
| Source | `S-` | `S-000001` |
| Evidence | `E-` | `E-000001` |
| Knowledge | `K-` | `K-000001` |
| Candidate | `C-` | `C-000001` |
| Workflow | `W-` | `W-000001` |

固定前缀 + 十进制序列号。显示宽度至少 6 位，可扩展长度；已经分配的 ID 不得重命名。ID 永久唯一，删除后不得复用。所有 ID 由 Tools 分配，Host 不得自行生成。

### 6.2 ID Registry

`data/system/id_registry.json` 是 ID 分配的唯一权威记录，每类对象记录 `last_allocated`。

要求：

- 单写者保护下分配；
- 原子更新；
- 分配前校验 Registry 完整性；
- Registry 损坏时禁止继续分配；
- 可以扫描正式对象、Candidate、Workflow 和全部 Deletion Records 重建；
- 无法确认唯一性时停止自动恢复，等待人工处理；
- 宁可停止 ID 分配，也不得冒险重复分配。

重建扫描范围必须包括所有五类正式对象、Candidate、Workflow 和全部 Deletion Records。Index 不参与 ID 权威性判断。

## 7. 通用持久化与并发

- 同一时刻只允许一个正式 Repository 写操作；写操作串行化。
- 查询可并发，但不得读取到半写文件。
- 文件更新使用同目录临时文件 → 完整写入 → 校验 → 原子替换。
- 临时文件清理由创建它的 Tool/内部模块负责。
- Candidate/Workflow 状态检查与更新必须原子化。
- 不使用数据库、分布式锁、消息队列或跨进程协调服务。
- 所有写操作均通过统一 Repository 文件访问模块。
- Host Adapter 不得直接操作 Repository。
- 用户不得在 Noema 运行期间直接编辑 Knowledge Markdown；Knowledge 修改必须通过 Candidate。

### 7.1 多文件操作的恢复原则

文件系统不提供跨多个文件的数据库事务。删除与 Candidate Commit 的多文件步骤必须在单写者保护区间内执行，记录阶段进度，并通过重试/诊断实现可恢复性。不能证明状态时停止自动恢复，返回 `RECOVERY_REQUIRED`，等待人工处理；不得猜测后继续覆盖。

---

# 第四部分：领域对象模型

## 8. Source

### 8.1 定义与生命周期

Source 是原始资料快照及其元数据。Source 创建后原始内容不可变。Source 状态：`ACTIVE`、`DELETABLE`、`DELETED`。

Source 删除采用逻辑删除：保留原始文件、元数据和 ID，写入 Deletion Record。DELETED Source 仍可按 ID 读取和诊断。

### 8.2 Source 数据结构

`source.yaml` 逻辑字段：

| 字段 | 类型 | 必需 | 说明 |
|---|---|---:|---|
| `id` | string | 是 | S- ID |
| `title` | string | 是 | 非空标题 |
| `source_type` | enum | 是 | `file` / `web` / `text` |
| `original_filename` | string/null | 是 | file/web 的原始文件名；text 为 null |
| `media_type` | string | 是 | MIME 类型；text 使用 `text/plain` |
| `source_uri` | string/null | 是 | web 必填，其余 null |
| `content_hash` | string | 是 | 原始内容 SHA-256 |
| `created_at` | datetime | 是 | 带时区 ISO 8601 |
| `status` | enum | 是 | ACTIVE/DELETABLE/DELETED |
| `author` | string/null | 是 | 可选元数据，无值为 null |
| `published_at` | datetime/null | 是 | 可选元数据，无值为 null |
| `description` | string/null | 是 | 可选元数据，无值为 null |
| `deletion_check` | object/null | 是 | 仅 DELETABLE 有值 |
| `extraction` | object | 是 | 与 Source 生命周期分离 |

Extraction：

- `status`: `NOT_STARTED` / `SUCCEEDED` / `FAILED` / `UNSUPPORTED`；
- `extracted_at`: datetime/null；
- `derived_file`: `extracted.md` 或 null；
- `failure_code`: string/null。

`extracted.md` 可重建，不是 Source 创建成功的前置条件。Extraction 使用确定性处理组件，不依赖 LLM。V1 不强制 OCR、复杂表格识别或多模态解析。

### 8.3 Source 输入来源

Host 负责准备输入：

- `file`：Host 提供共享可访问的临时文件路径、`original_filename`、`media_type`；Tool 读取、Hash、分配 ID、持久化。
- `web`：Host 抓取网页并提供快照文件和 `source_uri`；Noema 不主动网络抓取。
- `text`：Host 直接提供文本内容；Tool 持久化为原始内容。

Host 与 Tools 运行环境必须能访问同一输入文件。V1 不建设通用上传服务或网络抓取服务。Host 提供的临时文件由 Host 拥有，Noema Tool 不删除；成功、失败和重试后的清理时机由 Host 决定。Noema 自身产生的临时文件由 Tool 清理。Repository 的 `original.*` 是正式数据，不得自动清理。

Source 创建成功条件：原始内容与元数据成功持久化。文本提取失败只产生 Warning，不使 Source 创建失败。

## 9. Evidence

### 9.1 定义与内容模型

Evidence 是可独立理解的完整论据，严格只关联一个 Source。Evidence 创建后不可修改；修正通过新建 Evidence 完成。Evidence 至少包含一条 Provenance，可包含多条。

Evidence 采用双层内容模型：

- **Evidence Body**：完整论据，可以整理和表达；
- **Provenance Content**：真实来源依据，保留原始内容含义，不得将生成总结冒充原文。

SYNTHESIZED Evidence Body 可以综合整理，但 Provenance 必须诚实保留真实依据。语义判断由 Domain Agent 完成，Tools 只执行结构和引用校验。

### 9.2 Evidence Markdown 结构

Frontmatter：

```yaml
id: E-000001
source_ref: S-000001
evidence_type: TEXT
extraction_method: EXTRACTED
created_at: "2026-12-30T10:30:00+08:00"
status: ACTIVE
provenance:
  - content_type: TEXT
    locator:
      scheme: PDF_PAGE
      value:
        page: 12
    content: "原始来源摘录"
```

Markdown Body 为 Evidence Body，必须非空。不得增加 `updated_at` 或 `title`。

字段：`id`、`source_ref`、`evidence_type`、`extraction_method`、`created_at`、`status`、`provenance`。

枚举：

- Evidence Type：`TEXT` / `TABLE` / `FIGURE` / `MIXED`；
- Extraction Method：`EXTRACTED` / `SYNTHESIZED`；
- Provenance Content Type：`TEXT` / `TABLE` / `FIGURE`。

Provenance `content`：TEXT/TABLE 必填且非空；FIGURE 可选。一个 Evidence 只能引用一个 Source。

### 9.3 Locator 契约

Locator 统一为 `scheme + value`，Value 按 Scheme 校验：

| Scheme | Value 字段 | 约束 |
|---|---|---|
| `PDF_PAGE` | `{page: integer}` | page 从 1 开始 |
| `DOCX_SECTION` | `{heading_path: string[]}` | 非空数组，元素非空 |
| `PPTX_SLIDE` | `{slide: integer}` | slide 从 1 开始 |
| `XLSX_RANGE` | `{sheet: string, range: string}` | range 使用 A1 Range 格式 |
| `HTML_ELEMENT` | `{selector: string}` | 非空 CSS selector 字符串；不执行 DOM 验证 |
| `MD_SECTION` | `{heading_path: string[]}` | 非空数组，元素非空 |
| `TEXT_RANGE` | `{start: integer, end: integer}` | 0-based 字符偏移，start < end |

Locator 校验只保证结构合法及 Scheme 与 Source 类型匹配，不保证实际解析定位、精确跳转或原文件中存在对应内容。

### 9.4 Evidence 有效性与删除

Evidence 创建时校验：Source 存在且 ACTIVE；至少一条 Provenance；Locator 结构与 Source 类型匹配；TEXT/TABLE Provenance Content 非空；Evidence Body 非空。不得做语义充分性判断。

Evidence 状态：`ACTIVE` / `DELETABLE` / `DELETED`。Evidence 删除采用逻辑删除，保留文件、元数据和 ID。删除需要人工 Review/授权；删除准入和实际删除前都重检依赖。有效 Knowledge 依赖阻止删除；只有失效引用允许删除并返回 Warning；出现新有效依赖时恢复 ACTIVE 并拒绝删除。删除成功写 Deletion Record，不级联修改 Knowledge。重复删除幂等成功。

## 10. Knowledge

### 10.1 Knowledge Type

封闭枚举：`FACT`、`SYNTHESIS`、`METHOD`、`RULE`。

### 10.2 Knowledge Markdown

```yaml
id: K-000001
type: FACT
title: "Knowledge title"
created_at: "2026-12-30T10:00:00+08:00"
updated_at: "2026-12-30T10:00:00+08:00"
tags:
  - architecture
  - repository
evidence_refs:
  - E-000001
---
Knowledge body must be non-empty.
```

Frontmatter 必需字段：`id`、`type`、`title`、`created_at`、`updated_at`。`tags`、`evidence_refs` 可选；缺省时读取结果返回空数组。Body 必须非空。

不设置 `status`、`version`、`source_refs`。Frontmatter 不重复保存 title。更新时间由 Commit 生成。Knowledge Markdown 是唯一权威数据源。

### 10.3 Knowledge 动态有效性

Knowledge 有效性不持久化，不写入 Frontmatter。需要时动态判断：

- 无 `evidence_refs` 的 Knowledge 可以有效；
- `evidence_refs` 重复 ID 导致 Knowledge 无效；
- 任意一个 Evidence 引用失效，Knowledge 整体无效；
- 若存在 Evidence refs，必须验证 Evidence → Source 完整依赖链；
- Evidence/Source 必须处于允许被引用的有效状态。

所有 Knowledge 读取结果必须显式携带 validity 信息。`get_knowledge` 和 batch 可读取无效对象并返回诊断；`search_knowledge` 只返回有效 Knowledge。Diagnostics 只诊断，不修复。

### 10.4 Knowledge 写入

不存在 `create_knowledge`、`update_knowledge` 或 `delete_knowledge` Tools。所有 Knowledge 写入只能通过 Candidate：

- CREATE：Commit 时正式生成 Knowledge 文件；
- UPDATE：Full Replacement，保留原 `created_at`，由 Commit 更新 `updated_at`；
- DELETE：Commit 写 Deletion Record 后物理删除 Knowledge 文件，保留 ID Tombstone。

### 10.5 Tags

Tags 是普通字符串数组，不建立独立 Registry。匹配不区分大小写。重复 Tag 建议在输入校验阶段拒绝；Tag 的语义规范由 Domain Agent 负责。

---

# 第五部分：Candidate、Workflow 与删除机制

## 11. Candidate

### 11.1 核心规则

Candidate 是唯一 Knowledge 变更单元，也是 Knowledge 变更的唯一入口。`One Candidate = One Knowledge Change`。一个 Workflow 可产生多个 Candidate；Candidate 可以独立于 Workflow。

Candidate 状态：

`DRAFT` → `PENDING_REVIEW` → `APPROVED` / `REJECTED` → `COMMITTED`；Commit 失败进入 `COMMIT_FAILED`。

- 只有 DRAFT 可修改。
- Submit 后提案冻结。
- Review 后不可修改。
- REJECTED、COMMITTED 为终态。
- COMMIT_FAILED 不可修改原提案，但允许修复执行环境/存储问题后重试。
- 不做多级审批。

### 11.2 Candidate JSON 字段

| 字段 | 类型 | 规则 |
|---|---|---|
| `id` | string | C- ID |
| `operation` | enum | CREATE/UPDATE/DELETE |
| `target_knowledge_id` | string/null | CREATE 为 null；UPDATE/DELETE 必填 |
| `status` | enum | Candidate 状态 |
| `workflow_id` | string/null | 可选；创建后不可变 |
| `created_at` | datetime | 创建时间 |
| `updated_at` | datetime | 每次状态/记录变化更新 |
| `proposed_knowledge` | object/null | CREATE/UPDATE 完整替换对象；DELETE 为 null |
| `result` | object/null | Commit 成功结果摘要 |
| `commit` | object/null | Commit 执行记录 |
| `review` | object/null | Review 决策记录 |
| `target_version_hash` | string/null | UPDATE/DELETE 创建时记录目标原始文件 SHA-256 |

### 11.3 CREATE / UPDATE / DELETE

**CREATE**
- Candidate 提案包含完整 Knowledge 内容；
- 正式 K ID 在 Commit 前确定并持久化，重试必须复用；
- `target_knowledge_id` 为 null；
- Commit 时写入正式 Knowledge 文件。

**UPDATE**
- Full Replacement，不是 Patch；
- 目标 Knowledge 必须存在；
- 创建 Candidate 时记录目标文件完整原始字节 SHA-256；
- Commit 前重新计算 Hash；不一致返回 `TARGET_VERSION_CONFLICT`；
- 保留原 `created_at`，`updated_at` 由 Commit 生成；
- Submit 后冻结提案和目标 Hash。

**DELETE**
- `proposed_knowledge` 为 null；
- 目标必须存在；
- 创建 Candidate 时记录目标文件 SHA-256；
- Commit 前 Hash Compare 和业务依赖校验；
- 写 Deletion Record 后物理删除 Knowledge 文件；
- 保留 ID Tombstone；不检查/阻断下游 Knowledge 引用，不级联修改其他对象。

Hash Compare 是强制保护，不能替代业务校验和依赖检查。

### 11.4 Review

`submit_candidate_for_review` 只接受 DRAFT，提交后冻结。`review_candidate` 只接受 PENDING_REVIEW，单次决策 `APPROVE` 或 `REJECT`，记录 `reviewed_at`、decision、可选 comment。Review 后 Candidate 不可修改。

### 11.5 Commit 与恢复

Commit 同步执行 Validate → Commit → Verify，不使用 Queue/Worker。

Commit Record 至少包含：

- `attempt`；
- `started_at`、`completed_at`；
- `phase`：PREPARING / WRITING / VERIFYING / SUCCEEDED / FAILED；
- `target_knowledge_id`；
- `expected_target_hash`；
- `result`；
- `failure`。

关键规则：

- CREATE：预先持久化 K ID；重试检查目标文件。完全匹配则继续 Verify；不存在可写入；存在但不匹配则停止自动恢复。
- UPDATE：Commit 前检查 Hash；原子替换；重试时比较目标文件与提案，完全一致可完成 Verify，不一致禁止盲目覆盖。
- DELETE：协调 Deletion Record、Tombstone、正式文件删除；重试检查三者实际状态并补齐可证明的步骤。
- 进程启动时只诊断，不自动执行未完成 Commit。
- 无法确认状态时停止自动恢复，Candidate 保持可诊断状态，返回 `RECOVERY_REQUIRED`，等待人工处理。
- `commit_candidate` 必须识别已经成功的提交，避免重复创建 Knowledge 或重复副作用。

### 11.6 Candidate Tools

八个 Tools：

1. `create_candidate`
2. `update_candidate`
3. `get_candidate`
4. `get_candidate_batch`
5. `list_candidates`
6. `submit_candidate_for_review`
7. `review_candidate`
8. `commit_candidate`

## 12. Workflow

### 12.1 定位与字段

Workflow 是领域任务的动态执行记录，不是 Workflow Engine。状态由 Host Agent 根据 Guidance 驱动，Tools 只管理状态。

Workflow JSON：

- `id`；
- `type`；
- `title`；
- `description`；
- `input`；
- `status`；
- `result`；
- `failure`；
- `created_at`；
- `updated_at`；
- `started_at`；
- `completed_at`。

`type` 是封闭枚举，只允许 V1 实际支持的类型。`input` 只保存结构化业务输入，不保存对话历史、推理过程或完整执行上下文。`result` 只保存结果摘要和 `candidate_ids`，不复制 Candidate 内容。`failure` 只在 FAILED 状态存在，包含 code/message/details。

### 12.2 状态机

状态：`PENDING` / `RUNNING` / `WAITING` / `COMPLETED` / `FAILED` / `ABORTED`。

合法转换：

| 当前 | 目标 | Tool |
|---|---|---|
| PENDING | RUNNING | start_workflow |
| PENDING | ABORTED | abort_workflow |
| RUNNING | WAITING | wait_workflow |
| RUNNING | COMPLETED | complete_workflow |
| RUNNING | FAILED | fail_workflow |
| RUNNING | ABORTED | abort_workflow |
| WAITING | RUNNING | resume_workflow |
| WAITING | FAILED | fail_workflow |
| WAITING | ABORTED | abort_workflow |

COMPLETED / FAILED / ABORTED 是不可恢复终态。WAITING 不定义等待原因枚举，不做事件监听；等待原因和外部条件由 Host 管理。

### 12.3 时间与关联

- `started_at` 首次启动时写入，恢复不重置；
- 进入 COMPLETED/FAILED/ABORTED 时写 `completed_at`；
- 每次状态变化更新 `updated_at`；
- 一个 Workflow 可关联零到多个 Candidate；
- Candidate 创建时若指定 `workflow_id`，该 Workflow 必须存在，且关联不可修改；
- Workflow 完成不要求所有关联 Candidate 已完成；
- ABORTED 不自动回滚或删除已产生 Candidate。

已成功完成的重复目标状态请求可幂等返回；其他非法转换返回 `INVALID_STATE`。

### 12.4 Workflow Tools

九个 Tools：`create_workflow`、`start_workflow`、`wait_workflow`、`resume_workflow`、`complete_workflow`、`fail_workflow`、`abort_workflow`、`get_workflow`、`get_workflow_batch`。

## 13. 删除与 Deletion Records

### 13.1 删除语义

| 对象 | 删除方式 | 历史保留 |
|---|---|---|
| Source | 逻辑删除 | 原文件、元数据、ID、Deletion Record 保留 |
| Evidence | 逻辑删除 | 文件、元数据、ID、Deletion Record 保留 |
| Knowledge | 物理删除 | Deletion Record/Tombstone 保留 |
| Candidate | 不提供删除 | 永久保留 |
| Workflow | 不提供删除 | 永久保留 |

Deletion Record 同时承担删除历史和 ID Tombstone，不另建 Tombstone 文件。

### 13.2 Deletion Record 结构

```json
{
  "record_id": "DR-K-000001",
  "object_type": "KNOWLEDGE",
  "object_id": "K-000001",
  "deleted_at": "2026-12-30T12:00:00+08:00",
  "deletion_reason": null,
  "candidate_id": "C-000001",
  "content_hash": "sha256:...",
  "metadata_snapshot": {}
}
```

字段：`record_id`、`object_type`、`object_id`、`deleted_at`、`deletion_reason`（可选/无值 null）、`candidate_id`（Knowledge 删除必需）、`content_hash`、`metadata_snapshot`。成功创建后不可修改；每个对象最多一条成功删除记录。

### 13.3 Source/Evidence 删除准入

`request_*_deletable`：检查对象、状态和有效依赖；无有效依赖才转为 DELETABLE，并记录 `deletion_check.checked_at`。

`delete_*`：必须重新检查依赖。若存在有效下游依赖，拒绝删除；若仅有失效引用，允许删除并 Warning；若新有效依赖出现，恢复 ACTIVE 并拒绝删除。ACTIVE 不允许直接 delete；DELETED 重复 delete 幂等成功。

依赖方向：删除 Source 检查 Evidence；删除 Evidence 检查 Knowledge；只阻断有效依赖，不自动修复或级联。删除成功保留 Source/Evidence 原文件及元数据，不修改引用。

删除检查、Deletion Record 创建、正式删除/状态更新和 Verify 在同一单写者保护区间内。它不是跨文件数据库事务，必须按可恢复多文件操作设计。

### 13.4 Knowledge 删除

Knowledge DELETE 只能由已批准 Candidate Commit 执行。Commit 前进行目标 Hash Compare 和业务依赖校验；写 Deletion Record、物理删除 Knowledge 文件、保留 ID Tombstone、Verify，最后将 Candidate 标记为 COMMITTED。Knowledge 删除不检查下游 Knowledge 引用，不级联清理孤立 Evidence/Source。

---

# 第六部分：Tools 统一契约

## 14. Tool 统一输入/输出规范

### 14.1 Schema

- 每个 Tool 独立定义正式 Input Schema 和 Output Schema。
- JSON Schema Draft 2020-12。
- 参数采用 `snake_case`；必填、可选、类型、枚举、默认值、长度、空值语义显式定义。
- `additionalProperties: false`；未定义字段必须拒绝。
- Tool 自行校验，不依赖 Host 或 Prompt。
- Schema 是正式交付资产，用于实现、Adapter 注册和自动化测试。
- Schema 版本纳入 Domain Agent 统一版本，不在 V1 引入每 Tool 多版本兼容系统。

### 14.2 统一 Envelope

Success：

```json
{
  "success": true,
  "data": {},
  "warnings": []
}
```

Failure：

```json
{
  "success": false,
  "error": {
    "code": "INVALID_ARGUMENT",
    "message": "The input argument is invalid.",
    "details": {}
  }
}
```

成功只由 `success` 判断。Success 必须包含 `data` 和 `warnings`；Failure 必须包含 `error`，不得返回伪装成成功的业务数据。错误码稳定且机器可识别，message 面向人类，details 面向 Agent/程序。

### 14.3 Warning

结构：

```json
{
  "code": "INDEX_UPDATE_FAILED",
  "message": "Knowledge was committed, but index update failed.",
  "details": {"knowledge_id": "K-000001"}
}
```

Warning 必须有稳定 `code` 和 `message`；`details` 可选。一个结果可有多个 Warning。Warning 不改变成功状态，不用于表达已失败操作，也不替代 Diagnostics。

### 14.4 Batch

只对实际需要的查询提供 Batch：`get_source_batch`、`get_evidence_batch`、`get_knowledge_batch`、`get_candidate_batch`、`get_workflow_batch`。

- 单次最多 50 个 ID；
- `ids` 非空、元素符合对应前缀且不得重复；
- 返回顺序与输入一致；
- 每个对象独立成功/失败；单项失败不导致整体失败；
- Batch 整体 Envelope 表示请求和批处理过程是否成功，不表示所有 item 都成功。

统一 `data`：

```json
{
  "items": [
    {"id": "K-000001", "success": true, "item": {}},
    {"id": "K-000002", "success": false,
     "error": {"code": "RESOURCE_NOT_FOUND", "message": "Not found.", "details": {}}}
  ],
  "total": 2,
  "succeeded": 1,
  "failed": 1
}
```

### 14.5 Pagination

V1 使用 Offset-based Pagination，不使用 Cursor。适用于 `list_candidates` 等列表查询，不适用于单对象和 Batch 查询。

- `limit` 默认 20，必须为正整数；
- `offset` 默认 0，必须为非负整数；
- 最大 limit 必须由实现配置中的单一常量 `MAX_LIST_LIMIT` 控制，并在实现前记录具体值和测试；本架构基线不擅自固定该数值；
- 必须确定性排序；先过滤、排序，再分页；
- 返回 `items`、`total`、`limit`、`offset`、`has_more`。

### 14.6 幂等、超时与重试

- 查询可重复调用；
- 状态操作对已达到目标状态的成功重复请求按各状态机规则幂等返回；
- 副作用操作执行前检查状态和实际持久化数据；
- 不引入通用 `idempotency_key`；
- Commit 必须能识别已完成提交；
- 超时不等于操作失败；超时后先查询实际状态；
- 超时按 Tool 特性设置，不采用不适合所有 Tool 的统一固定值；
- 不自动无限重试，由 Host 根据结构化错误和诊断决定；
- 对 Commit/删除等副作用操作，禁止在不核实实际状态时盲目重试。

## 15. 错误码登记表

错误码全局唯一，采用 `UPPER_SNAKE_CASE`，语义稳定。下列为 V1 初始登记表；实现中不得私自复用已有 code 表达不同语义。新增 code 必须更新 Schema/文档/测试。

### 15.1 公共错误码

| Code | 含义 |
|---|---|
| `INVALID_ARGUMENT` | 参数非法或 Schema 校验失败 |
| `RESOURCE_NOT_FOUND` | 对象不存在 |
| `RESOURCE_CONFLICT` | 对象已存在或资源冲突 |
| `INVALID_STATE` | 当前状态不允许该操作 |
| `DEPENDENCY_CONFLICT` | 存在阻止操作的有效依赖 |
| `VALIDATION_FAILED` | 领域数据或业务校验失败 |
| `STORAGE_ERROR` | 文件存储读写失败 |
| `INTERNAL_ERROR` | 未预期内部异常 |
| `CONCURRENCY_CONFLICT` | 写保护或并发状态冲突 |
| `OPERATION_TIMEOUT` | Tool 执行超过其时限；结果状态可能需核实 |
| `VERSION_CONFLICT` | 通用版本比较冲突 |

### 15.2 Source 错误码

| Code | 含义 |
|---|---|
| `SOURCE_NOT_ACTIVE` | Source 不处于 ACTIVE |
| `SOURCE_FILE_NOT_FOUND` | 输入或正式原始文件不存在 |
| `SOURCE_HASH_MISMATCH` | 原始文件 Hash 不一致 |
| `SOURCE_TYPE_UNSUPPORTED` | Source 类型/媒体类型不支持 |

### 15.3 Evidence 错误码

| Code | 含义 |
|---|---|
| `EVIDENCE_INVALID` | Evidence 结构、Provenance 或引用无效 |
| `EVIDENCE_SOURCE_MISMATCH` | Locator Scheme 与 Source 类型不匹配 |

### 15.4 Knowledge 错误码

| Code | 含义 |
|---|---|
| `EVIDENCE_NOT_VALID` | Knowledge 引用的 Evidence 无效 |
| `KNOWLEDGE_INVALID` | Knowledge 自身结构或依赖链无效 |
| `INDEX_UPDATE_FAILED` | Knowledge Commit 成功但 Index 更新失败（Warning code，不作为 Failure） |
| `INDEX_UNAVAILABLE` | Index 不存在/不可用；回退扫描时可作为内部诊断，不必作为 Failure |

### 15.5 Candidate 错误码

| Code | 含义 |
|---|---|
| `CANDIDATE_NOT_DRAFT` | Candidate 不处于 DRAFT |
| `CANDIDATE_NOT_PENDING_REVIEW` | Candidate 不处于 PENDING_REVIEW |
| `CANDIDATE_NOT_APPROVED` | Candidate 未批准 |
| `TARGET_VERSION_CONFLICT` | UPDATE/DELETE 目标 SHA-256 与创建 Candidate 时不一致 |
| `COMMIT_FAILED` | Commit 已确定失败 |
| `RECOVERY_REQUIRED` | Commit/多文件操作状态无法自动确认，需人工诊断 |
| `CANDIDATE_ALREADY_COMMITTED` | 仅用于不支持幂等返回的上下文；正常重复 commit 应返回原成功结果 |

### 15.6 Workflow 错误码

| Code | 含义 |
|---|---|
| `WORKFLOW_TERMINAL_STATE` | Workflow 已处于不可恢复终态 |
| `WORKFLOW_TYPE_UNSUPPORTED` | Workflow type 不属于 V1 支持枚举 |

### 15.7 System/Repository 错误码

| Code | 含义 |
|---|---|
| `ID_REGISTRY_CORRUPTED` | ID Registry 无法安全使用 |
| `REPOSITORY_INCONSISTENT` | Repository 权威数据之间不一致 |
| `DELETION_RECORD_CONFLICT` | 对象删除记录重复或与对象状态冲突 |

### 15.8 Warning Code 登记表

| Code | 含义 |
|---|---|
| `SOURCE_EXTRACTION_FAILED` | Source 创建成功，但文本提取失败 |
| `SOURCE_EXTRACTION_UNSUPPORTED` | Source 创建成功，但媒体类型不支持提取 |
| `INVALID_DEPENDENCIES_REMAIN` | 删除操作仅存在失效引用，按规则允许继续 |
| `INDEX_UPDATE_FAILED` | Knowledge Commit 成功，Index 更新失败 |
| `DERIVED_CONTENT_UNAVAILABLE` | 可选派生内容未生成/不可用 |
| `PARTIAL_DIAGNOSTIC_FINDINGS` | 诊断遇到部分不可读取内容，已返回可获得结果 |

---

# 第七部分：全部 Tools 字段级契约

## 16. 通用字段约定

- 所有时间使用带时区 ISO 8601。
- JSON 可选字段在返回对象中统一显式返回；无值使用 `null`，数组缺省统一返回 `[]`。
- 不混用字段缺失、空字符串和 null 表达同一语义。
- 所有对象 Schema `additionalProperties: false`。
- ID Regex：`^[SEKCW]-[0-9]{6,}$`，各 Tool 再约束对应前缀。
- SHA-256 使用 `sha256:<64 lowercase hex>` 表示。
- 所有创建/更新类 Tool 不接受 Host 提供系统生成字段（ID、状态、时间戳、Hash）。
- 下述字段表为每个 Tool 的正式 Schema 约束基准；实现者应据此生成 JSON Schema 2020-12 文件并进行 Schema 测试。

## 17. Source Tools（6）

### 17.1 `create_source`

Input：

- `source_type`：必填 enum `file|web|text`；
- `title`：必填非空字符串；
- `file`：仅 source_type=file 时必填对象 `{path, original_filename, media_type}`；
- `web`：仅 source_type=web 时必填对象 `{path, original_filename, media_type, source_uri}`；
- `text`：仅 source_type=text 时必填对象 `{content}`；
- `author`、`published_at`、`description`：可选，缺省 null。

使用 `oneOf` 保证 file/web/text 三种输入互斥；不允许同时传多个内容块。路径必须是 Host 与 Tools 进程可共同访问的文件路径。`source_uri` 必须为 HTTP/HTTPS URI。`text.content` 非空。拒绝 `id/status/content_hash/created_at` 等系统字段。

Output `data`：`{source: SourceObject, extraction: ExtractionObject}`。原始内容和元数据持久化成功即创建成功；提取失败返回 Warning。

### 17.2 `get_source`

Input：`{id: S-ID}`。  
Output：`{source: SourceObject}`。DELETED 对象仍成功返回，状态为 DELETED。

### 17.3 `get_source_batch`

Input：`{ids: S-ID[]}`，1–50 个且不重复。  
Output：统一 Batch `data.items`，每项成功返回 `item: SourceObject`，失败返回 item-level error。保序；DELETED 对象可成功返回。

### 17.4 `request_source_deletable`

Input：`{id: S-ID}`。  
Output：`{id, status, deletion_check}`。ACTIVE 执行依赖检查；DELETABLE 重检并更新 checked_at；DELETED 幂等返回。有效 Evidence 依赖返回 `DEPENDENCY_CONFLICT` 并保持 ACTIVE；只有失效依赖时允许进入 DELETABLE 并返回 `INVALID_DEPENDENCIES_REMAIN` Warning。

`deletion_check`：`{checked_at, eligible, blocking_dependencies[], invalid_dependencies[]}`。依赖项只返回 `{object_type, object_id, validity/status}`，不返回完整下游对象。

### 17.5 `delete_source`

Input：`{id: S-ID, deletion_reason: string|null}`，reason 可选。  
Output：`{id, status: DELETED, deleted_at, deletion_record_id}`。只允许 DELETABLE；删除前重检；新有效依赖出现则恢复 ACTIVE 并拒绝；逻辑删除，保留原始文件和元数据；创建 Deletion Record；重复删除幂等成功。

### 17.6 `get_source_diagnostics`

Input：`{id: S-ID}`。  
Output：`{id, status, diagnostics[], summary:{errors,warnings,valid}}`。诊断元数据结构、原始文件存在性、Hash、Extraction/派生文件一致性、生命周期和删除记录、Evidence 依赖。只诊断，不修复、不重新提取、不改状态。

## 18. Evidence Tools（6）

### 18.1 `create_evidence`

Input：

- `source_ref`：S-ID，必填；
- `evidence_type`：TEXT/TABLE/FIGURE/MIXED；
- `extraction_method`：EXTRACTED/SYNTHESIZED；
- `provenance`：至少一项；每项含 `content_type`、`locator:{scheme,value}`、`content`；
- 顶层 `content`：Evidence Body，非空。

Provenance Content Type TEXT/TABLE 时 content 必填非空；FIGURE 可选。Source 必须存在且 ACTIVE。一个 Evidence 只能关联一个 Source。Locator 必须符合前述 Scheme Value Schema 和 Source 类型。ID、created_at、status 由 Tool 生成。Output：`{evidence: EvidenceObject}`。

### 18.2 `get_evidence`

Input：`{id: E-ID}`。Output：`{evidence: EvidenceObject}`。DELETED 仍可读取。

### 18.3 `get_evidence_batch`

Input：`{ids: E-ID[]}`，1–50 个且不重复。Output：统一 Batch，保序，DELETED 可成功读取。

### 18.4 `request_evidence_deletable`

Input：`{id: E-ID}`。Output：`{id,status,deletion_check}`，结构同 Source。检查有效 Knowledge 依赖；有效依赖阻止；只有失效引用可进入 DELETABLE 并 Warning；DELETED 幂等返回。

### 18.5 `delete_evidence`

Input：`{id: E-ID,deletion_reason:string|null}`。Output：`{id,status:DELETED,deleted_at,deletion_record_id}`。仅 DELETABLE；删除前重检；有效依赖出现则恢复 ACTIVE 并拒绝；逻辑删除、保留文件/元数据/ID；不修改 Knowledge；重复删除幂等成功。

### 18.6 `get_evidence_diagnostics`

Input：`{id:E-ID}`。Output：`{id,status,diagnostics[],summary}`。诊断 Frontmatter/Body、Evidence Type、Provenance、Source 引用和状态、Locator 结构及类型匹配、删除记录和生命周期。不判断语义质量，不自动修复。

## 19. Knowledge Tools（4）

### 19.1 `get_knowledge`

Input：`{id: K-ID}`。Output：`{knowledge: KnowledgeObject, validity: ValidityObject}`。允许返回无效 Knowledge；Validity 显式包含 `valid`、`errors[]`、`warnings[]` 和依赖诊断。`tags`/`evidence_refs` 缺省返回空数组。

### 19.2 `get_knowledge_batch`

Input：`{ids: K-ID[]}`，1–50 个且不重复。Output：统一 Batch；每个成功项包含完整 Knowledge 和动态 validity。无效 Knowledge 本身仍是可读取对象，不应将其当作 RESOURCE_NOT_FOUND。

### 19.3 `search_knowledge`

Input：

- `keywords`：必填、非空字符串数组；空数组拒绝，避免全库扫描；
- `types`：可选 Knowledge Type 数组；
- `tags`：可选字符串数组；
- `tag_match`：ANY/ALL，默认 ANY（tags 为空时忽略）；
- `limit`：默认 10，正整数；
- `offset`：默认 0，非负整数。

匹配规则：

- 默认只返回动态有效 Knowledge；
- 多关键词 AND；每个关键词可在 title/tags/body 任一字段命中；每个关键词必须至少命中一个字段；
- Type 多值 OR；Tags 支持 ANY/ALL；Type、Tags、Keywords、Validity 之间 AND；
- 大小写不敏感 Substring Matching；中文不依赖空格分词；英文同样使用子串匹配；
- 不引入分词引擎、语义搜索、向量检索、BM25 或 TF-IDF；
- 排序：`best_match_field_rank ASC`（Title=1, Tags=2, Body=3），`matched_keyword_count DESC`，`knowledge_id ASC`；
- 先过滤和排序，再 limit/offset；
- 返回完整对象，不摘要截断。

Output：`{items: [{knowledge, validity, match:{best_match_field_rank,matched_keyword_count}}], total, limit, offset, has_more}`。

### 19.4 `get_knowledge_diagnostics`

Input：`{id:K-ID}`。Output：`{id,validity,diagnostics[],summary}`。动态检查 Markdown Schema、必需字段、Body、重复 Evidence refs、Evidence→Source 完整依赖链、引用状态。只诊断不修复。

## 20. Candidate Tools（8）

### 20.1 `create_candidate`

Input：

- `operation`: CREATE/UPDATE/DELETE；
- `target_knowledge_id`: CREATE 必须 null，UPDATE/DELETE 必填 K-ID；
- `workflow_id`: 可选 W-ID/null；若提供必须存在；创建后不可修改；
- `proposed_knowledge`: CREATE/UPDATE 必填完整 Knowledge Proposal；DELETE 必须 null。

Knowledge Proposal 字段：`type`、`title`、`tags`、`evidence_refs`、`content`。CREATE 不接收正式 K-ID、created_at、updated_at；UPDATE 的正式 ID/created_at 从目标对象继承。UPDATE/DELETE 创建时计算并保存目标文件原始字节 SHA-256。CREATE 的正式 K-ID 在 Commit 前分配并持久化，以保证重试复用。

Output：`{candidate: CandidateObject}`，初始 DRAFT。

### 20.2 `update_candidate`

Input：`{id:C-ID, proposed_knowledge: KnowledgeProposal}`。仅 DRAFT 可调用；完整替换提案；不能改变 operation、target、workflow_id、target_version_hash。Output：`{candidate: CandidateObject}`。

### 20.3 `get_candidate`

Input：`{id:C-ID}`。Output：`{candidate: CandidateObject}`，包含 review、commit、result 等完整状态记录。

### 20.4 `get_candidate_batch`

Input：`{ids:C-ID[]}`，1–50 且不重复。Output：统一 Batch，保序。

### 20.5 `list_candidates`

Input：

- `status`：可选 Candidate Status 数组；
- `operation`：可选 CREATE/UPDATE/DELETE；
- `workflow_id`：可选 W-ID；
- `target_knowledge_id`：可选 K-ID；
- `limit`：默认 20；
- `offset`：默认 0。

过滤条件之间 AND。确定性排序默认 `created_at DESC, id ASC`。Output：`{items: CandidateObject[], total, limit, offset, has_more}`。最大 limit 使用统一 `MAX_LIST_LIMIT`。

### 20.6 `submit_candidate_for_review`

Input：`{id:C-ID}`。仅 DRAFT；提交前完成结构性校验、目标存在性和必要 Hash 检查；提交后状态 PENDING_REVIEW，冻结提案。Output：`{candidate: CandidateObject}`。

### 20.7 `review_candidate`

Input：`{id:C-ID, decision: APPROVE|REJECT, comment: string|null}`。仅 PENDING_REVIEW；只允许一次 Review。记录 `reviewed_at`、decision、comment；状态变为 APPROVED 或 REJECTED。Output：`{candidate: CandidateObject}`。

### 20.8 `commit_candidate`

Input：`{id:C-ID}`。仅 APPROVED 或可安全恢复的 COMMIT_FAILED。若已 COMMITTED，幂等返回既有成功结果。执行 Validate → Commit → Verify。

CREATE：正式 ID 已持久化；不存在目标文件则写入；已存在且内容完全匹配则 Verify；不匹配则 `RECOVERY_REQUIRED`。  
UPDATE：重新计算目标 Hash，与 `target_version_hash` 比较；不一致 `TARGET_VERSION_CONFLICT`；原子替换；重试时文件与提案一致可 Verify，不一致不得盲目覆盖。  
DELETE：重算 Hash 并执行业务校验；写 Deletion Record、物理删除 Knowledge 文件、保留 ID Tombstone；重试根据文件/记录状态补齐可证明步骤。

Output：`{candidate: CandidateObject, result:{operation,knowledge_id,committed_at,content_hash}}`。若 Index 更新失败，Commit 仍成功并返回 `INDEX_UPDATE_FAILED` Warning。无法确认操作状态则 `RECOVERY_REQUIRED`，不自动继续。

## 21. Workflow Tools（9）

### 21.1 `create_workflow`

Input：`{type,title,description:null|string,input:object}`。type 必须属于 V1 实际支持的封闭枚举；input 仅结构化业务输入，不含对话历史/推理过程/完整上下文。Output：`{workflow: WorkflowObject}`，初始 PENDING。

V1 具体 Workflow Type 应与实际 Knowledge Retrieval 任务场景一致，不为未实现工作流预设空壳类型。实现前在 `domain/schemas/workflow-types` 中登记实际支持枚举。

### 21.2 `start_workflow`

Input：`{id:W-ID}`。仅 PENDING → RUNNING；首次设置 started_at。已 RUNNING 可按幂等规则返回当前对象。

### 21.3 `wait_workflow`

Input：`{id:W-ID}`。仅 RUNNING → WAITING。不定义 wait_reason 枚举；原因由 Host 自行管理。

### 21.4 `resume_workflow`

Input：`{id:W-ID}`。仅 WAITING → RUNNING；不得重置 started_at。

### 21.5 `complete_workflow`

Input：`{id:W-ID,result:{summary,candidate_ids[]}}`。仅 RUNNING → COMPLETED；写 completed_at。Workflow 完成不要求所有 Candidate 完成。

### 21.6 `fail_workflow`

Input：`{id:W-ID,failure:{code,message,details}}`。仅 RUNNING/WAITING → FAILED；写 completed_at。failure 只在 FAILED 状态存在。

### 21.7 `abort_workflow`

Input：`{id:W-ID}`。允许 PENDING/RUNNING/WAITING → ABORTED；写 completed_at。不自动回滚或删除已创建 Candidate。

### 21.8 `get_workflow`

Input：`{id:W-ID}`。Output：`{workflow: WorkflowObject}`。

### 21.9 `get_workflow_batch`

Input：`{ids:W-ID[]}`，1–50 且不重复。Output：统一 Batch，保序。

---

# 第八部分：日志、安全与诊断

## 22. Execution Log / Audit Log

日志能力全部可关闭：

| 类型 | 默认 | 可否独立关闭 |
|---|---|---|
| Execution Log | 开启 | 可以 |
| Audit Log | 开启 | 可以 |

允许两类日志同时关闭。关闭 Audit Log 意味着放弃相应日志追溯能力；不得因此阻断业务操作。

Noema 不实现日志开关管理、日志目录管理、轮转、归档、清理或保留周期。日志管理完全由 Host/部署运行环境负责。Noema 不在 Repository 建立 `logs/`。Tools 仅在日志开启时产生结构化日志事件。

Execution Log 建议字段：Tool 名称、开始/结束时间、结果、Error Code、耗时。  
Audit Log 建议字段：对象 ID、操作类型、操作前后状态、关键变更摘要、Candidate ID（适用时）、操作时间。  
不得记录完整对话、模型推理过程或不必要敏感内容。

## 23. 安全与信任边界

- Host Agent 可读取必要 Domain Harness 资产。
- Host Agent 不得直接修改正式 Repository。
- 所有正式写入必须经 Tools。
- Tools 必须验证 ID、状态、依赖、Hash 和 Schema。
- 用户确认/授权是 Conditional 能力；涉及删除授权的具体流程必须由 Skill/Host 明确请求，不得假定用户已授权。
- Host 无法提供所需授权交互时，相关删除/敏感工作流不得执行。
- Host 提供的文件路径属于不可信输入：Tool 必须验证文件存在、可读、类型/大小在实现限制内，并防止路径穿越；不得将任意路径当作 Repository 目标。
- Source 输入路径只作为读取输入，不允许通过其覆盖 Repository 内既有对象。
- 不向 Host 返回堆栈、密钥、绝对内部路径或不必要系统信息。
- 错误 details 应结构化且最小化。

## 24. Diagnostics

Diagnostics 是只读诊断，不自动修复、不重建 Index、不重新提取、不更改状态。对象级 Diagnostics 返回：

- `diagnostics[]`：每项至少包含 `severity`（ERROR/WARNING/INFO）、`code`、`message`、`details`；
- `summary.errors`、`summary.warnings`、`summary.valid`。

Repository 级诊断应覆盖 ID Registry、对象文件格式、引用链、Deletion Records、Index 一致性和未完成 Commit 记录。启动时可诊断未完成 Commit，但不得自动执行恢复动作。

---

# 第九部分：上游资产继承与 Phase 0 门禁

## 25. Phase 0：上游资产盘点（强制门禁）

在任何核心实现开始前，必须完成上游资产盘点。盘点以项目实际可获得的上游资料为限：对可获得资产，不得跳过其中有价值的部分，亦不得因为旧架构不适用而整体复制旧系统；对已确认丢失或未被提供的资产，须在盘点记录中登记为不可得并注明负责人决定，不作为继承来源，也不构成阻塞核心实现的理由。

### 25.1 盘点范围

至少检查：

- 上游《Noema的需求》（`Noema的需求.md`，V2.4.x，即原 `noema-spec-v2.4.0.md`）的章节、模块、数据结构和行为契约；
- 旧版《Noema_V1_架构决策与设计基线》及版本历史中保留的历史规格；
- 旧 Knowledge Wiki Repo 中的规则、Skills、Prompts、Schemas、脚本，Notebook/实验文档，以及 Extractor、Resolver、Analyzer、Organizer、Lead、Query 等既有组件：仅在可获得时纳入盘点，其中 Notebook 须逐 Cell 提取而不只看摘要；不可获得时按本节开头的规定登记；
- 依赖、许可证、运行环境、外部服务和平台绑定；
- 可复用测试用例、样例数据、验收标准和失败案例（同样以可获得者为限）。

本项目的盘点结果记录在 `docs/phase0/asset-inventory.md`：Knowledge Wiki Repo、Notebook、既有组件实现、既有测试用例与样例数据均已丢失、未被提供，不纳入继承；可继承的仅是可获得文档中的设计思想与工程决策。

### 25.2 资产继承分类

每项资产必须归入且仅归入以下一类：

1. **Direct Reuse**：可原样复用；
2. **Modified Reuse**：修改后复用；
3. **Reimplement**：保留能力/行为，按 V1 架构重新实现；
4. **Architecture Reference**：仅参考设计思想；
5. **Example Only**：仅作为示例或测试样本；
6. **Exclude**：明确排除，并说明原因。

### 25.3 继承映射表

每项资产记录：资产名称、来源路径或章节（Notebook 资产在其可获得时记录到 Cell）、当前职责、依赖、平台绑定、分类、目标 Domain Harness/Tool/模块、需要修改内容、许可证/合规结论、测试方式、验收标准。

重点映射（上游需求文档中的这些 Agent 角色没有既有实现可供复用，以下只规定其职责在 V1 中的归属）：

- Extractor → Source 确定性文本提取模块（`runtime/extraction.py`）；语义提取由 Host Agent 完成；
- Resolver → Host Domain Skill（`knowledge-retrieval`）中的检索策略辅助，不实现为确定性 Tool；
- Analyzer → Knowledge Analyst 角色/Skill 资产；
- Organizer → 未来 Knowledge Evolution 能力参考，V1 不因此创建空壳 Skill；
- Lead → 旧 Agent 编排职责拆分到 Host Agent/Workflow Guidance，不移植为 Runtime Orchestrator；
- Query → `knowledge-retrieval` Skill 和 `search_knowledge` Tool 的职责映射，确定性检索契约以本文为准。

以上是职责迁移方向，不是对旧组件内部实现质量的预判。既有组件的实现代码已丢失，V1 不存在代码级的 Direct Reuse 或 Modified Reuse；若日后重新获得任何上游代码资产，仍必须按 25.2 分类并经项目负责人确认后才可纳入。

### 25.4 Phase 0 退出条件

Phase 0 必须交付：

- 完整资产清单（可获得资产逐项登记；不可获得资产登记为丢失/未提供并注明负责人决定）；
- 资产分类与继承映射表；
- 平台绑定与外部依赖清单；
- 许可证/合规评估；
- Direct/Modified Reuse 资产的迁移方案；
- Reimplement 资产的功能与测试映射；
- Exclude 清单和理由；
- 资产继承测试计划。

项目负责人确认 Phase 0 结果后，才允许进入核心实现。对可获得资产，未完成盘点不允许以“后续再看”为由跳过；资产丢失不适用该条款，但必须有项目负责人确认的记录。

---

# 第十部分：工程实施与交付

## 26. 技术与实现约束

- 文件化 Repository；不引入 SQLite 或其他数据库。
- 单写者模型；V1 以单进程/单实例方式运行。
- 文件原子写入；多文件操作可恢复但不宣称数据库事务。
- Tool Schema 使用 JSON Schema Draft 2020-12。
- 时间统一使用带时区 ISO 8601。
- Hash 使用 SHA-256。
- Index 为可选派生能力；默认不自动创建。
- 不引入外部网络抓取服务、向量服务、LLM 服务或消息队列。
- 具体编程语言、包管理器和测试框架由实施方案确定，但不得改变上述行为契约。实施前必须提交依赖清单并锁定版本。

## 27. 推荐实施顺序

**Phase 0 — Asset Inventory**  
完成第 25 节门禁。

**Phase 1 — Repository Foundation**  
目录、文件读写、原子替换、单写者、ID Registry、Hash、时间处理、统一错误与日志输出适配。

**Phase 2 — Source / Evidence**  
实现 12 个 Tools、Source 输入类型、提取、Provenance/Locator Schema、依赖校验、逻辑删除和 Diagnostics。

**Phase 3 — Knowledge / Retrieval**  
实现 Knowledge 读取、有效性动态判定、Search 规则、可选 Index 和 Diagnostics。

**Phase 4 — Candidate / Commit**  
实现 Candidate 状态机、Review、Hash Compare、CREATE/UPDATE/DELETE Commit、恢复诊断和 Deletion Records。

**Phase 5 — Workflow**  
实现 Workflow 状态机及 9 个 Tools。

**Phase 6 — Domain Harness**  
交付 Constitution、Rules、Knowledge Retrieval Skill、两个 Logical Roles、Workflow Guidance、Schemas、Prompts。

**Phase 7 — Host Contract / WorkBuddy Adapter**  
实现 Capability Manifest、七个契约领域映射、Repository 写保护和 Conformance Tests。

**Phase 8 — End-to-End Validation**  
完成全链路测试、恢复测试、Host 验收、文档和发布包。

实施顺序可在不改变依赖关系的前提下微调；不得先实现 Host 特有逻辑再反向定义 Domain Contract。

## 28. 测试分层

### 28.1 Schema Tests

- 每个 Tool Input/Output Schema 可加载；
- 必填、类型、枚举、格式、范围和 `additionalProperties:false` 有正反例；
- Success/Failure/Warning/Batch/Pagination Schema 完整；
- 各领域 ID 前缀校验。

### 28.2 Repository Tests

- ID 唯一、删除不复用；
- Registry 原子更新、损坏拒绝分配、重建范围完整；
- 临时文件写入/校验/原子替换；
- 并发写串行化；
- 查询不读到半写文件；
- 文件 Hash 一致性。

### 28.3 Domain Tests

- Source 三种输入模式互斥；
- Extraction 失败不影响 Source 创建；
- Evidence 至少一条 Provenance，Locator 结构与 Source 类型匹配；
- Knowledge 动态有效性、重复 refs 和失效依赖；
- Search 所有匹配、过滤和排序规则；
- Candidate 状态、Review 单次、One Candidate One Change；
- Workflow 合法/非法状态转换；
- 删除依赖检查和 Warning。

### 28.4 Commit/Recovery Tests

必须模拟进程在各关键阶段中断：

- CREATE：ID 分配后、写文件中、写入后、Verify 前后；
- UPDATE：Hash 检查后、原子替换前后、Verify 前后；
- DELETE：Deletion Record 写入前后、文件删除前后、Verify 前后；
- 重复 commit；
- 目标 Hash 冲突；
- 目标文件存在但内容不匹配；
- Registry 损坏；
- 无法确认的多文件状态必须停止自动恢复。

### 28.5 Host Conformance Tests

覆盖 Asset Loading、Rule Preservation、Tool Contract、Context Isolation、Workflow Continuity、Repository Protection、Interaction 和 Capability Reporting。

### 28.6 End-to-End Tests

至少验证：

1. 创建 Source → 创建 Evidence → 创建 Candidate CREATE → Review → Commit → Search；
2. Candidate UPDATE → Hash Compare → Commit → Search；
3. Candidate DELETE → Deletion Record → Knowledge 文件删除 → Verify；
4. Evidence/Source 删除准入、依赖阻断和失效引用 Warning；
5. Workflow 创建、启动、等待、恢复、完成/失败/中止；
6. Index 不存在时 Markdown 扫描检索；Index 存在但更新失败时 Commit 仍成功；
7. Host 不具备 Required/Conditional 能力时正确拒绝执行。

## 29. V1 验收标准

V1 只有在以下条件全部满足后才能标记完成：

- Phase 0 资产盘点和继承映射已确认；
- 所有 33 个 Tools 已实现并符合契约；
- 每个 Tool 有 Input/Output JSON Schema；
- 统一 Envelope、错误码、Warning、Batch 和 Pagination 测试通过；
- 五类 ID Registry 唯一且恢复安全；
- Source/Evidence/Knowledge 文件结构符合本文；
- Knowledge 有效性动态判断正确；
- Search 匹配、过滤、排序和分页规则全部通过；
- Candidate 是 Knowledge 唯一写入入口；
- CREATE/UPDATE/DELETE Commit 的 Hash、原子写入、Verify、幂等和恢复测试通过；
- Workflow 状态机测试通过；
- 删除记录、逻辑/物理删除语义符合本文；
- Index 可缺省、可重建、非权威；
- Execution/Audit Log 可独立关闭且两者均可关闭；
- WorkBuddy Reference Adapter 通过 Host Conformance；
- Repository 保护有效，Host 无法绕过 Tools 修改正式数据；
- 文档、依赖锁定、测试报告和发布资产齐全。

---

# 第十一部分：GLM 实施交付要求

## 30. 实施模型的职责与限制

GLM 5.4/5.3 是代码实施模型，不是 Host Agent。其任务是按本文完成资产盘点、代码实现、测试、文档和问题报告。

GLM MUST：

- 先执行 Phase 0，不得跳过；
- 将本文转化为可追踪实现任务和测试用例；
- 每阶段报告已完成内容、测试结果、未完成项和偏差；
- 遇到规格冲突先报告，不自行改变领域语义；
- 不以“简化实现”为由删除 Hash Compare、Candidate 唯一写入、单写者、原子替换、Deletion Record 或 Host 写保护；
- 所有 Tool Schema 和测试作为代码交付的一部分；
- 对尚未固定的实现细节给出明确决定和理由。

GLM MUST NOT：

- 把 WorkBuddy 机制写进 Domain Layer；
- 把 GLM 模型当作 Host Agent；
- 恢复独立 Runtime API 层或 Tool Gateway；
- 增加数据库、队列、分布式锁、异步 Commit Worker；
- 将 Index 作为 Knowledge 权威数据；
- 在启动时自动执行未完成 Commit 恢复；
- 在关闭日志时阻断业务；
- 绕过 Candidate 修改 Knowledge。

## 31. 必须交付的工程资产

1. `domain/` 完整 Domain Harness；
2. `tools/` 全部 33 个 Tools；
3. 所有 Tool Input/Output JSON Schema；
4. `adapters/host-contract/` 通用 Host Contract；
5. `adapters/workbuddy/` Reference Adapter；
6. `runtime/` Repository、ID、校验、诊断、日志输出和 Index 模块；
7. `data/` 初始化结构与样例数据（不提交真实私有资料）；
8. Phase 0 资产盘点清单与继承映射；
9. 自动化测试、故障注入和恢复测试；
10. 依赖清单与锁定文件；
11. 安装、配置、运行、备份和恢复说明；
12. Host Conformance 报告；
13. V1 验收报告和已知限制清单。

## 32. 允许实施者确定的细节

以下内容可由实施者提出方案并在实施记录中固定，不得改变架构语义：

- 编程语言、包结构和内部函数拆分；
- 文件命名细节（必须稳定且可逆映射）；
- 具体 JSON Schema 文件拆分方式；
- Tool 具体超时时限；
- `MAX_LIST_LIMIT` 的具体值（必须统一、配置固定并有边界测试）；
- Source 支持的媒体类型白名单和最大输入文件大小；
- 确定性文本提取组件的选择；
- Execution/Audit Log 的外部输出适配方式；
- WorkBuddy 的具体注册、调用和文件访问机制。

实施者不得自行确定或改变：对象字段语义、状态机、ID 规则、删除语义、Evidence/Knowledge 有效性、Search 匹配/排序、Candidate Commit/恢复边界、Host Contract 七领域和 Required 能力、日志可关闭原则。

---

# 附录 A：V1 核心不变量

1. Domain Agent ≠ Host Agent ≠ Implementation Model。
2. Noema Domain Layer Host-neutral；Host Adapter 不改变领域语义。
3. V1 一个完整 Knowledge Retrieval Skill。
4. V1 两个 Logical Roles：Knowledge Researcher、Knowledge Analyst。
5. Tools 是唯一领域操作实现和暴露单元；无独立 Runtime API 层。
6. 正式 Repository 所有写入经 Tools。
7. 五个 ID 命名空间，永久唯一、删除不复用。
8. Source 原始内容不可变；Extraction 可重建。
9. Evidence 只关联一个 Source；至少一条 Provenance；创建后不可修改。
10. Knowledge Markdown 是唯一权威数据源；有效性动态判断。
11. Knowledge 写入唯一入口是 Candidate。
12. One Candidate = One Knowledge Change。
13. UPDATE/DELETE 强制目标文件 SHA-256 Hash Compare。
14. Candidate Commit 同步 Validate → Commit → Verify；不自动恢复未完成 Commit。
15. Workflow 只是任务状态记录，不是 Workflow Engine。
16. 删除依赖只阻断有效依赖，不级联修改。
17. Source/Evidence 逻辑删除；Knowledge 物理删除并保留 Deletion Record/Tombstone。
18. Index 可缺省、可重建、非权威。
19. 单写者、写操作串行化、原子文件替换。
20. Execution Log 和 Audit Log 默认开启但均可独立关闭，也允许全部关闭；日志管理外置。
21. WorkBuddy 是 Reference Host，不是 Domain Layer 依赖。
22. Phase 0 上游资产盘点是核心实现前置门禁，范围以可获得的上游资产为限。

# 附录 B：实施前必须显式固定的有限参数

这些不是架构开放问题，而是实现参数。实现者应在代码实现前形成配置决议并加入测试：

- `MAX_LIST_LIMIT`：候选列表分页最大 limit；
- Source 输入最大文件大小、支持 MIME 类型；
- 各 Tool 执行超时时限；
- 日志事件的具体字段序列化格式和外部输出通道；
- WorkBuddy Adapter 的能力探测与工具注册细节。

固定这些参数不得改变本文的行为语义。

---

**文档结束 — Noema V1 Architecture Finalization Specification 1.1.0**

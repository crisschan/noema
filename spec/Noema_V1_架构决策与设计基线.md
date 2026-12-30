# Noema V1 架构决策与设计基线

> 文档状态：讨论结果汇总  
> 汇总日期：2026-12-29  
> 适用范围：Noema V1  
> 说明：本文汇总当前讨论中已经确认的架构决策（ADR-001 至 ADR-042），以及已形成并获认可的 Source Management V1、Evidence Management V1 设计基线。ED-001 至 ED-007 为当前已确认的 Evidence 设计决策；尚未讨论或尚未确认的事项单独列出，不视为已决策。

---

## 1. 项目定位与总体原则

Noema 是寄生于 Client Agent（例如 CodeBuddy、Claude Code、Codex）的知识工程系统。Noema 不重建 Agent，而是为 Host Agent 提供知识对象管理、知识治理、持久化、溯源和确定性检索能力。

核心责任边界：

- **Noema Runtime**：负责知识对象、文件、元数据、引用关系、生命周期、治理流程和确定性检索。
- **Host Agent**：负责用户意图理解、资料获取、复杂文档理解、知识加工、语义检索策略和结果综合。
- Noema 不重复建设 Host Agent 已具备的通用认知能力。
- V1 优先保证简单、可靠、可落地，不为不确定的未来需求提前建设复杂基础设施。

## 2. 已确认的架构决策

### ADR-001：File-based Knowledge Repository

- V1 不使用 SQLite。
- V1 不使用 SQLite FTS5。
- V1 不使用向量数据库。
- Markdown 是知识数据唯一权威来源（Source of Truth）。
- JSON 是辅助、可重建的 Derived Index。
- 文件系统承担持久化。
- 不依赖关系数据库。
- 后续根据规模和检索需求再评估专业组件。
- `sqlite-database.md` 删除；其中若有可复用领域约束，迁移到相应 Repository 规范，不保留过时的 SQLite 设计。

### ADR-002：最小知识领域模型

- 核心对象为 Source、Evidence、Knowledge。
- 实际引用链为 `Knowledge → Evidence → Source`。
- `Fact`、`Synthesis`、`Concept`、`Method`、`Experience`、`Rule` 等是 Knowledge Type，不是独立数据模型。
- Evidence 与 Source、Knowledge 有引用关系：
  - 一个 Evidence 只引用一个 Source。
  - 一个 Evidence 可以被多个 Knowledge 使用。
  - 一个 Knowledge 可以引用多个 Evidence。
- Knowledge Type 共用统一存储、生命周期和治理流程。
- Metadata 统一，正文结构按类型灵活。
- V1 不建立复杂知识图谱或本体。

### ADR-003：Runtime 对象与职责

- `Workflow`：任务执行容器，管理任务当前进度。
- `Candidate`：知识变更单元。
- `Promotion`：Candidate 生命周期内的审核、批准/拒绝、Commit 和验证操作，不独立建设状态机或持久化子系统。
- Workflow、Candidate、Promotion 职责分离，但不建立三个平行复杂系统。
- 一个 Workflow 可以产生多个 Candidate。
- 一个 Candidate 只能属于一个创建它的 Workflow。
- 一个 Candidate 只修改一个 Knowledge：`One Candidate = One Knowledge Change`。
- Candidate 是所有正式 Knowledge 写入的唯一入口；Distillation 和 Knowledge Evolution 都必须生成 Candidate，不能绕过 Promotion 直接修改正式 Knowledge。
- Candidate 支持 `CREATE`、`UPDATE`、`DELETE`。
- UPDATE Candidate 保存完整 proposed content 和目标 Knowledge 当前 Hash；DELETE Candidate 记录目标文件和 Hash。
- Candidate 审核批准与 Commit 是不同阶段。
- Candidate 最小状态：
  - `DRAFT`
  - `PENDING_REVIEW`
  - `APPROVED`
  - `REJECTED`
  - `COMMITTED`
  - `COMMIT_FAILED`
- Workflow 轻量状态：
  - `PENDING`
  - `RUNNING`
  - `WAITING`
  - `COMPLETED`
  - `FAILED`
  - `ABORTED`
- `WAITING` 可用于等待用户输入或审核；恢复后回到 `RUNNING`。Workflow Stage 是执行阶段，不是状态。
- V1 不做 Commit Queue、Commit Worker、独立 Promotion 状态机/队列、分布式租约锁、多 Candidate 原子提交、多级审批、Workflow DAG、自动 Conflict Resolution、复杂 Revision 系统或独立 Recovery Engine。
- Commit 使用简单同步流程：Approve → Validate → Commit → Verify。
- 保留必要的临时文件/原子替换、Hash 检查、单写者和操作记录。
- Review Grant 不做强人机责任分离；按本地单用户可信进程模型记录审核操作，不证明真实人类认真审核。
- Runtime 不建设通用工作流引擎或事务提交系统。

### ADR-004：V1 接受的安全与 Host 约束

1. **Host-first 责任边界**：Runtime 仅保证自身工具、数据和状态操作，不保证 Host 全部认知正确；不建设完整知识质量评测。
2. **Data Egress Policy**：V1 不实现数据脱敏机制，不建设独立 Egress Policy，不承诺 Host 端到端脱敏。
3. **Host 身份与人工审核**：采用本地单用户可信进程模型；不做 Host 品牌身份认证或安全认证；Review Grant 作为审核操作记录，不证明真实人类审核。

### ADR-005：Source、Evidence、Knowledge 的关系与存储

- Source：原始知识来源，保存原始文件及元数据。
- Evidence：可引用的证据单元，独立存储，保存证据片段和来源定位。
- Knowledge：经加工整理、治理后的正式知识。
- Evidence 同时保存证据内容和 Source 定位信息。
- Knowledge 通过 Evidence ID 引用证据。
- 一个 Evidence 可被多个 Knowledge 引用；一个 Knowledge 可引用多个 Evidence。
- V1 不做知识图谱、复杂本体、图数据库或复杂 Evidence 生命周期管理。

### ADR-006：Knowledge ID 永久唯一性

- Knowledge ID 一经分配，永久不再重复使用，即使对应 Knowledge 已删除。
- Knowledge ID 在 Repository 的 Knowledge 命名空间内唯一。
- 标题修改、文件移动、类型调整不影响 ID。
- ID 分配和删除 ID 记录方式（墓碑/Registry）留待 Repository 细节设计。

### ADR-007：Knowledge 删除策略

- Knowledge 删除通过 Candidate 的 `DELETE` 操作完成。
- 删除前必须审核批准。
- Commit 检查目标 Knowledge Hash，防止误删已变化文件。
- Commit 成功后物理删除正式 Knowledge 文件。
- 保留必要删除记录：Knowledge ID、原文件位置、原始 Hash、删除时间、Candidate 信息。
- 删除后的 Knowledge 不参与正常 Retrieval。
- Knowledge ID 永久保留，不复用。
- 不建设回收站、软删除、自动恢复或独立垃圾回收子系统。

### ADR-008：Knowledge 更新策略

- UPDATE 采用完整内容替换（Full Replacement），不采用字段级 Patch 或局部更新。
- Candidate 保存完整 proposed Knowledge 内容和目标 Knowledge 原始 Hash。
- 审核时展示 Diff；Diff 仅用于审核，不作为 Commit 执行载体。
- Commit 前再次检查原始 Hash，防止覆盖并发修改。
- Commit 将完整 proposed content 写入正式 Knowledge 文件。

### ADR-009：Knowledge 版本管理策略

- V1 不建设 Knowledge 版本控制，不保留历史版本。
- 正式 Knowledge 文件只保存当前有效内容。
- UPDATE 后旧内容不作为历史版本保存。
- 不建设 Revision、Version、History 等独立机制，不建设 `knowledge/history/`。
- 不提供历史版本查询或恢复能力。
- Candidate 在审核和 Commit 期间保存 proposed content；Commit 后 Candidate 内容是否清理，尚未决定。

### ADR-010：Knowledge Metadata 原则

- 所有 Knowledge 使用统一 Markdown Frontmatter。
- 公共 Metadata 规范统一，不同 Knowledge Type 可有少量专属 Metadata。
- 正文结构由 Knowledge Type 决定，不强制统一模板。
- Metadata 服务于识别、检索、治理和溯源，不建设复杂知识本体。

### ADR-011：Knowledge 公共 Metadata 字段

| 字段 | 必填 | 说明 |
|---|---:|---|
| `id` | 是 | Knowledge 永久唯一标识 |
| `type` | 是 | Knowledge Type |
| `title` | 是 | 知识标题 |
| `tags` | 否 | 主题标签 |
| `created_at` | 是 | 创建时间 |
| `updated_at` | 是 | 最近更新时间 |
| `evidence_refs` | 否 | 关联 Evidence ID |

- Knowledge Type 可定义少量专属 Metadata。
- Source 通过 Evidence 间接追溯，不在 Knowledge Metadata 中重复维护。

### ADR-012：Evidence 身份与存储规范

- Evidence 使用永久唯一 ID，删除后不复用。
- 每个 Evidence 一个独立 Markdown 文件。
- 公共字段及结构由 Evidence Management V1 Schema 进一步明确：`id`、`source_ref`、`evidence_type`、`extraction_method`、`created_at`、`status`；正文分为 Content 与 Provenance。每个 Provenance 必须包含一个 Locator。
- Evidence 采用稳定 ID、独立 Markdown 和统一 Frontmatter。

### ADR-013：三类对象独立 ID 命名空间

- Source、Evidence、Knowledge 各自独立永久唯一 ID 命名空间。
- 前缀分别为 `S-`、`E-`、`K-`。
- 数字序号可以相同，例如 `S-000001`、`E-000001`、`K-000001`。
- ID 在同类型内部唯一，创建后永久不复用。
- 使用类型化引用：`source_ref`、`evidence_refs`。

### ADR-014：Source 不可变快照

- Source 创建后，来源内容不可变。
- 来源内容变化或重新导入形成实质不同内容时，创建新 Source ID，不覆盖旧 Source。
- 原 Evidence 继续引用原 Source，不自动迁移。
- 新 Source 可以产生新 Evidence。
- 不建设 Source 版本控制。
- Source 内容不可变不意味着所有元数据都不可修改；元数据描述字段和可重建提取产物另行管理。
- Source 目录建议包含 `source.yaml`、原始文件、可选 `extracted.md`；原始文件是来源依据，提取文本是可重建产物。

### ADR-015：Evidence 不可变

- Evidence 创建后不可修改证据正文、`source_ref` 和 `locator`。
- 发现证据错误或需要替换时，创建新的 Evidence，不编辑旧对象。
- 原 Knowledge 对 Evidence 的引用不会自动改变。
- 替换 Knowledge 所引用的 Evidence，必须通过 Knowledge Candidate UPDATE 完成。
- Evidence 内容不可变，生命周期状态可变。

### ADR-016：Evidence 删除与状态管理

- V1 支持 Evidence 删除，但采用逻辑删除，不物理删除文件。
- 保留 Evidence 文件和永久 ID，状态标记为 `DELETED`。
- 正常 Retrieval 不返回已删除 Evidence。
- 保留现有 Knowledge 引用关系，供后续处理。
- Evidence 的正文、Source linkage 和 locator 保持不可变，生命周期状态可变。
- 状态包括 `ACTIVE`、`DELETABLE`、`DELETED`；`DELETABLE` 准入规则见 ADR-021、ADR-022。

### ADR-017：Source 删除与状态管理

- Source 支持逻辑删除，原始文件和 Source 记录保留。
- Source 状态为 `ACTIVE` / `DELETABLE` / `DELETED`。
- Source ID 保留，永久不复用。
- 原始内容不可变。
- 不自动删除关联 Evidence，不自动修改引用这些 Evidence 的 Knowledge。
- 保留引用关系以供完整性检查和治理。

### ADR-018：Knowledge 生命周期

- Knowledge 不设置 `ACTIVE` / `DELETED` 状态字段。
- 正式 Knowledge 文件存在，代表 Knowledge 存在；文件删除则代表正式对象删除。
- 删除必须通过已批准的 DELETE Candidate。
- Commit 后物理删除 Knowledge 文件。
- 单独保留必要删除记录（ID、原文件位置、Hash、时间、Candidate 信息）。
- 不建设软删除和版本控制。

### ADR-019：领域对象变更入口与治理边界

- Runtime 统一管理 Source、Evidence、Knowledge 三类对象。
- Candidate 只管理 Knowledge Change，不是通用 CRUD 事务机制。
- Source：导入创建；不原地更新，来源变化创建新对象；逻辑删除。
- Evidence：创建；不原地修改，变化创建新对象；逻辑删除。
- Knowledge：CREATE / UPDATE / DELETE 全部通过 Candidate。
- Source / Evidence 不强行套 Candidate 模型。

### ADR-020：Source / Evidence 创建无需独立人工审核

- Source 导入后直接进入 `ACTIVE`。
- Evidence 创建后直接进入 `ACTIVE`。
- Source / Evidence 创建不需要独立人工审核流程。
- Source / Evidence 删除由 Runtime 管理，不经过 Candidate。
- Knowledge 审核通过 Candidate。
- Evidence 必须引用一个存在的 Source；已删除 Source 是否允许创建新的 ACTIVE Evidence，需结合依赖规则执行，具体准入细节尚待明确。

### ADR-021：Source / Evidence 删除准入机制

- Source / Evidence 只有通过全部依赖检测后，才可进入 `DELETABLE`。
- 存在有效下游依赖时，不能标记为 `DELETABLE`。
- 通过依赖检测后，允许标记为 `DELETABLE`。
- 人工 Review 后按需决定是否执行删除。
- 不自动删除下游对象。
- 删除前必须重新检测依赖，防止检测后依赖变化。
- 该机制是删除准入机制，不是简单提示后仍允许删除。

### ADR-022：删除资格持久化

- `DELETABLE` 是持久化状态，但不是永久删除许可。
- Runtime 完成完整依赖检测后，持久化更新状态为 `DELETABLE`。
- 记录检测时间和必要检测信息。
- 人工 Review 后才可执行删除。
- 删除前 Runtime 重新进行依赖检测。
- 如出现新有效依赖，取消 `DELETABLE`，恢复 `ACTIVE`。
- 删除成功后标记 `DELETED`。
- `DELETABLE` 仅用于 Source / Evidence，Knowledge 无此状态。

### ADR-023：引用完整性与 Retrieval 有效性规则

- Knowledge 引用 DELETED Evidence 时，必须明确说明 Evidence 已删除。
- Evidence 引用 DELETED Source 时，必须明确说明 Source 已删除。
- 对完整链路 `Knowledge → Evidence → Source` 进行检查。
- 不自动修改原引用、不自动删除下游对象。
- Retrieval 只返回有效 Knowledge。
- 有效性至少要求：
  - Knowledge 文件存在且 Metadata 合法；
  - 所有被引用 Evidence 存在且为 ACTIVE；
  - 所有 Evidence 的 Source 存在且为 ACTIVE。
- 无效 Knowledge 不进入正常 Retrieval，但保留文件和引用关系。
- Runtime 能报告具体失效对象及原因。

### ADR-024：Knowledge Evidence 引用非强制原则

- `evidence_refs` 可选。
- 没有 Evidence 引用的 Knowledge，允许进入正常 Retrieval，前提是文件和 Metadata 合法。
- 存在 Evidence 引用时，必须检查完整依赖链。
- 任何 Evidence 或 Source 缺失、已删除，均判定为依赖失效。
- 依赖失效的 Knowledge 不进入正常 Retrieval，但保留原文件和引用关系。
- Runtime 必须报告失效对象及原因。

### ADR-025：Knowledge 有效性动态判定

- Knowledge Frontmatter 不增加 `valid` / `invalid` 字段。
- Knowledge 有效性基于当前对象与依赖关系动态计算。
- Retrieval 执行时进行有效性判断。
- Source 或 Evidence 状态变化后，后续判断反映最新状态。
- 可记录检测结果，但诊断记录不是 Knowledge 权威状态。

### ADR-026：Source / Evidence 不直接参与正常 Retrieval

- Knowledge 是 V1 正常 Retrieval 的唯一搜索对象。
- Source 和 Evidence 不直接作为正常检索结果返回。
- Source 和 Evidence 作为 Knowledge 的溯源依据，在需要解释、验证或追溯时关联读取。
- 原始资料检索作为未来可扩展能力，不纳入 V1 Knowledge Retrieval。

### ADR-027：Retrieval 返回结构

- 默认返回 Knowledge 核心信息：`id`、`type`、`title`、`tags` 和正文内容。
- 支持按需展开溯源信息：Evidence ID、Evidence 内容摘要、Source ID 和来源定位信息。
- 正常检索不默认展开完整证据链。
- 溯源信息通过关联读取获取，不改变 Knowledge 是唯一正常检索对象的原则。

### ADR-028：Retrieval 失效知识诊断能力

- 正常 Retrieval 只返回有效 Knowledge。
- 提供独立诊断查询能力，发现被过滤的无效 Knowledge。
- 诊断结果说明具体失效原因，例如：
  - Evidence 不存在或已删除；
  - Source 不存在或已删除；
  - Knowledge Metadata 不合法。
- 无效 Knowledge 不作为正常知识结果返回，只返回诊断信息。
- 诊断信息不改变 Knowledge 权威状态，也不自动修复引用关系。

### ADR-029：Retrieval 检索策略与 Host Agent 能力复用

- V1 提供基础关键词检索。
- 支持对 `title`、`tags` 和正文内容进行关键词匹配。
- 支持多个关键词组合检索。
- 先过滤无效 Knowledge，再进行正常结果匹配。
- 不引入向量数据库、Embedding、Reranker 或复杂语义检索。
- Host Agent 负责复杂语义理解、查询意图识别、查询改写、多轮检索、结果综合和业务相关性判断。
- Host Agent 可以多次调用 Noema Retrieval，但不能绕过 Runtime 有效性检查，将无效 Knowledge 当作正式知识返回。
- Noema 做知识管理与确定性检索，Host Agent 做智能检索与认知推理。

### ADR-030：Knowledge Index 定位

- JSON Index 是检索加速用的派生数据，不是知识事实来源。
- Index 可随时删除并从 Knowledge Markdown 重建。
- Index 与 Markdown 不一致时，以 Markdown 为准。
- V1 只建设 Knowledge Index，暂不建设 Source、Evidence 检索索引。

### ADR-031：Knowledge Index 更新机制

- Knowledge CREATE / UPDATE / DELETE Commit 成功后，在 Index 已存在的前提下同步更新 Index。
- Index 更新失败不回滚已成功的 Knowledge Commit。
- Runtime 提供全量重建能力，以 Knowledge Markdown 为唯一数据源。
- Index 不可用时，Retrieval 可退化为 Markdown 扫描；无法退化或恢复时明确报告异常。
- 不引入分布式事务或复杂一致性机制。

### ADR-032：Knowledge Index 一致性检查

- 检查 Index 是否包含全部应参与检索的 Knowledge。
- 检查 Knowledge ID、文件路径及必要 Metadata 是否与 Markdown 一致。
- 检查是否存在指向已删除或不存在文件的记录。
- 发现不一致时，通过全量重建修复，不建设复杂增量修复机制。
- Index 校验与全量重建复用 Repository 扫描逻辑。

### ADR-033：Knowledge Index 可选机制

- Index 是可选的性能优化组件，不是 Repository 的必要组成部分。
- 用户主动决定是否构建 Index。
- Index 不存在时，Knowledge 正常 CRUD，Retrieval 直接扫描 Markdown。
- Index 存在时，用于加速检索。
- Index 不可用时，退化为 Markdown 扫描，不影响核心功能。
- Runtime 不自动创建或重建 Index。
- 仅当 Index 已存在时，Knowledge Commit 才同步更新它。
- 一致性检查和全量重建均由用户主动触发。
- Index 不存在不应阻断 Repository 正常运行。

### ADR-034：Knowledge Commit 与 Index 更新解耦

- Knowledge Commit 是权威数据提交，Index 更新是派生数据维护。
- Index 更新失败不回滚 Knowledge Commit。
- Runtime 记录异常并向调用方报告。
- Index 恢复前，Retrieval 退化为 Markdown 扫描。
- 通过用户主动执行一致性检查和全量重建恢复。
- 不建设事务队列、重试 Worker 或独立故障恢复子系统。

### ADR-035：Retrieval 过滤与排序策略

- 先检查 Knowledge 文件及 Metadata 合法性。
- 再检查 Evidence → Source 完整依赖链。
- 无效 Knowledge 不进入正常检索结果。
- 对有效 Knowledge 执行关键词匹配。
- 排序优先级为：Title > Tags > 正文。
- V1 不固化复杂评分模型和权重。
- Host Agent 可在检索结果基础上进行语义理解、二次筛选和综合推理。

### ADR-036：Retrieval 结果数量控制

- 支持 `limit` 参数，由调用方指定最多返回数量。
- 默认 `limit = 10`。
- 暂不建设复杂分页游标和跨页会话状态。
- 结果超过 limit 时返回 `has_more`。
- 后续由 Host Agent 决定是否继续检索。

### ADR-037：Retrieval 支持 Knowledge Type 过滤

- 支持可选 `type` 参数。
- 支持单个或多个 Knowledge Type。
- 不指定时检索全部类型。
- Type 过滤基于 Knowledge Metadata，不引入额外检索机制。

### ADR-038：Tags 采用自由标签机制

- Tags 是 Knowledge 的可选 Metadata。
- V1 采用自由标签，不建设受控词表。
- 不建设 Tag Registry。
- 不强制标签层级、同义词管理或标签审批。
- Retrieval 支持 Tags 精确过滤。

### ADR-039：Tags 基础规范化规则

- 支持中文和英文标签。
- 英文标签统一使用小写。
- 去除首尾空格。
- 同一 Knowledge 内不允许重复 Tag。
- 不自动合并同义词。
- 不进行模糊匹配。

### ADR-040：Tags 多值过滤语义

- 支持 `ANY`（OR）：匹配任意一个指定 Tag。
- 支持 `ALL`（AND）：必须匹配全部指定 Tag。
- 默认采用 `ANY`。
- 由 Host Agent 根据检索意图选择过滤模式。

### ADR-041：Type 与 Tags 组合过滤规则

- 多个 Type 之间采用 OR。
- 多个 Tags 根据 `tag_match` 采用 ANY（OR）或 ALL（AND）。
- Type 与 Tags 之间采用 AND。
- 不指定 Type 或 Tags 时，不施加对应过滤条件。

### ADR-042：Evidence 的定义与粒度

- Evidence 定义为能够独立引用、并可用于支撑一个或多个 Knowledge 中具体观点的**完整论据**。
- Evidence 不等同于机械截取的任意原文片段；其内容应保留足以理解和验证该论据的必要上下文。
- Evidence 也不以完整章节或整份资料作为默认粒度；只有当该资料单元本身构成一个边界清晰、可独立引用的完整论据时，才适合作为一个 Evidence。
- Evidence 保存证据内容及其 Source 定位信息；Locator 用于回到原始资料核验。
- Knowledge 保存经加工形成的知识结论，并通过 `evidence_refs` 引用相关 Evidence。
- 一个 Evidence 可以支持多个 Knowledge；一个 Knowledge 可以引用多个 Evidence。
- Evidence 的粒度应以“能否独立理解、引用和验证”为判断标准，而不是固定的字数、段落数或页面数。

---

## 3. Repository 结构基线

当前已同意的目录方向：

```text
noema/
├── .noema/
│   ├── config.yaml
│   ├── indexes/
│   │   └── knowledge-index.json
│   └── runtime/
│       ├── workflows/
│       └── candidates/
├── sources/
│   ├── S-000001/
│   │   ├── source.yaml
│   │   ├── original.pdf
│   │   └── extracted.md
│   └── S-000002/
├── knowledge/
│   ├── concepts/
│   ├── facts/
│   ├── methods/
│   ├── experiences/
│   ├── synthesis/
│   └── rules/
├── evidence/
│   ├── E-000001.md
│   └── E-000002.md
└── README.md
```

目录原则：

- `.noema/` 保存内部运行数据、索引和配置。
- `sources/` 保存来源原始资料及元数据；不强制所有 Source 转为 Markdown。
- `knowledge/` 保存正式 Knowledge，一个 Knowledge 一个 Markdown 文件。
- `evidence/` 保存独立 Evidence Markdown 文件。
- Candidate 位于 `.noema/runtime/candidates/`，可包含 `candidate.yaml`、`proposed.md`、`review.yaml` 等。
- Workflow 位于 `.noema/runtime/workflows/`，可包含 `workflow.yaml` 和可选 artifacts。
- Index 位于 `.noema/indexes/`，是可删除、可重建的派生数据。
- Knowledge 物理目录按 Knowledge Type 分类；主题通过 Tags 和 Index 管理。
- `proposed.md` 与正式 Knowledge 使用相同格式，Commit 可直接写入正式目录。

---

## 4. Source Management V1 设计基线

本节是本轮讨论形成并获认可的设计基线。它是对既有 ADR 的具体化，不代表每个实现字段和文件格式都已冻结。

### 4.1 Source 定位

Source 是 Noema 知识体系中的原始资料对象。

职责：

1. 保存原始资料快照。
2. 保存资料来源信息和基本元数据。
3. 保证原始资料快照不可变。
4. 为 Evidence 提供可定位、可追溯的来源依据。
5. 管理 Source 生命周期。

不负责：

- 判断资料是否具有知识价值。
- 将资料直接转化为 Knowledge。
- 承担知识审核。
- 建设通用文档解析和内容理解引擎。
- 直接参与正常 Knowledge Retrieval。

### 4.2 导入入口

V1 建议支持三类导入入口：

| 导入方式 | 输入 | 处理方式 |
|---|---|---|
| 文件导入 | 本地文件 | 保存原始文件 |
| 网页导入 | URL 对应网页内容 | Host Agent 获取内容，Noema 保存快照 |
| 文本导入 | 用户提供的文本 | 保存为原始 TXT 或 Markdown 文件 |

职责边界：

- Host Agent 负责网页访问、内容获取及必要的内容理解。
- Noema Runtime 负责接收内容、分配 Source ID、保存快照、记录元数据和管理生命周期。
- Noema Runtime 不建设独立网络爬虫或通用网页采集引擎。

### 4.3 文件类型与提取

V1 建议优先支持：

| 类型 | 扩展名 | 原始文件保存 | 文本提取 |
|---|---|---:|---:|
| PDF | `.pdf` | 是 | 支持 |
| Word | `.docx` | 是 | 支持 |
| PowerPoint | `.pptx` | 是 | 支持 |
| Excel | `.xlsx` | 是 | 支持 |
| Markdown | `.md` | 是 | 直接读取 |
| 纯文本 | `.txt` | 是 | 直接读取 |
| HTML | `.html` | 是 | 支持 |

其他文件类型可先作为原始附件保存，但不承诺 V1 文本提取能力。

原始文件保存成功不代表文本提取必须成功。提取失败只产生 Warning，不应导致原始 Source 导入失败。

### 4.4 Source 存储结构

```text
sources/
├── S-000001/
│   ├── source.yaml
│   ├── original.pdf
│   └── extracted.md
├── S-000002/
│   ├── source.yaml
│   ├── original.docx
│   └── extracted.md
└── S-000003/
    ├── source.yaml
    └── original.md
```

文件职责：

| 文件 | 职责 | 权威性 |
|---|---|---|
| `source.yaml` | Source 元数据 | 元数据权威来源 |
| `original.*` | 原始资料快照 | 原始内容权威来源 |
| `extracted.md` | 提取后的文本 | 派生产物，可重建 |

`extracted.md` 不要求必须存在。不得将所有原始资料强制转换为 Markdown，以免丢失原始文件结构、格式或内容信息。

### 4.5 Source Metadata 建议

以下是建议的 V1 初始字段草案，具体 schema 尚可在实现阶段细化：

```yaml
id: S-000001
title: 软件测试技术实践指南
source_type: file

original_filename: testing-guide.pdf
media_type: application/pdf

source_uri: null
content_hash: sha256:xxxxxxxx

created_at: 2026-12-29T10:00:00Z

status: ACTIVE
```

| 字段 | 建议必填 | 说明 |
|---|---:|---|
| `id` | 是 | Source 永久唯一 ID |
| `title` | 是 | 资料标题 |
| `source_type` | 是 | `file`、`web`、`text` |
| `original_filename` | 是 | 原始文件名 |
| `media_type` | 是 | MIME 类型 |
| `source_uri` | 否 | 原始网页 URL 或来源地址 |
| `content_hash` | 是 | 原始内容 SHA-256 |
| `created_at` | 是 | 导入时间 |
| `status` | 是 | `ACTIVE`、`DELETABLE`、`DELETED` |

补充约束：

- `content_hash` 用于内容完整性检查和重复检测。
- `source_uri` 保存来源地址，不代表 Runtime 必须能够重新访问。
- Repository 内部可使用固定文件名 `original.*`，同时在元数据中保存原始文件名。
- `created_at` 表示 Source 导入时间，不代表资料发布时间。
- `author`、`published_at`、`description` 等描述性字段暂不作为 V1 必需字段。

### 4.6 Source 导入流程

1. 接收导入请求：本地文件、网页快照或文本内容。
2. 输入校验：检查文件是否存在、格式是否支持、内容是否为空。
3. 计算内容 Hash：使用 SHA-256 记录原始内容指纹，并执行重复检测。
4. 分配 Source ID：分配永久唯一 ID，不重复使用。
5. 保存原始资料：创建 Source 目录，保存原始文件和 `source.yaml`。
6. 尝试文本提取：按文件类型提取，生成可选的 `extracted.md`。
7. 完成导入：Source 标记为 `ACTIVE`，返回 Source ID 和导入结果。

约束：

- 原始文件和元数据成功持久化后，Source 才能进入 `ACTIVE`。
- 文本提取失败只产生 Warning，不影响 Source 创建。
- 原始文件保存失败时，不得留下可被 Evidence 引用的半成品 ACTIVE Source。

### 4.7 重复导入策略

采用内容 Hash 检测，由调用方或 Host Agent 决定是否复用，不自动合并不同来源。

| 情况 | 建议处理 |
|---|---|
| 相同文件、相同内容、相同来源 | 提示已存在，默认复用原 Source |
| 不同来源、相同内容 | 提示重复，允许创建新 Source |
| 相同来源、内容发生变化 | 创建新 Source ID |
| 文件名相同、内容不同 | 创建新 Source ID |
| 用户明确要求重新保存 | 允许创建新 Source ID |

不按 Hash 自动合并不同来源。Source 不仅代表内容，也代表来源身份；不同来源即使内容相同，也可能需要保留为不同 Source。

### 4.8 Source 不可变与元数据修订

- Source 原始内容创建后不可修改。
- Source 内容变化时创建新的 Source ID。
- 原 Evidence 始终引用原 Source，不自动迁移。
- 新 Source 可以创建新的 Evidence。
- 不建设 Source 版本控制。
- `source.yaml` 中描述性 Metadata 可在受控范围内修正，但不能改变原始内容身份和来源事实。
- `extracted.md` 是派生产物，可以重新生成，不视为修改 Source 原始内容。

### 4.9 Source 生命周期与删除准入

状态流转：

```text
ACTIVE
  │
  │ 完整依赖检测通过
  ▼
DELETABLE
  │
  │ 人工 Review + 删除前重新检测
  ▼
DELETED
```

删除规则：

- Source 没有被任何有效 Evidence 引用，才能进入 `DELETABLE`。
- 存在有效下游依赖时，不允许进入 `DELETABLE`。
- 进入 `DELETABLE` 后，如出现新的有效依赖，需要恢复为 `ACTIVE`。
- 真正删除前必须重新检查依赖。
- 删除成功后采用逻辑删除，保留原始文件、Source Metadata 和永久 ID。
- 不自动删除关联 Evidence，也不自动修改 Knowledge 引用。

### 4.10 Source 与 Evidence 的职责边界

| 维度 | Source | Evidence |
|---|---|---|
| 定位 | 原始资料 | 证据单元 |
| 内容 | 完整原始资料 | 能独立引用、支撑具体观点的完整论据（保留必要上下文） |
| 存储 | 原始文件及元数据 | 独立 Markdown |
| 创建 | 导入 | 从 Source 中提取或整理 |
| 修改 | 原始内容不可修改 | 证据内容不可修改 |
| 删除 | 逻辑删除 | 逻辑删除 |
| 引用关系 | 被 Evidence 引用 | 引用一个 Source |
| 人工审核 | 不需要独立审核 | 不需要独立审核 |

一个 Source 可以产生多个 Evidence；一个 Evidence 只引用一个 Source；一个 Source 可以被多个 Evidence 引用。

### 4.11 V1 明确不建设的能力

- 独立文档管理系统。
- 自动网页爬虫。
- 通用 OCR 平台。
- 文档语义理解引擎。
- 自动知识抽取和自动 Knowledge 创建。
- Source 版本控制。
- Source 自动去重合并。
- Source 多级审批。
- Source 物理删除与垃圾回收系统。

#### Source / Evidence 写入协调补充规则

Source 与 Evidence 的写操作共用 Runtime 单写者协调机制。Evidence 创建在正式持久化前重新确认 Source 为 `ACTIVE`；Source 进入 `DELETABLE` 前及实际删除前均重新检查 Evidence 依赖。该规则用于避免 Evidence 创建与 Source 删除交错造成引用状态竞争，不引入分布式锁或复杂事务。

### 4.12 Evidence Management V1 设计基线

本节记录当前已确认的 Evidence 设计决策（ED-001 至 ED-007），并给出 Evidence V1 Schema 设计基线。具体文件格式适配器的实现细节仍可在工程设计中细化。

#### 4.12.1 Evidence 产生职责

- Host Agent 负责阅读和理解 Source、判断论据价值、识别完整论据，以及提取或整理 Evidence 内容。
- Noema Runtime 不承担通用文档理解或论据价值判断；负责确定性校验、Evidence ID 分配、引用关系检查和持久化。
- Evidence 创建后直接进入 `ACTIVE`，不经过 Candidate，也不需要独立人工审核。
- Runtime 不应接受引用不存在或非 `ACTIVE` Source 的新 Evidence。

#### 4.12.2 ED-001：Evidence 允许由 Agent 整理形成

- Evidence 不局限于 Source 原文的直接摘录。
- Host Agent 可以将同一个 Source 中多个相关原文片段整理为一个完整论据。
- 整理后的 Evidence 必须保留原始依据及其 Locator。
- 必须区分直接摘录/结构化提取（`EXTRACTED`）与 Agent 整理（`SYNTHESIZED`）。
- Agent 整理内容不得伪装成 Source 原文。
- `extraction_method` 描述 Evidence 的形成方式，不是 Knowledge Type 或独立领域对象。

#### 4.12.3 ED-002：一个 Evidence 允许包含多个 Locator

- 一个 Evidence 仍然只引用一个 Source。
- 一个 Evidence 可以包含多个 Locator，分别指向该 Source 中不同位置。
- 多个原始片段可以共同支撑一个完整论据。
- 每个 Provenance 只包含一个 Locator，该 Locator 应能定位到 Source 中对应的原始依据。
- 多 Locator 不意味着多个 Source；跨 Source 的内容不得合并到同一个 Evidence，需分别创建 Evidence。

#### 4.12.4 ED-003：Evidence 采用 Content 与 Provenance 双层结构

- `content`：Evidence 最终表达的完整论据，是 Knowledge 引用和使用的主要内容。可以是原文摘录，也可以是 Host Agent 整理后的内容。
- `provenance`：保存形成该论据的原始依据，包括类型化原始依据快照及对应 Locator。
- 一个 Evidence 可以有多个 Provenance 条目；每个条目对应一个原始依据及其定位。
- Knowledge 通过 Evidence 引用其 `content`；需要核验时，可进一步查看 Provenance。
- Provenance 用于追溯和验证，不得把 Agent 整理内容误标为原文。

#### 4.12.5 ED-004：原始依据快照采用最小充分上下文原则

- 每个 Provenance 必须同时保存 `locator` 和原始依据快照，统一使用 `content` 字段承载。
- Provenance 的 `content` 保存能够支持或验证对应 Evidence Content 的最小完整原始依据范围。
- 对 TEXT，`content` 保存与 Source 一致的原文；对 TABLE，保存尽可能保留表头、行列关系、单位和必要上下文的文本化/结构化快照；对 FIGURE，保存必要的图表说明，但不将说明视为原始视觉内容。
- 原始依据快照不得由 Agent 改写、摘要或补写；FIGURE 的说明属于对原始视觉内容的辅助描述，不冒充原图。
- 长度由语义完整性和可验证性决定，不设固定字数或字符数上限。
- 不得为缩短内容而截断关键条件、限定词、结论、数据、单位或必要上下文。
- 不得无必要地复制整个章节或整份 Source；多个分散依据应拆为多个 Provenance 条目。
- Runtime 可以提供可配置的长度 Warning 阈值，但超出阈值本身不构成拒绝创建的理由；Host Agent 应优先通过合理拆分 Provenance 避免无关内容膨胀，而不是截断原文。

#### 4.12.6 ED-005：Evidence 采用统一数据模型，类型描述内容表现形式

- 所有 Evidence 使用统一的数据模型、统一的 Markdown 文件和统一生命周期，不按内容表现形式建立多套领域模型或存储模型。
- `evidence_type` 描述整个 Evidence 的主要内容表现形式。
- `provenance.content_type` 描述单个 Provenance 原始依据的内容表现形式。
- 两个字段只用于描述内容表现形式，不决定不同的存储模型。
- 业务语义类别（例如事实、结论、实验、观点、需求）不作为 `evidence_type`；Evidence Type 不承担业务分类或知识类型的职责。
- `evidence_type` 的 V1 枚举为 `TEXT`、`TABLE`、`FIGURE`、`MIXED`；`MIXED` 仅用于整体由多种表现形式共同构成的 Evidence。
- `provenance.content_type` 的 V1 枚举为 `TEXT`、`TABLE`、`FIGURE`，不包含 `MIXED`，因为每个 Provenance 对应一个具体原始依据。

#### 4.12.7 ED-006：V1 暂不引入 Evidence 二进制资源管理

- V1 的 Provenance 继续采用统一结构，核心信息为 `content_type`、`locator` 和原始依据快照。
- 原始依据快照以可文本化内容为主：TEXT 保存原文快照；TABLE 保存尽可能保留行列关系的文本化/结构化快照。
- 对 FIGURE，V1 暂不复制或独立保存图片、图表等二进制资源；保留 Source Locator，并可保存必要的原始图表说明。文字说明不能被视为原始视觉内容的等价替代。
- V1 不引入 Asset 领域对象、Evidence 独立资源目录、二进制附件生命周期或资源引用完整性管理。
- 需要核验原始图片或图表时，通过 Locator 回到 Source 查看。
- 未来只有在实际使用证明 Locator 和文本化快照不足以支持验证时，再评估引入 Evidence 自有资源；这不属于 V1 范围。


#### 4.12.8 ED-007：Evidence V1 Metadata、Provenance 与 Locator Schema

Evidence V1 采用统一的 YAML Frontmatter + Markdown Body 序列化方式：

- 一个 Evidence 对应一个 Markdown 文件。
- YAML Frontmatter 保存 Metadata 与完整 Provenance 数组。
- Markdown Body 保存 Evidence Content。
- Frontmatter 是 Metadata / Provenance 的唯一权威位置；Body 是 Evidence Content 的唯一权威位置。
- 正文不强制固定标题或模板，不在正文重复定义 Frontmatter 字段。
- Runtime 使用标准 YAML Parser，不自定义解析器。
- 读取时解析 Frontmatter 并校验，Body 原样作为 Content；保存时由 Runtime 生成 Frontmatter，保留经校验的 Markdown Body。
- 文件写入采用临时文件、校验后原子替换。

示例：

```markdown
---
id: E-000001
source_ref: S-000001
evidence_type: TEXT
extraction_method: SYNTHESIZED
created_at: "2026-12-29T10:00:00Z"
status: ACTIVE
provenance:
  - content_type: TEXT
    locator:
      scheme: PDF_PAGE
      value:
        page: 5
        section: "实验背景"
    content: |
      实验采用自动化回归方式进行……
  - content_type: TEXT
    locator:
      scheme: PDF_PAGE
      value:
        page: 8
        section: "实验结果"
    content: |
      自动化测试执行时间为35分钟，人工测试执行时间为120分钟。
---

在该实验场景下，自动化测试能够显著缩短回归测试执行时间。
```

Evidence Metadata 字段定义：

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | Evidence 永久唯一 ID，删除后不复用 |
| `source_ref` | 是 | 唯一关联的 Source ID |
| `evidence_type` | 是 | Evidence 整体表现形式：`TEXT` / `TABLE` / `FIGURE` / `MIXED` |
| `extraction_method` | 是 | Content 形成方式：`EXTRACTED` / `SYNTHESIZED` |
| `created_at` | 是 | 创建时间，使用 ISO 8601 时间戳 |
| `status` | 是 | 生命周期状态：`ACTIVE` / `DELETABLE` / `DELETED` |
| `provenance` | 是 | 一个或多个原始依据条目，按 YAML 数组保存 |
| `deletion_check` | 条件必填 | 仅 `DELETABLE` 状态存在，记录最近一次通过删除资格检查的时间 |

V1 不增加 Evidence `title`、`updated_at`、`tags`、`description`、持久化 `valid` 或 `version` 字段。Evidence 不参与正常 Retrieval；有效性根据当前文件和依赖关系动态判定；Evidence 内容不可变。

Extraction Method 定义：

- `EXTRACTED`：通过直接摘录或确定性结构化提取形成 Content。
- `SYNTHESIZED`：Host Agent 对同一 Source 的多个原始依据进行整理、组合或归纳形成 Content。
- 该字段描述整个 Evidence Content 的形成方式，不为每个 Provenance 单独记录形成方式。

Provenance 结构：

- 一个 Evidence 至少包含一个 Provenance。
- 一个 Provenance 对应一个原始依据位置，包含 `content_type`、`locator` 和 `content`。
- 一个 Evidence 可以包含多个 Provenance；所有 Provenance 均定位到该 Evidence 唯一关联的 Source。
- `content_type` 使用 `TEXT`、`TABLE`、`FIGURE`。
- `TEXT` 的 `content` 必填，保存原文及最小充分上下文。
- `TABLE` 的 `content` 必填，保存文本化/结构化表格，并保留行列关系。
- `FIGURE` 的 `content` 可选；有原始图题、图注或可提取文字时保存，否则只通过 Locator 定位原图。不得要求 Agent 生成图表描述并将其伪装成原文。
- Agent 对图表的理解应写入 Evidence Body Content，而不是 Provenance 原文快照。

Locator 采用统一外层结构：

```yaml
locator:
  scheme: PDF_PAGE
  value:
    page: 5
    section: "实验背景"
```

- `scheme` 标识定位方式；`value` 保存与该 Scheme 对应的位置字段。
- 每个 Provenance 必须且只包含一个 Locator；一个 Evidence 可以通过多个 Provenance 指向同一 Source 的不同位置。
- V1 初始支持七种 Scheme：

| Scheme | Value 字段建议 | 适用 Source |
|---|---|---|
| `PDF_PAGE` | `page`、`section` | PDF |
| `DOCX_SECTION` | `heading`、`paragraph` | DOCX |
| `PPTX_SLIDE` | `slide`、`element` | PPTX |
| `XLSX_RANGE` | `sheet`、`cell_range` | XLSX |
| `HTML_ELEMENT` | `url_fragment`、`heading` | HTML / Web |
| `MD_SECTION` | `heading`、`section` | Markdown |
| `TEXT_RANGE` | `start_offset`、`end_offset` | 纯文本 |

- Locator Scheme 不冻结为封闭集合，允许后续扩展；但每个 Scheme 必须有明确的 Value 结构和校验规则。
- Runtime 只校验 Locator 结构及其与 Source 类型的匹配关系，不负责解析 PDF、Office、HTML 等文档，也不负责实现精确跳转。
- Locator 由 Host Agent 根据已获取的 Source 内容生成；允许使用页、幻灯片、章节等较粗粒度位置，不要求所有格式都达到元素级精确定位。
- Runtime 遇到不支持的 Scheme 必须明确报告不支持，不得静默接受。
- V1 不引入 Locator ID、Locator Registry 或独立 Locator 文件/插件体系。

#### 4.12.9 ED-008：Evidence 生命周期与删除准入

Evidence 状态为 `ACTIVE`、`DELETABLE`、`DELETED`，与 Source 生命周期保持一致。

- 存在有效 Knowledge 依赖时，拒绝 Evidence 进入 `DELETABLE`。
- 只有失效 Knowledge 引用时，允许 Evidence 进入 `DELETABLE`，但必须产生诊断 Warning。
- 不自动修改 Knowledge 的 `evidence_refs`；保留失效引用关系供诊断。
- `DELETABLE` 是持久化状态，但不是永久删除许可；删除前必须重新检查依赖。
- 仅 `DELETABLE` 状态持久化 `deletion_check.checked_at`，记录最近一次通过删除资格检查的时间；不保存完整依赖扫描结果。
- Warning 和失效引用在诊断时动态计算，不依赖历史扫描快照。
- 恢复为 `ACTIVE` 或成功进入 `DELETED` 后清除 `deletion_check`。
- 删除成功后设置 `DELETED`，保留 Evidence 文件、Content、Provenance 和 ID，供诊断/溯源使用。

#### 4.12.10 ED-009：Evidence 读取接口

V1 提供两个显式读取接口：

- `get_evidence`：按单个 ID 读取完整 Evidence。
- `get_evidence_batch`：按多个 ID 批量读取完整 Evidence。

两者均返回 Metadata、Content、Provenance。批量读取逐项报告成功或失败，不因单个 ID 读取失败而中断。显式读取允许访问 `DELETED` Evidence，以支持诊断和溯源；不存在的 ID 必须明确报告。读取接口不自动展开 Source 原始文件，不建设复杂查询、分页或 Evidence 搜索能力。

#### 4.12.11 ED-010：V1 不做 Evidence 自动去重

- 不做内容 Hash 去重或语义相似度判断。
- 不自动合并 Evidence，也不以相同 Source 或 Locator 判定重复。
- 是否复用已有 Evidence 由 Host Agent 决定。
- Runtime 只保证 ID 唯一性和文件冲突检查。

#### 4.12.12 ED-011：Evidence Type 与 Provenance Content Type 分层

- `evidence_type` 描述最终 Evidence Content 的主要表现形式。
- `provenance.content_type` 描述每个原始依据的具体表现形式。
- 两者不要求相同或一一对应；一个 Evidence 可以包含不同类型的 Provenance。
- Runtime 校验各自枚举和结构，不判断两者在语义上是否匹配。
- V1 不建设证据类型注册中心、类型继承体系或独立类型 Schema。

#### 4.12.13 ED-012：Evidence 创建约束、不可变性与 ID 分配

- 只有状态为 `ACTIVE` 的 Source 允许创建 Evidence；`DELETABLE`、`DELETED` Source 均不允许创建。若 Source 为 `DELETABLE`，必须先恢复为 `ACTIVE`。
- Evidence 创建过程中，Runtime 必须在正式持久化前再次确认 Source 仍为 `ACTIVE`。
- Evidence 的 Content、Provenance、Locator 和 Source 引用均不可原地修改；不提供 Evidence UPDATE、PATCH 或 REPLACE。
- 纠错通过创建新的 Evidence 完成；原 Evidence 保留，并根据实际依赖情况决定是否进入删除流程。
- Knowledge 替换 Evidence 引用必须通过 Candidate UPDATE。
- Evidence ID 由 Runtime 分配，Host Agent 不可指定；ID 永久唯一，创建失败也不回收。
- 创建采用临时文件写入和校验后原子替换；创建失败不得留下可正常读取的半成品。只有正式文件持久化成功才返回创建成功。
- V1 不建设 ID 回收或独立 Recovery 子系统。

#### 4.12.14 ED-013：Evidence 删除操作与依赖重检

Evidence 删除分为两个独立操作：

1. `request_evidence_deletable`：检查下游 Knowledge 依赖；满足准入条件后持久化 `DELETABLE` 和 `deletion_check.checked_at`。
2. `delete_evidence`：在人工 Review 后执行；删除前重新检查依赖。

若删除前出现新的有效 Knowledge 依赖，则恢复 Evidence 为 `ACTIVE`、清除 `deletion_check` 并拒绝删除。只有失效 Knowledge 引用时允许继续删除，但报告 Warning。成功后设置 `DELETED`，保留文件及内容。

#### 4.12.15 ED-014：Evidence Diagnostics

V1 提供 `get_evidence_diagnostics`，只诊断、不自动修复、不改变对象状态。诊断至少覆盖：

- Evidence 文件是否存在、格式是否合法；
- Metadata 是否完整、字段是否合法；
- Source 是否存在及其状态；
- Provenance 与 Locator 的结构是否合法；
- 扫描 Knowledge，识别引用该 Evidence 的 Knowledge；
- 报告相关 Knowledge 当前有效性；
- 识别悬空引用、失效依赖及具体原因。

Evidence 删除准入可复用相同的底层依赖检查逻辑，但诊断接口本身不执行生命周期变更。

#### 4.12.16 ED-015：Source 与 Evidence 写操作的并发协调

- Source 和 Evidence 的状态变更、Evidence 创建等写操作由同一个 Runtime 写入协调机制串行执行，沿用 V1 单写者原则。
- 创建 Evidence 时，在实际持久化前确认 Source 仍为 `ACTIVE`。
- Source 进入 `DELETABLE` 前重新扫描 Evidence 依赖；Source 删除前再次检查依赖。
- Host Agent 不得绕过 Runtime 直接写入正式 Evidence 文件。
- V1 不引入分布式锁、复杂事务或独立并发协调子系统。

#### 4.12.17 Runtime 创建校验边界

Runtime 负责：

- 必填字段和字段类型校验；
- Evidence ID 唯一性；
- Source 存在且状态为 `ACTIVE`；
- Evidence Content 非空；
- 至少存在一个 Provenance；每个 Provenance 包含合法的 `content_type`、一个 Locator 和符合类型约定的 `content`；
- Locator 结构合法，并与 Source 类型相匹配；
- Evidence 文件成功写入且可重新读取。

Runtime 不负责判断：

- Evidence 是否足以支持某个 Knowledge 观点；
- Host Agent 是否正确理解 Source；
- 整理后的论据是否完整、逻辑是否正确；
- 多个原文片段是否应该合并为一个 Evidence。

#### 4.12.18 Evidence 设计的待细化事项

- 已确定 Locator Scheme 的具体 Value 字段校验细则，以及 Host Agent 提取工具与 Locator 生成之间的适配细节；
- FIGURE 说明内容的具体撰写约定，以及不同 Source 类型对图片/图表的定位精度；V1 不保存独立二进制快照。

---


#### 4.12.19 ED-018：Source / Evidence Management 公共 API 契约规范

本规范适用于 Source Management 与 Evidence Management 的全部 V1 API。ED-016 与 ED-017 定义各领域接口和业务规则；如其历史示例或表述与本公共规范冲突，以本规范为准。该规范统一 API 的公共表达，不抹平 Source 与 Evidence 的领域差异。

**统一成功响应**

```yaml
success: true
data: {}
warnings: []
```

**统一失败响应**

```yaml
success: false
error:
  code: VALIDATION_ERROR
  message: Request validation failed.
  details: {}
```

- 成功响应必须包含 `success: true`、`data` 和顶层 `warnings`；无 Warning 时 `warnings` 为空数组。
- 失败响应必须包含 `success: false` 和 `error`；`error.code`、`error.message` 必填，`error.details` 可选。
- `warnings` 只出现在成功响应顶层，不嵌入 `data` 或单项业务对象。Warning 不代表 API 调用失败。
- Warning 统一包含 `code`、`severity`、`message`，可选 `details`。
- Runtime 是错误码语义的唯一权威。Source 与 Evidence 共用错误对象结构和命名规范，但按领域维护适用的错误码。

**统一批量读取结果**

```yaml
success: true
data:
  results:
    - id: S-000001
      success: true
      source: {}
    - id: S-000002
      success: false
      error:
        code: SOURCE_NOT_FOUND
        message: Source does not exist.
warnings: []
```

- Source 与 Evidence 批量读取均使用 `data.results[]`，不得混用 `items`。
- 每项统一包含 `id` 和 `success`；`id` 承载对应的 Source ID 或 Evidence ID。成功项包含对应领域对象（`source` 或 `evidence`），失败项包含结构化 `error`。
- `id` 分别承载 Source ID 或 Evidence ID。结果顺序与请求 ID 顺序一致；单项失败不影响其他项。
- 外层 `success` 表示批量请求本身成功执行；内层 `success` 表示该项读取是否成功。

**统一 Diagnostics 结构**

Source 与 Evidence 的 Diagnostics 均通过成功响应的 `data` 返回 `id`、`status`、`diagnostics[]` 和 `summary`。`summary` 固定包含 `errors`、`warnings`、`valid`；`valid` 表示本次诊断是否存在 ERROR，是动态计算结果，不是持久化状态。诊断项统一包含 `code`、`severity`、`message`，可选 `details`；领域可增加相关对象 ID 等上下文。

**统一生命周期操作结果**

删除准入及删除操作成功时，`data` 返回对象 ID、`previous_status`、当前 `status`，以及该操作特有的 `deletion_check` 或 `already_deleted`。Warning 统一放在响应顶层 `warnings`。生命周期操作返回简洁状态结果，不返回完整领域对象；完整对象通过单条或批量读取 API 获取。

**领域差异保留原则**

公共规范只统一响应 Envelope、批量结果外层结构、Warning/Error 表达、Diagnostics 外层结构和生命周期操作结果约定。Source 与 Evidence 的创建输入、领域对象字段、依赖对象、校验规则和诊断代码保持各自语义，不为形式一致而强行同构。

---

#### 4.12.20 ED-016：Evidence Management V1 API 契约

V1 提供六个 Evidence Management API：

| API | 职责 | 数据修改 |
|---|---|---|
| `create_evidence` | 创建单条 Evidence | 是 |
| `get_evidence` | 按 ID 读取完整 Evidence | 否 |
| `get_evidence_batch` | 批量读取完整 Evidence | 否 |
| `request_evidence_deletable` | 检查删除准入并申请 DELETABLE | 是 |
| `delete_evidence` | 执行逻辑删除 | 是 |
| `get_evidence_diagnostics` | 诊断 Evidence 及依赖关系 | 否 |

V1 不提供独立的 Evidence UPDATE、PATCH、RESTORE、SEARCH 或批量创建 API。Evidence 不可变；纠错通过创建新 Evidence 完成。状态恢复由删除操作内部规则处理。

**统一请求约定**

- API 使用明确的参数 Schema；不接受未定义参数。
- Host Agent 不得指定 Runtime 管理的字段，例如 Evidence ID、状态和创建时间。
- 参数及对象结构校验失败返回 `VALIDATION_ERROR`。

**统一响应约定**

成功响应：

```yaml
success: true
data: {}
warnings: []
```

失败响应：

```yaml
success: false
error:
  code: VALIDATION_ERROR
  message: Request validation failed.
  details:
    field: evidence_type
    reason: Unsupported value.
```

- 成功时必须包含 `success: true`、`data` 和顶层 `warnings`；无 Warning 时为空数组。
- `error.code`、`error.message` 必填，`error.details` 可选。
- 错误码由 Runtime 统一定义，是错误语义的唯一权威；Host Agent 不自行定义、解释或覆盖错误码。
- Warning 不代表 API 失败，统一放在成功响应顶层 `warnings`，不嵌入 `data`；结构为 `code`、`severity`、`message`，可选 `details`。
- 不建设复杂异常层级或错误码注册中心。

**`create_evidence`**

输入由 Host Agent 提供：`source_ref`、`evidence_type`、`extraction_method`、`provenance`、`content`。Runtime 生成 `id`、`created_at`，并将 `status` 初始化为 `ACTIVE`。调用方不得传入 Runtime 管理字段。

- 一次调用只创建一条 Evidence。
- Runtime 校验 Source 存在且为 `ACTIVE`，校验 Metadata、Content、Provenance、Locator 结构及 Source 类型匹配关系。
- Runtime 不判断论据的认知正确性或其是否足以支持某个 Knowledge 观点。
- 使用临时文件写入、校验和原子替换；只有正式文件持久化成功才返回成功，不留下可正常读取的半成品。
- ID 由 Runtime 分配；创建失败也不回收 ID。
- 成功时 `data.evidence` 返回 Runtime 最终持久化的完整 Evidence（Metadata、Content、Provenance），Host Agent 无需再次读取。

**`get_evidence`**

输入：`evidence_id`。成功时 `data.evidence` 返回完整 Evidence。ACTIVE、DELETABLE、DELETED 均允许显式读取；不存在返回 `EVIDENCE_NOT_FOUND`；文件损坏或格式非法返回明确错误。读取不自动展开 Source，不提供过滤、分页或额外查询条件，也不改变对象状态。

**`get_evidence_batch`**

输入：`evidence_ids`。

- 必须为非空数组，不允许重复 ID。
- 单次最多 50 条；50 条上限由 Runtime 配置，调用方不能在请求中覆盖。
- 保留输入顺序，每个 ID 独立读取和报告。
- 外层 `success` 表示批量请求本身是否成功执行；`data.results[]` 中每项的 `id` 和 `success` 表示该 Evidence 是否读取成功。
- 单项失败不影响其他项；逐项成功返回 `id`、`success: true` 和完整 `evidence`；逐项失败返回 `id`、`success: false` 和对应结构化 `error`。
- 不提供分页或复杂查询。

**`request_evidence_deletable`**

输入：`evidence_id`。Runtime 检查 Evidence 存在性和状态，扫描 Knowledge 引用并动态判断 Knowledge 有效性。

- ACTIVE 且不存在有效 Knowledge 依赖：允许进入 DELETABLE。
- 存在有效 Knowledge 依赖：拒绝申请，返回 `DEPENDENCY_EXISTS`。
- 只有失效 Knowledge 引用：允许进入 DELETABLE，但返回 Warning；不自动修改 Knowledge 的 `evidence_refs`。
- 成功进入 DELETABLE 时持久化 `deletion_check.checked_at`，不持久化完整依赖扫描结果。
- 已为 DELETABLE 时允许重复调用：重新检查依赖并刷新 `checked_at`；如当前出现有效依赖则拒绝并恢复 ACTIVE、清除 `deletion_check`。重复调用不重复产生状态变更。
- DELETED 不允许再次申请。

成功的 `data` 返回 `evidence_id`、`previous_status`、当前 `status` 和 `deletion_check.checked_at`；Warning 放在响应顶层 `warnings`。

**`delete_evidence`**

输入：`evidence_id`。Runtime 要求 Evidence 当前为 DELETABLE，并在实际删除前重新扫描 Knowledge 依赖；不得仅凭历史 `deletion_check` 执行删除。

- ACTIVE：拒绝删除，返回 `INVALID_STATE`。
- DELETABLE 且不存在有效依赖：允许逻辑删除。
- DELETABLE 但重新发现有效 Knowledge 依赖：恢复 ACTIVE、清除 `deletion_check`，拒绝删除并返回 `DEPENDENCY_EXISTS`。
- 只有失效 Knowledge 引用：允许删除并返回 Warning。
- 删除成功后设置 `status: DELETED`，清除 `deletion_check`；保留 Evidence 文件、Content、Provenance 和 ID，不自动修改 Knowledge 引用。
- DELETED 再次调用视为幂等成功，返回 `already_deleted: true`，不重复执行状态变更；首次成功删除返回 `already_deleted: false`。

成功的 `data` 返回 `evidence_id`、`previous_status`、当前 `status` 和 `already_deleted`，不返回完整 Evidence；Warning 放在响应顶层 `warnings`。

**`get_evidence_diagnostics`**

输入：单个 `evidence_id`。诊断文件存在性、格式、Metadata、Source 状态、Provenance、Locator、Knowledge 引用、Knowledge 当前有效性、悬空引用和失效依赖。

- 返回 `id`（Evidence ID）、当前 `status`、诊断条目及 `summary`；`summary` 包含 `errors`、`warnings` 和本次诊断计算所得的 `valid`。
- `valid` 是本次诊断结果，不是持久化状态，也不替代 Knowledge 有效性的动态判定。
- 诊断只读，不自动修复、不改变对象状态。
- 不自动展开 Source 原始文件。
- 删除准入和删除前重检可复用同一底层依赖检查逻辑。

**V1 初始错误码**

| 错误码 | 含义 | 适用场景 |
|---|---|---|
| `VALIDATION_ERROR` | 请求参数或对象结构不合法 | 全部 API |
| `EVIDENCE_NOT_FOUND` | Evidence 不存在 | 读取、删除、诊断 |
| `SOURCE_NOT_FOUND` | Source 不存在 | 创建 |
| `SOURCE_NOT_ACTIVE` | Source 状态不允许创建 Evidence | 创建 |
| `LOCATOR_NOT_SUPPORTED` | Locator Scheme 不受支持 | 创建、诊断 |
| `DEPENDENCY_EXISTS` | 存在有效 Knowledge 依赖 | 删除准入、删除 |
| `INVALID_STATE` | 当前状态不允许执行操作 | 生命周期操作 |
| `PERSISTENCE_ERROR` | 文件持久化或状态更新失败 | 创建、状态变更 |
| `ID_ALLOCATION_ERROR` | Runtime 无法分配 ID | 创建 |
| `FORMAT_ERROR` | Evidence 文件格式损坏或无法解析 | 读取、诊断 |

**跨 API 一致性约束**

- `create_evidence`、`request_evidence_deletable`、`delete_evidence` 与 Source Management 共用 Runtime 单写者协调机制；不引入分布式锁、复杂事务或独立并发协调子系统。
- Source 与 Evidence 的写操作串行执行；创建 Evidence 在持久化前再次确认 Source 为 ACTIVE；Source 进入 DELETABLE 前及删除前重新检查 Evidence 依赖。
- `request_evidence_deletable`、`delete_evidence`、`get_evidence_diagnostics` 复用统一的 Knowledge 依赖扫描及有效性判断逻辑。
- 状态变更使用临时文件和原子替换，保证 Metadata 不出现部分写入；不建设通用事务引擎。
- 所有读取和诊断 API 均无隐式副作用。
- 生命周期状态变更 API 返回简洁的操作结果（对象 ID、前后状态、Warning 等），不返回完整 Evidence；完整对象通过读取 API 获取。

#### 4.12.21 ED-017：Source Management V1 API 契约

Source Management 与 Evidence Management 采用本节前述 Source / Evidence Management 公共 API 契约规范。两个领域的接口数量、命名风格、请求与响应外层结构、批量读取语义、生命周期操作模式、错误与 Warning 表达方式、Diagnostics 结构保持一致；领域对象字段和业务规则按各自语义定义，不强求完全相同。

**V1 API 范围**

| API | 职责 | 数据修改 |
|---|---|---|
| `create_source` | 创建单条 Source 原始资料快照 | 是 |
| `get_source` | 按 ID 读取完整逻辑 Source 对象 | 否 |
| `get_source_batch` | 批量读取 Source | 否 |
| `request_source_deletable` | 检查删除准入并申请 DELETABLE | 是 |
| `delete_source` | 执行逻辑删除 | 是 |
| `get_source_diagnostics` | 诊断 Source 及其 Evidence 依赖 | 否 |

V1 不提供 Source UPDATE、PATCH、RESTORE、SEARCH、批量创建或独立文件下载 API。Source 原始内容不可变；来源内容变化时创建新的 Source。描述性 Metadata 的可修订范围另行明确。

**统一 API 约定**

- 所有 API 使用明确参数 Schema，不接受未定义参数。
- Host Agent 不得指定 Runtime 管理字段，包括 Source ID、Content Hash、创建时间、生命周期状态、正式 Repository 路径和删除检查记录。
- 成功响应统一为 `success: true`、`data` 和 `warnings`；`warnings` 使用数组，无 Warning 时为空数组。
- 失败响应统一为 `success: false` 和 `error`；Error 包含必填 `code`、`message`，可选 `details`。
- Warning 使用统一结构：`code`、`severity`、`message`、可选 `details`。Warning 不代表 API 调用失败。
- Source 与 Evidence 共用统一错误对象、Warning 结构和错误码命名规范；具体错误码按领域适用范围使用。
- 时间戳使用 ISO 8601。

**Source Metadata Schema**

| 字段 | 必填规则 | 责任方 | 说明 |
|---|---|---|---|
| `id` | 必填 | Runtime | Source 永久唯一 ID，删除后不复用 |
| `title` | 必填 | Host Agent | Source 标题 |
| `source_type` | 必填 | Host Agent | 小写枚举：`file`、`web`、`text` |
| `original_filename` | `file` 必填；其他类型可选 | Host Agent 提供或 Runtime 规范化 | 原始文件名；正式存储文件名由 Runtime 管理 |
| `media_type` | 必填 | Host Agent 提供或 Runtime 推导 | 原始内容媒体类型/MIME Type |
| `source_uri` | 可选；`web` 应提供 | Host Agent | 原始网页 URL 或外部来源地址 |
| `content_hash` | 必填 | Runtime | 原始内容 SHA-256 |
| `created_at` | 必填 | Runtime | 创建时间 |
| `status` | 必填 | Runtime | `ACTIVE`、`DELETABLE`、`DELETED` |
| `author` | 可选 | Host Agent | 原作者 |
| `published_at` | 可选 | Host Agent | 原始资料发布时间 |
| `description` | 可选 | Host Agent | 来源描述 |
| `deletion_check` | 仅 DELETABLE 时存在 | Runtime | 最近一次通过删除准入检查的时间 |

`deletion_check` 结构与 Evidence 一致：

```yaml
deletion_check:
  checked_at: "2026-12-29T10:00:00Z"
```

**Source 逻辑对象返回结构**

`get_source`、`get_source_batch` 和 `create_source` 成功结果中的 Source 采用逻辑对象结构：

```yaml
source:
  metadata:
    id: S-000001
    title: 软件测试技术研究报告
    source_type: file
    original_filename: testing-report.pdf
    media_type: application/pdf
    source_uri: null
    content_hash: sha256:...
    created_at: "2026-12-29T10:00:00Z"
    status: ACTIVE
  original:
    relative_path: sources/S-000001/original.pdf
    filename: original.pdf
    media_type: application/pdf
    size_bytes: 102400
  extracted:
    available: true
    relative_path: sources/S-000001/extracted.md
```

- `metadata` 对应 Source Metadata；`original` 描述原始文件；`extracted` 描述可选派生产物。
- `original` 和 `extracted` 的 `relative_path` 是 Repository 内相对路径，不暴露绝对路径。
- API 不返回原始文件二进制内容，不返回 Base64，也不在 `get_source` 中返回 `extracted.md` 全文。
- `extracted.md` 是可重建派生产物，不是 Source 原始内容的权威来源；其不存在或提取失败不影响原始 Source 快照的存在。
- V1 不引入 Asset 对象或独立二进制资源管理子系统。

**ED-017.1：`create_source`**

- 一个 `create_source` 接口通过 `source_type` 区分 `file`、`web`、`text` 三种输入，不建立三个独立创建接口。
- `file`：Host Agent 提供临时文件路径；`original_filename` 必填，`media_type` 必须提供或可由 Runtime 可靠推导。
- `web`：Host Agent 负责获取网页内容并形成快照，提供快照临时文件路径及 `source_uri`；Runtime 不执行爬取或网络抓取。
- `text`：Host Agent 通过 `content` 字段直接提供文本；Runtime 将其保存为 Source 原始内容文件。
- `title` 必填；`author`、`published_at`、`description` 可选。
- 文件输入采用 Host Agent 与 Runtime 可共同访问的受控临时文件路径。Runtime 读取并复制内容到正式 Source 目录，不直接把 Host 临时文件作为正式存储文件。
- Host 不得指定正式 Repository 目标路径；Runtime 自行分配 Source ID 和正式存储路径。
- V1 不使用 Base64 传递文件，不建设通用文件传输服务。跨机器文件传输不属于 V1 契约。
- Runtime 计算原始内容 SHA-256，生成 ID、`created_at`，初始化 `status=ACTIVE`，持久化 `source.yaml` 和原始文件。
- Runtime 可以尝试生成 `extracted.md`。提取失败只返回结构化 Warning，不阻断 Source 创建；只要原始快照成功持久化，创建即成功。
- 创建成功返回完整逻辑 Source 对象；只有正式 Source 文件和 Metadata 持久化成功才返回成功。
- 创建失败分配的 Source ID 不回收；采用临时文件、校验和原子替换，避免留下可正常读取的半成品。

示例（FILE）：

```yaml
source_type: file
title: 软件测试技术研究报告
author: 张三
published_at: "2026-10-01"
description: 关于软件测试技术的研究报告
original:
  file_path: /tmp/noema-input/testing-report.pdf
  original_filename: testing-report.pdf
  media_type: application/pdf
```

示例（WEB）：

```yaml
source_type: web
title: 软件工程研究文章
source_uri: https://example.com/article
original:
  file_path: /tmp/noema-input/article.html
  media_type: text/html
```

示例（TEXT）：

```yaml
source_type: text
title: 用户提供的研发实践经验
content: |
  研发实践中应当……
```

创建成功但提取失败时，响应仍为 `success: true`，并通过 `warnings` 返回 `EXTRACTION_FAILED` 等 Warning。

**ED-017.2：`get_source`**

- 输入仅为 `source_id`。
- 返回完整逻辑 Source 对象，包括 Metadata、原始文件信息和提取产物信息。
- 不返回原始文件二进制内容，不自动返回 `extracted.md` 全文，不自动展开 Evidence。
- `ACTIVE`、`DELETABLE`、`DELETED` 均允许显式读取，以支持诊断和溯源。
- Source 不存在返回 `SOURCE_NOT_FOUND`；Metadata 或对象文件格式损坏返回 `FORMAT_ERROR`；原始文件缺失等完整性问题由读取错误或 Diagnostics 明确报告，不得伪造完整对象。

**ED-017.3：`get_source_batch`**

- 输入为非空 `source_ids` 数组，不允许重复 ID。
- 单次最多 50 条，具体上限由 Runtime 配置，Host Agent 不指定上限。
- 保留输入顺序；使用 `data.results[]`，逐项独立读取并返回统一结果项：`id`、`success`，成功项含 `source`，失败项含 `error`。
- 单项读取失败不影响其他项；外层 `success` 表示批量请求本身是否成功执行，内层 `success` 表示对应 Source 是否读取成功。
- `id` 字段承载对应的 Source ID；Warning 按 ED-018 统一放在响应顶层，不嵌入单项结果。
- 不提供分页和复杂查询。
- 批量读取规则与 `get_evidence_batch` 完全一致。

**ED-017.4：`request_source_deletable`**

- 输入仅为 `source_id`。
- 检查 Source 存在性和当前状态，扫描引用该 Source 的 Evidence，并动态判断 Evidence 及其依赖链的有效性。
- 存在有效 Evidence 依赖时拒绝申请，返回 `DEPENDENCY_EXISTS`。
- 只有失效 Evidence 引用时允许申请，但必须返回 `INVALID_EVIDENCE_REFERENCE` Warning；不自动修改 Evidence 或 Knowledge 引用。
- 无有效 Evidence 依赖时，将 Source 状态设为 `DELETABLE`，持久化 `deletion_check.checked_at`。
- 已经是 `DELETABLE` 时允许重复调用：重新扫描依赖并刷新检查时间，不重复产生状态变更。
- `DELETED` 状态不允许重新申请，返回明确的状态错误。
- 状态变更成功的 `data` 返回 `source_id`、`previous_status`、`status` 和 `deletion_check`，不返回完整 Source；Warning 放在响应顶层 `warnings`。

**ED-017.5：`delete_source`**

- 输入仅为 `source_id`。
- 只有 `DELETABLE` 状态允许执行实际删除；其他非 `DELETED` 状态返回 `INVALID_STATE`。
- 删除前重新扫描 Evidence 依赖，不凭历史 `deletion_check` 记录执行删除。
- 如发现新的有效 Evidence 依赖，恢复 Source 为 `ACTIVE`、清除 `deletion_check` 并拒绝删除，返回 `DEPENDENCY_EXISTS`。
- 只有失效 Evidence 引用时允许继续删除，但返回 Warning。
- 删除成功后设置 `DELETED`，清除 `deletion_check`；保留原始文件、Metadata、Source ID 和引用关系。不自动删除 Evidence，不修改 Evidence 的 `source_ref`。
- 对已 `DELETED` 的 Source 再次调用，幂等返回成功，`already_deleted: true`，不重复执行状态写入；不存在的 ID 仍返回 `SOURCE_NOT_FOUND`。
- 状态变更成功的 `data` 返回 `source_id`、`previous_status`、`status` 和 `already_deleted`，不返回完整 Source；Warning 放在响应顶层 `warnings`。

**ED-017.6：`get_source_diagnostics`**

- V1 输入为单个 `source_id`；不提供全库诊断模式。
- 只诊断、不自动修复、不改变 Source 状态。
- 检查 Source 文件是否存在、Metadata 格式和字段是否合法、原始文件 Hash 是否与 Metadata 一致、文件信息是否合理、可选 `extracted.md` 是否可读取。
- 扫描引用 Source 的 Evidence，识别 Evidence 是否存在、是否有效，并报告悬空引用、失效依赖及具体原因。
- 返回 `id`（Source ID）、当前 `status`、`diagnostics` 和 `summary`。`summary` 包含 `errors`、`warnings`、`valid`；`valid` 由本次诊断动态计算，不是持久化状态。
- 诊断项使用统一结构：`code`、`severity`、`message`，可附加 `details` 或相关对象 ID。
- Diagnostics 本身成功执行时，即使发现完整性问题，也通过 `success: true` 和诊断条目报告；诊断问题不等同于 API 调用失败。

**统一生命周期与依赖规则**

Source 状态为 `ACTIVE`、`DELETABLE`、`DELETED`，与 Evidence 保持一致。删除准入和实际删除分为两个独立操作。`DELETABLE` 持久化 `deletion_check.checked_at`；只有状态为 `DELETABLE` 时该字段存在。恢复为 `ACTIVE` 或成功进入 `DELETED` 后清除该字段。删除前必须重新检查依赖。

Source 删除准入检查的是下游 Evidence 依赖。存在有效 Evidence 依赖时拒绝进入 `DELETABLE`；只有失效 Evidence 引用时允许进入 `DELETABLE`，但报告 Warning。删除前发现新有效依赖时恢复 `ACTIVE` 并拒绝删除。Source 删除不自动级联删除 Evidence，不自动修改引用。

**统一错误码与 Warning**

Source 使用统一错误对象结构。V1 初始错误码建议如下：

| 错误码 | 含义 | 适用场景 |
|---|---|---|
| `VALIDATION_ERROR` | 请求参数或对象结构不合法 | 全部 API |
| `SOURCE_NOT_FOUND` | Source 不存在 | 读取、删除、诊断 |
| `INVALID_STATE` | 当前状态不允许执行操作 | 生命周期操作 |
| `DEPENDENCY_EXISTS` | 存在有效 Evidence 依赖 | 删除准入、删除 |
| `FILE_NOT_FOUND` | 创建输入文件不存在或不可访问 | 创建 |
| `CONTENT_HASH_ERROR` | 无法计算原始内容 Hash | 创建 |
| `ID_ALLOCATION_ERROR` | Runtime 无法分配 Source ID | 创建 |
| `PERSISTENCE_ERROR` | 文件持久化或状态更新失败 | 创建、状态变更 |
| `FORMAT_ERROR` | Source Metadata 或对象文件格式损坏 | 读取、诊断 |

Source 不以媒体类型是否支持内容提取作为原始快照的接收准入条件。只要原始内容可读取并可持久化，即使 Runtime 不支持该格式的内容提取，Source 创建仍应成功；不支持提取时返回 `EXTRACTION_UNSUPPORTED` Warning，提取过程发生异常时返回 `EXTRACTION_FAILED` Warning。V1 不定义 `UNSUPPORTED_MEDIA_TYPE` API 错误码。只有输入文件不存在、不可读取、Hash 计算失败或持久化失败等实际错误，才按对应错误码终止创建。建议的 Warning 初始代码还包括 `INVALID_EVIDENCE_REFERENCE`；诊断项可根据检查结果报告 `ORIGINAL_HASH_MISMATCH`、`ORIGINAL_FILE_MISSING`、`EXTRACTED_FILE_UNREADABLE` 等问题。错误码和诊断代码的最终完整枚举可在实现 Schema 时细化，但不得改变统一外层结构和语义。

**跨领域一致性与并发约束**

- Source 与 Evidence 共用 Runtime 单写者协调机制；所有 Source / Evidence 写操作串行执行，不引入分布式锁或复杂事务。
- `create_evidence` 在正式持久化前再次确认 Source 仍为 `ACTIVE`。
- Source 进入 `DELETABLE` 前及 `delete_source` 实际删除前重新检查 Evidence 依赖。
- Source 与 Evidence 的批量读取均最多 50 条、保留输入顺序、逐项报告结果。
- 两个领域的删除准入、删除前依赖重检、`DELETED` 幂等删除、`deletion_check` 和状态变更返回语义保持一致。
- Diagnostics 均只读；`summary.valid` 是本次诊断计算结果，不是持久化状态。
- 生命周期状态变更 API 返回简洁操作结果，不返回完整领域对象；完整对象通过读取 API 获取。
- API 不提供原始文件二进制传输；文件路径只作为 Runtime 可访问的受控输入或 Repository 相对路径，不暴露 Host 机器的绝对路径作为持久化元数据。

## 5. 当前尚未确认或尚未细化的事项

以下事项不能因为本文汇总而被视为已经完成设计。

### 5.1 Repository 与 ID

- Source、Evidence、Knowledge 精确目录和文件命名。
- ID 分配机制、并发分配保护，以及墓碑/Registry 的具体存储位置。
- Knowledge Type 的确切枚举及扩展策略。

### 5.2 Source

- Source 描述性 Metadata 可修订字段的精确范围。
- 导入失败后的临时文件清理细节。
- 重复导入提示与复用操作的 API 交互形式。
- 已删除 Source 是否允许创建新的 ACTIVE Evidence，需要在具体操作规则中明确禁止或约束。

### 5.3 Evidence

- 已确定 Locator Scheme 的具体 Value 字段校验细则，以及 Host Agent 提取工具与 Locator 生成之间的适配细节。
- 图片、图表等 FIGURE 依据的说明规范和定位精度。
- Evidence 删除 Review 记录格式和交互方式。
- Source / Evidence 删除操作对应的 Runtime API 或工具形式。

### 5.4 Candidate 与 Workflow

- Commit 后 Candidate 内容是否保留，以及 Candidate 生命周期清理策略。
- Workflow artifacts 的保存和清理规则。
- 文件更新与 Candidate 状态更新之间发生异常时的具体恢复处理。

### 5.5 Retrieval 与 Index

- 关键词分词、匹配算法和具体实现。
- 多关键词组合检索的精确语义。
- 排序实现细节；当前只确认 Title > Tags > 正文的优先级，不固化权重。
- Index JSON 的最终 Schema。
- Index 不存在、损坏或更新失败时的返回结构和错误码。
- `has_more` 的具体计算方式及其与 limit 的边界语义。

### 5.6 诊断与治理

- Source / Evidence 删除 Review 记录结构。
- Knowledge 删除记录、Source / Evidence 删除记录与 ID tombstone 的最终组织方式。
- Retrieval 对 Frontmatter 损坏、文件丢失、引用缺失等情况的诊断粒度。
- 依赖检测结果记录格式及其有效期。

---

## 6. V1 架构共识摘要

Noema V1 的核心是一个轻量、文件化、可治理的知识 Repository：

1. Markdown 文件是 Knowledge 的唯一权威来源。
2. Source 保存不可变的原始资料快照。
3. Evidence 保存不可变、可定位的完整论据；允许 Host Agent 基于同一 Source 的多个原文片段整理形成，并通过多个 Provenance 条目保留原始依据。Evidence 使用统一 Metadata、Content 与 Provenance 模型；每个 Provenance 对应一个 Locator，并保存类型化原始依据快照。V1 不引入独立二进制资源管理。
4. Knowledge 保存经过加工和治理的正式知识。
5. 引用链为 `Knowledge → Evidence → Source`。
6. Knowledge 的正式变更必须通过 Candidate。
7. Source / Evidence 直接创建，不需要独立人工审核；删除受依赖检测和人工 Review 约束。
8. Knowledge 有效性动态计算；正常 Retrieval 只返回有效 Knowledge。
9. 正常 Retrieval 只检索 Knowledge；Source / Evidence 用于按需溯源。
10. Retrieval 采用基础确定性检索，复杂语义能力交给 Host Agent。
11. Knowledge Index 是可选、可重建的性能优化组件，不是 Repository 正常运行的前置条件。
12. V1 不建设数据库、向量检索、复杂知识图谱、通用工作流引擎或复杂事务基础设施。

**设计目标：让 Noema 可靠地管理知识及其证据链，同时最大限度复用 Host Agent 的认知与工具能力。**

# Knowledge Rules

适用范围：Source、Evidence、Knowledge、Candidate 与删除操作。

## K1 Source

- Source 是原始资料快照，创建后原始内容不可变；`extracted.md` 是派生文本，可重建。
- Source 类型：`file`（Host 提供文件路径）、`web`（Host 抓取并提供快照与 `source_uri`）、`text`（Host 提供文本）。
- Host 提供的输入文件由 Host 负责清理；Noema 不删除输入文件，也不主动抓取网页。
- 文本提取失败不影响 Source 创建成功，只会返回 Warning。

## K2 Evidence

- Evidence 严格只引用一个 Source，且该 Source 必须处于 ACTIVE。
- Evidence 至少包含一条 Provenance，创建后不可修改；修正通过新建 Evidence 完成。
- Evidence Body 可以整理表达；Provenance 必须诚实保留真实依据，不得把生成总结冒充原文。
- Locator 只保证结构合法及与 Source 类型匹配，不保证原文中存在对应内容。
- `SYNTHESIZED` Evidence 的 Body 可以综合，但 Provenance 仍须真实。

## K3 Knowledge

- Knowledge Type 只有四种：`FACT`、`SYNTHESIS`、`METHOD`、`RULE`。
- Knowledge 有效性动态判断，规则：`evidence_refs` 无重复；每条引用的 Evidence 存在且 ACTIVE，其 Source 也 ACTIVE。
- 无 `evidence_refs` 的 Knowledge 可以有效。
- Tags 是普通字符串，不建 Registry；重复 Tag 在输入时被拒绝；Tag 语义规范由 Host Agent 负责。
- Host Agent MUST NOT 直接编辑 Knowledge Markdown。

## K4 Candidate 是唯一写入入口

- `One Candidate = One Knowledge Change`。
- 状态流转：`DRAFT` → `PENDING_REVIEW` → `APPROVED` / `REJECTED` → `COMMITTED`；Commit 失败为 `COMMIT_FAILED`。
- 只有 DRAFT 可修改；Submit 后冻结；Review 只进行一次。
- UPDATE 是整体替换，不是补丁；UPDATE 与 DELETE 在创建 Candidate 时记录目标文件 Hash，Commit 前强制比较。
- Review 决策（APPROVE / REJECT）必须来自用户的确认，不得由 Agent 自行批准。

## K5 删除

- Source、Evidence 为逻辑删除，必须先经 `request_*_deletable` 进入 DELETABLE，再执行 `delete_*`。
- 存在有效下游依赖时禁止删除；只有失效引用时允许删除并返回 Warning。
- Knowledge 为物理删除，只能通过已批准的 DELETE Candidate 执行，保留 Deletion Record 与 ID Tombstone。
- 删除不级联修改其他对象；删除授权必须由用户明确给出。

## K6 ID 与时间

- ID 形如 `S-000001`，前缀：S Source、E Evidence、K Knowledge、C Candidate、W Workflow。
- ID、时间戳、Hash 一律由 Tools 生成；Host Agent 不得自行分配或提供。
- 所有时间使用带时区 ISO 8601。

## K7 Workflow

- Workflow 是任务执行记录，不是工作流引擎；状态由 Host Agent 按 Workflow Guidance 驱动。
- `input` 只保存结构化业务输入；`result` 只保存摘要与 `candidate_ids`；不保存对话历史或推理过程。
- COMPLETED / FAILED / ABORTED 为终态；ABORTED 不回滚已产生的 Candidate。

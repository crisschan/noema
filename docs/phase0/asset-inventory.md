# Phase 0：上游资产盘点与继承映射

**依据：** `spec/neoma-spec.md` 1.1.0 第 25 节
**盘点日期：** 2026-12-30
**盘点范围说明：** 项目负责人确认：`spec/Noema的需求.md`（V2.4.1，架构基线 V2.4.0）即本文第 25.1 节所称的上游 `noema-spec-v2.4.0.md`；Anthropic Knowledge Wiki 仓库、Notebook、Extractor/Resolver 等既有实现代码在本机已不存在，**不纳入盘点、不作为继承来源**（负责人决定）。本盘点覆盖当前可获得的全部上游资料。

## 1. 可获得的上游资产清单

| # | 资产 | 来源 | 状态 |
|---|---|---|---|
| A1 | Noema 产品需求与技术设计规范 V2.4.1 | `spec/Noema的需求.md`（1630 行） | 可获得 |
| A2 | Noema V1 架构决策与设计基线 | `spec/Noema_V1_架构决策与设计基线.md` | 可获得（背景参考，优先级 3） |
| A3 | noema-spec-v2.3.0（CodeBuddy 单 Host 基线） | git 历史 `817f2e6:spec/noema-spec-v2.3.0.md` | 可获得（工作区已删除，仅历史参考） |
| A4 | codebuddy-capability-verification-cases.md / go-no-go-execution-guide.md | git 历史 `817f2e6:spec/` | 可获得（仅历史参考） |
| A5 | Anthropic Knowledge Wiki Repository（规则、Skills、Prompts、Schemas、脚本） | 原路径 `~/Aspace/Knowledge-wiki` | **丢失，未提供** |
| A6 | Notebook/实验文档（逐 Cell） | 同上 | **丢失，未提供** |
| A7 | Extractor / Resolver / Analyzer / Organizer / Lead / Query 既有组件实现 | 同上 | **丢失，未提供** |
| A8 | 既有测试用例、样例数据、Golden Set | 同上 | **丢失，未提供** |

A5–A8 无法逐项盘点：负责人已决定不再参考。其对 V1 的影响是：**没有任何 Direct Reuse 或 Modified Reuse 的代码资产**，所有能力按 V1 架构重新实现；可继承的仅是文档中的设计思想与工程决策。

## 2. 继承映射表

分类：Direct Reuse / Modified Reuse / Reimplement / Architecture Reference / Example Only / Exclude。

### 2.1 来自 A1（Noema 的需求 V2.4.1）

| 资产 | 来源章节 | 当前职责 | 平台绑定 | 分类 | 目标位置 | 需要修改的内容 | 测试方式 | 验收标准 |
|---|---|---|---|---|---|---|---|---|
| Host-first：模型推理全部在 Host，Runtime 不调用 LLM | §0、§2.1、§17.1 | 职责边界 | 无 | Architecture Reference | Constitution、Rules | 已被 V1 §0.3 原则 7 吸收，措辞改为 Domain Agent / Host Agent | 代码扫描无 LLM SDK 依赖 | 依赖清单无模型 SDK |
| 技术选型 Python + uv + pytest | §23 | 工程基础 | Python 3.12 | Direct Reuse | `pyproject.toml`、`uv.lock` | Python 版本定为 3.12（本机可用；3.13 未验证） | `uv sync`、`pytest` | 依赖锁定可复现安装 |
| 统一文档 Locator 模型 | §9.3 | Evidence 定位契约 | 无 | Reimplement | `create_evidence` Schema、`runtime/validation.py` | `locator_type + coordinates` 改为 V1 `scheme + value`；Scheme 集合改为 V1 七种 | Schema 正反例测试 | V1 §9.3 全部约束 |
| 文档接入格式优先级（P0 PDF/DOCX/MD/TXT） | §12.1 | 解析范围 | 无 | Modified Reuse | `runtime/extraction.py`、`config.py` | V1 不强制 OCR/多模态；确定性提取仅覆盖纯文本类；PDF/DOCX 等入库成功但提取为 `UNSUPPORTED` | Source 创建测试 | 提取失败不影响创建 |
| 路径穿越防护（realpath、拒绝 `..`、符号链接逃逸） | §12.2、§19.3 | 输入路径安全 | 无 | Modified Reuse | `runtime/repository.py`（`safe_input_path`） | V1 无 `workspace_relative_file` 三分类；改为「Host 提供任意可访问路径，Tool 校验存在/可读/大小，且不得位于 Repository 写目标内」 | 安全测试 | 恶意路径被拒绝 |
| SHA-256 Hash 规范（原始字节、不做换行转换） | §15.3 | 版本比较 | 无 | Modified Reuse | `runtime/hashing.py` | 表示法改为 `sha256:<64 hex>`；V1 仅保留 `content_hash` 与 `target_version_hash`；删除 quote/candidate/revision 等 V1 不存在的 Hash | Hash 一致性测试 | V1 §16 |
| 多文件操作恢复协议（阶段记录、不可证明则停止） | §13.3 | 提交恢复 | 无 | Reimplement | `tools/candidate.py`、Source/Evidence 删除 | 去掉 Commit Worker/Queue；在单写者区间内同步执行 Validate→Commit→Verify 并记录 `commit.phase` | 故障注入测试 | V1 §28.4 |
| 查询回答区分已确认事实/推断/未知，并附引用 | §16.2 | 查询输出规范 | 无 | Modified Reuse | `domain/skills/knowledge-retrieval/SKILL.md` | 引用元组改为「Knowledge 原文 / Runtime 有效性事实 / Agent 分析判断」三分 | Skill 文本评审 | V1 §3.2 |
| MCP 工具契约与 Envelope | §11.1 | Host 暴露方式 | MCP | Modified Reuse | `adapters/workbuddy/mcp_server.py` | Envelope 采用 V1 §14.2；去掉 Authenticated Context / 出站策略强制点 | Conformance Test | Tool Contract Preservation |
| 输出不含堆栈/绝对内部路径/敏感内容 | §19.1–19.2 | 安全边界 | 无 | Modified Reuse | `runtime/errors.py` | 简化为 V1 §23 的「不返回堆栈、密钥、绝对内部路径」 | 错误输出测试 | 错误 details 不含绝对路径 |
| 备份与灾难恢复 | §13.4 | 运维 | 无 | Architecture Reference | `README.md` | 去掉 SQLite Backup Set；V1 为文件 Repository，备份即对 `data/` 做一致性拷贝 | 文档评审 | 备份/恢复说明齐全 |
| jieba 预分词 + FTS5 + BM25 融合排序 | §16.1 | 检索 | SQLite FTS5 | Exclude | — | V1 §1.2、§19.3 明确排除 | — | 检索仅子串匹配 |
| SQLite 元数据/状态/审计权威源 | §2.1(4)、§13 | 存储 | SQLite | Exclude | — | V1 以 Markdown/JSON 文件为权威 | — | 无数据库依赖 |
| Commit Worker、commit_queue、异步 Commit | §8.2.1、§13.3 | 提交 | 无 | Exclude | — | V1 同步 Commit | — | 无队列代码 |
| 停点协议 `get_workflow_context` / `submit_stage_output` | §8.1 | 工作流引擎 | 无 | Exclude | — | V1 Workflow 只是状态记录，不是引擎 | — | 工具集严格为 33 个 |
| Conflict 分层状态与 Reopen、Fact Identity、Impact Analysis | §9.4、§15.1–15.2 | 冲突治理 | 无 | Architecture Reference | 未来 Knowledge Evolution；V1 不实现 | — | V1 无 Conflict 对象 |
| Promotion Gate、review grant、PII 占位符加密 | §14、附录 G | 晋升与安全 | 无 | Exclude | — | V1 Review 为单次 APPROVE/REJECT | — | — |
| Agent 角色 Extractor / Resolver / Analyzer / Organizer / Lead / Query / Synthesizer / Curator | §6 | 角色定义 | 无 | 见 2.3 | — | — | — | — |
| 错误码表 | §20.5 | 错误契约 | 无 | Architecture Reference | `runtime/errors.py` | 以 V1 §15 登记表为准，不复用旧 code | Schema 测试 | 错误码与 V1 一致 |
| Golden Set 与评测维度 | §20.1–20.3 | 评测 | 无 | Architecture Reference | V1 测试计划 | A8 丢失，无可复用用例；按 V1 §28 重建 | — | V1 §28 覆盖 |

### 2.2 来自 A2 / A3 / A4

| 资产 | 来源 | 分类 | 目标位置 | 说明 |
|---|---|---|---|---|
| V1 架构决策基线中的已确认决策 | A2 | Architecture Reference | — | 与 1.1.0 冲突处以 1.1.0 为准；未逐条搬运 |
| CodeBuddy/WorkBuddy 能力验证用例（Go/No-Go） | A3、A4 | Modified Reuse | `adapters/workbuddy/adapter.py` 能力探测 | 保留「能力声明必须来自实际探测」的做法；用例按 V1 七个契约领域重写 |
| 单 Host 专属 Runtime API 层 | A3 | Exclude | — | V1 无 Runtime API 层 |

### 2.3 既有组件的职责迁移（对应 neoma-spec §25.3）

既有组件实现代码已丢失，下表描述的是**职责**的迁移方向，不涉及代码复用。

| 组件 | 旧职责（A1 §6） | V1 归属 | 分类 |
|---|---|---|---|
| Extractor | 从文档提取事实与证据 | Source 确定性文本提取模块（`runtime/extraction.py`）；语义提取由 Host Agent 完成 | Reimplement（职责级） |
| Resolver | 解决证据缺口 | 检索策略辅助属于 Host Domain Skill（`knowledge-retrieval`），不实现为确定性 Tool | Architecture Reference |
| Analyzer | 证据分析 | Knowledge Analyst 逻辑角色 | Architecture Reference |
| Organizer | 知识组织 | 未来 Knowledge Evolution 参考；V1 不创建 Skill | Architecture Reference |
| Lead | 编排 | 拆分到 Host Agent 与 Workflow Guidance；不移植为 Orchestrator | Exclude |
| Query | 查询 | `knowledge-retrieval` Skill + `search_knowledge` Tool | Reimplement（职责级） |
| Synthesizer / Curator | 综合、晋升审查 | V1 由 Host Agent 与人工 Review 承担 | Architecture Reference |

## 3. 平台绑定与外部依赖清单

| 依赖 | 用途 | 平台绑定 | 许可证 | 结论 |
|---|---|---|---|---|
| Python 3.12 | 运行时 | macOS/Linux | PSF | 使用 |
| pyyaml 6.0.5 | YAML Frontmatter 读写 | 无 | MIT | 使用 |
| jsonschema 4.26.0 | JSON Schema Draft 2020-12 校验 | 无 | MIT | 使用 |
| pytest | 测试 | 无 | MIT | 开发依赖 |
| uv | 依赖锁定 | 无 | MIT/Apache-2.0 | 开发工具 |

无模型供应商 SDK、无网络抓取、无数据库、无队列。项目自身许可证：仓库原 `LICENSE` 已在工作区被删除，本阶段不新增许可证文件，由负责人另行决定。

## 4. Direct / Modified Reuse 迁移方案

代码级 Direct/Modified Reuse 资产为零（上游代码已丢失）。文档级的 Modified Reuse 均已在上表「目标位置」列落到具体模块，并在对应阶段实现与测试。

## 5. Reimplement 资产的功能与测试映射

| 功能 | 实现位置 | 测试 |
|---|---|---|
| Locator Scheme/Value 校验 | `runtime/validation.py`、`tools/evidence.py` | `tests/test_schemas.py`、`tests/test_evidence.py` |
| 确定性文本提取 | `runtime/extraction.py` | `tests/test_source.py` |
| Hash 计算、原子替换、单写者 | `runtime/repository.py`、`runtime/ids.py` | `tests/test_repository.py` |
| 多文件操作恢复 | `tools/candidate.py` | `tests/test_commit_recovery.py` |
| 输入路径安全 | `runtime/repository.py` | `tests/test_source.py` |
| Tool Envelope / MCP 暴露 | `tools/base.py`、`adapters/workbuddy/mcp_server.py` | `tests/test_envelope.py`、`tests/test_conformance.py` |

## 6. Exclude 清单与理由

| 资产 | 理由 |
|---|---|
| SQLite / FTS5 / jieba / BM25 / Freshness 融合排序 | V1 §1.2 明确不做 |
| Commit Worker、commit_queue、异步 Commit、Runtime API 层、Tool Gateway | V1 §0.2、§1.2 排除 |
| 停点协议、阶段枚举、Workflow Engine | V1 Workflow 只是状态记录 |
| Conflict、Reopen、Fact Identity、Impact Analysis、Promotion Gate、review grant、PII 占位符 | V1 领域对象中不存在这些概念 |
| 多工作区隔离、身份鉴权骨架、Data Egress Policy 强制点 | V1 §1.2 不做多租户/RBAC；输出安全简化为 §23 的几条约束 |
| Anthropic Knowledge Wiki 代码、Prompt、Schema、Notebook、测试 | 资产丢失，负责人决定不参考 |

## 7. 资产继承测试计划

1. `tests/test_dependencies.py`：依赖清单不含模型 SDK、数据库、分词与检索库。
2. `tests/test_schemas.py`：Locator、ID、Hash、Envelope 契约符合 V1。
3. `tests/test_repository.py`：原子替换、单写者、路径安全、ID Registry。
4. `tests/test_commit_recovery.py`：阶段中断注入。
5. `tests/test_conformance.py`：Tool 契约在 Adapter 层保持不变。

## 8. Phase 0 退出条件核对

| 退出条件 | 状态 |
|---|---|
| 完整资产清单 | 已完成（A1–A8；A5–A8 标记为丢失/未提供） |
| 资产分类与继承映射表 | 已完成 |
| 平台绑定与外部依赖清单 | 已完成 |
| 许可证/合规评估 | 已完成（项目自身 LICENSE 待负责人决定） |
| Direct/Modified Reuse 迁移方案 | 已完成（无代码级复用） |
| Reimplement 资产的功能与测试映射 | 已完成 |
| Exclude 清单和理由 | 已完成 |
| 资产继承测试计划 | 已完成 |

**门禁确认：** 项目负责人已于 2026-12-30 确认按本缩减范围执行（上游代码资产不参考）。后续实现以本文件为 Phase 0 交付物。

# 实施参数决议与已知限制

依据 neoma-spec 1.1.0 §32 与附录 B。这些参数不改变规格的行为语义。

## 1. 实施参数

| 参数 | 决议 | 理由 / 测试 |
|---|---|---|
| 编程语言 / 包管理 / 测试 | Python 3.12、`uv`、`pytest` | 与本机环境匹配；`uv.lock` 锁定依赖 |
| 依赖 | `pyyaml 6.0.5`、`jsonschema 4.26.0` | 仅用于 Frontmatter 与 Draft 2020-12 校验；无模型 SDK、数据库、分词或检索库 |
| `MAX_LIST_LIMIT` | `200` | 统一控制 `list_candidates` 与 `search_knowledge` 的 `limit` 上限；边界测试在 `tests/test_schemas.py` |
| Batch 上限 | `50` | 规格固定值；超过即 `INVALID_ARGUMENT` |
| Source 输入最大文件 | 50 MiB | `runtime/config.py: MAX_INPUT_BYTES` |
| 接受的媒体类型 | `text/plain`、`text/markdown`、`text/html`、`text/csv`、`application/json`、`application/pdf`、DOCX、PPTX、XLSX | 其余返回 `SOURCE_TYPE_UNSUPPORTED` |
| 可提取媒体类型 | `text/plain`、`text/markdown`、`text/html`、`text/csv`、`application/json` | 确定性提取只用标准库；PDF/Office 入库成功但提取为 `UNSUPPORTED`（Warning） |
| Tool 超时 | 读 30s、写 60s、`create_source` 300s、`search_knowledge` / `commit_candidate` / `delete_*` 120s | 超时返回 `OPERATION_TIMEOUT`，提示先核实状态 |
| 日志事件格式 / 通道 | JSON 行，`log_type` 为 `EXECUTION` 或 `AUDIT`；默认 sink 为 stderr，可替换为任意可调用对象 | 日志文件与轮转由 Host/部署环境负责 |
| Workflow Type 枚举 | `KNOWLEDGE_RETRIEVAL` | `domain/schemas/workflow-types.json`，与 V1 唯一 Skill 一致 |
| Repository 目录 | `NOEMA_DATA_DIR` 或 `<项目>/data` | 便于测试与多工作区 |
| 目录名 `adapters/host-contract/` | 保留规格目录名，通过 `adapters/host_contract.py` 垫片导入 | 连字符不是合法 Python 标识符 |

## 2. 规格留白处的实现决定

- **可引用状态**：Knowledge 引用的 Evidence / Source 处于 `ACTIVE` 或 `DELETABLE` 时视为有效依赖。这样「准入检查之后出现新的有效依赖」才可能发生，`delete_*` 重检时会恢复为 `ACTIVE` 并返回 `DEPENDENCY_CONFLICT`（规格 §13.3）。
- **Registry 丢失**：ID Registry 文件不存在但仓库中已有对象时，分配返回 `ID_REGISTRY_CORRUPTED`，必须显式重建；只有空仓库才允许从 0 开始。
- **Commit 失败后的重试**：任何 `COMMIT_FAILED` 都允许重试，每次重试都会重新执行完整校验；无法证明的中间状态返回 `RECOVERY_REQUIRED`，不覆盖。
- **`list_candidates` 排序**：`created_at DESC, id ASC`；时间戳带微秒。
- **输出对象**：JSON 中可选字段一律显式返回，缺省为 `null` 或 `[]`。

## 3. 已知限制

1. **Repository 写保护依赖 Host 配置**：Adapter 本身不提供任何写入 Repository 的接口，但无法验证 WorkBuddy「安全中心 → 文件安全」规则是否已配置；该能力声明为「需用户配置」。
2. **用户确认为 Conditional 能力**：Adapter 在 Host 未确认已征得用户同意前，拒绝 `delete_*`、`review_candidate`、`commit_candidate`。
3. **提取能力有限**：不解析 PDF/DOCX/PPTX/XLSX 内容，不做 OCR；这类 Source 只能作为原始快照保存。
4. **Locator 只校验结构**：不验证原文中是否存在对应位置。
5. **单进程单写者**：写锁是进程内的；多进程同时写同一 `data/` 目录不受支持。
6. **时区固定为 UTC+8**：时间戳使用固定偏移，未读取系统时区。
7. **Index 用途有限**：检索仍需读取全部 Knowledge 以计算有效性；Index 只节省字段预处理，缺失或过期时自动回退扫描。
8. **仓库级诊断仅为命令行**：`uv run python -m runtime diagnose` 覆盖 ID Registry、对象文件、引用链、Deletion Records、Index 与未完成 Commit；规格的 33 个 Tool 中不含仓库级诊断 Tool。

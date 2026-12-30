# Noema V1

Noema 是面向 Agent 的 Knowledge Engineering Domain Agent：Host Agent（如 WorkBuddy）通过 33 个确定性 Tools 接收资料、形成证据、检索知识，并通过 Candidate 受控地演进知识库。Noema 自身不调用 LLM、不使用数据库，正式数据全部保存在 `data/` 目录的文件中。

实施规格：`spec/neoma-spec.md`（1.1.0）。使用方法见 `docs/user-guide.md`。

## 目录

| 路径 | 内容 |
|---|---|
| `domain/` | Domain Harness：Constitution、Rules、`knowledge-retrieval` Skill、两个逻辑角色、Workflow Guidance、Prompts、导出的 JSON Schema |
| `tools/` | 33 个 Tools（Source 6、Evidence 6、Knowledge 4、Candidate 8、Workflow 9） |
| `runtime/` | Repository 原子读写、ID Registry、校验、有效性、诊断、可选 Index、日志事件 |
| `adapters/host-contract/` | Host 中立的 Host Contract 与 Conformance Test（目录含连字符，通过 `adapters/host_contract.py` 导入） |
| `adapters/workbuddy/` | WorkBuddy Desktop Workbench Reference Adapter 与 stdio MCP server |
| `data/` | 正式 Repository（唯一权威数据源）；Index 可选且可重建 |
| `docs/` | Phase 0 资产盘点、实施参数、Conformance 报告、V1 验收报告 |
| `tests/` | Schema / Repository / Domain / Commit 恢复 / Conformance / 端到端测试 |

## 安装

需要 Python 3.12+ 与 `uv`。

```bash
uv sync            # 安装依赖（pyyaml、jsonschema；开发依赖 pytest）
uv run pytest      # 运行全部测试
```

## 配置

`data/` 中已包含一份通过 Tools 写入的样例数据（S-000001 / E-000001 / C-000001 / K-000001），可直接用 `search_knowledge {"keywords": ["atomic"]}` 检索。

- Repository 目录：默认 `<项目>/data`，可用环境变量 `NOEMA_DATA_DIR` 覆盖。
- 日志：Execution Log 与 Audit Log 默认开启，以 JSON 行输出到 stderr（由 Host/部署环境管理）。关闭方式见下文。
- 实现参数（分页上限、文件大小、超时等）集中在 `runtime/config.py`，决议记录见 `docs/implementation-decisions.md`。

## 运行

作为 Host 的 Tool 服务（stdio MCP）：

```bash
uv run python -m adapters.workbuddy.mcp_server
```

WorkBuddy（非 Code IDE）接入：MCP 配置在 `<项目>/.workbuddy/mcp.json`（项目级）或 `~/.workbuddy/mcp.json`（用户级）；WorkBuddy 会读取项目里的 `.codebuddy/` 规则与技能。配置文件用绝对项目路径，迁移到其他位置后需要改路径。

```bash
uv run python -m adapters.workbuddy install --target .codebuddy --project-root .   # Skill、Rules 放入 .codebuddy/，并生成 .workbuddy/mcp.json
uv run python -m adapters.workbuddy manifest                       # 输出能力清单（基于实际探测）
uv run python -m adapters.workbuddy conformance                   # 运行 Host Conformance
```

索引与 ID Registry 管理（显式执行，从不自动运行）：

```bash
uv run python -m runtime rebuild            # 从 Knowledge Markdown 重建可选 Index
uv run python -m runtime remove             # 删除 Index（检索回退到 Markdown 扫描）
uv run python -m runtime status             # Index 是否存在且新鲜
uv run python -m runtime rebuild-id-registry # 从全部对象与删除记录重建 ID Registry
uv run python -m runtime diagnose               # 仓库级只读诊断（ID Registry、引用链、删除记录、Index、未完成 Commit）
```

样例数据（非私有内容，经 Tools 写入）：

```bash
uv run python scripts/seed_sample.py
```

## 日志开关

日志事件通过 `LogConfig` 交给外部 sink；两个日志可独立关闭，也可全部关闭，关闭不影响业务：

```python
from runtime.logging import LogConfig
from runtime.repository import Repository
from tools.base import Context, invoke

ctx = Context(Repository("data"), LogConfig(execution=False, audit=True))   # 只保留 Audit Log
ctx = Context(Repository("data"), LogConfig(execution=False, audit=False))  # 全部关闭
invoke("search_knowledge", {"keywords": ["repository"]}, ctx)
```

## 备份与恢复

`data/` 是自包含的文件 Repository，没有外部数据库。

1. 备份：在无写操作进行时复制整个 `data/` 目录（Index 位于 `data/system/index/`，可不备份）。
2. 恢复：把备份放回原位置；如 ID Registry 丢失或损坏，运行 `uv run python -m runtime rebuild-id-registry`，它会扫描全部对象和删除记录重建计数器；发现重复 ID 时会停止并返回 `REPOSITORY_INCONSISTENT`，需人工处理。
3. 未完成的 Commit：Noema 启动时不会自动恢复；通过 `get_candidate` 查看 `commit.phase` 与 `failure`，修复环境后重新调用 `commit_candidate`，它会依据实际持久化状态只补齐可证明的步骤；无法确认时返回 `RECOVERY_REQUIRED`。

## 输出约定

所有 Tool 返回统一 Envelope：成功 `{"success": true, "data": {...}, "warnings": []}`，失败 `{"success": false, "error": {"code", "message", "details"}}`。错误码见 `runtime/error_codes.py`，每个 Tool 的 Input/Output JSON Schema 见 `domain/schemas/tools/`。

## 许可证

本项目采用 Apache License 2.0 许可证，见 `LICENSE`。

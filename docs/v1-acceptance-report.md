# Noema V1 验收报告

**依据：** `spec/neoma-spec.md` 1.1.0 第 29 节
**日期：** 2026-12-30
**验证方式：** `uv run pytest`（144 项自动化测试）、`uv run python scripts/make_reports.py`（Host Conformance）、`uv run python -m runtime diagnose`

## 1. 验收条件核对

| 验收条件 | 状态 | 证据 |
|---|---|---|
| Phase 0 资产盘点和继承映射已确认 | 已完成 | `docs/phase0/asset-inventory.md`；负责人确认按缩减范围执行 |
| 所有 33 个 Tools 已实现并符合契约 | 已完成 | `tools/`；`tests/test_schemas.py::test_33_tools_with_named_contract` |
| 每个 Tool 有 Input/Output JSON Schema | 已完成 | `domain/schemas/tools/`（66 个文件）；`tests/test_schemas.py` |
| 统一 Envelope、错误码、Warning、Batch、Pagination 测试通过 | 已完成 | `tests/test_envelope.py`、`tests/test_schemas.py` |
| 五类 ID Registry 唯一且恢复安全 | 已完成 | `tests/test_repository.py`（唯一、丢失拒绝分配、重建覆盖全部命名空间与删除记录、重复 ID 停止） |
| Source/Evidence/Knowledge 文件结构符合规格 | 已完成 | `runtime/validity.py`、`runtime/yamlutil.py`；`tests/test_source_evidence.py` |
| Knowledge 有效性动态判断正确 | 已完成 | `tests/test_knowledge.py` |
| Search 匹配、过滤、排序和分页规则全部通过 | 已完成 | `tests/test_knowledge.py::test_search_and_filters_and_ranking` 等 |
| Candidate 是 Knowledge 唯一写入入口 | 已完成 | 无 `create_knowledge` 等 Tool（Schema 测试断言）；`test_schemas.py` |
| CREATE/UPDATE/DELETE Commit 的 Hash、原子写入、Verify、幂等和恢复测试通过 | 已完成 | `tests/test_candidate.py`（各阶段中断注入） |
| Workflow 状态机测试通过 | 已完成 | `tests/test_workflow.py` |
| 删除记录、逻辑/物理删除语义符合规格 | 已完成 | `tests/test_source_evidence.py`、`tests/test_e2e.py` |
| Index 可缺省、可重建、非权威 | 已完成 | `runtime/indexing.py`；`tests/test_knowledge.py`、`tests/test_e2e.py::test_e2e_6_*` |
| Execution/Audit Log 可独立关闭且两者均可关闭 | 已完成 | `tests/test_envelope.py::test_logs_default_on_independent_off_and_all_off` |
| WorkBuddy Reference Adapter 通过 Host Conformance | 已完成 | `docs/conformance-report.md`（8/8 通过） |
| Repository 保护有效，Host 无法绕过 Tools 修改正式数据 | 部分 | Adapter 无写入接口（测试断言）；WorkBuddy 侧依赖用户在安全中心为 `data/` 配置拒绝规则，Adapter 无法验证该设置（见已知限制） |
| 文档、依赖锁定、测试报告和发布资产齐全 | 已完成 | `README.md`、`uv.lock`、本报告、`docs/implementation-decisions.md` |

## 2. 测试分层覆盖（§28）

| 分层 | 测试文件 | 数量 |
|---|---|---|
| Schema Tests | `tests/test_schemas.py` | 13 个测试函数 + 33 个参数化 Tool 用例 |
| Repository Tests | `tests/test_repository.py` | 11 |
| Domain Tests | `tests/test_source_evidence.py`、`tests/test_knowledge.py`、`tests/test_candidate.py`、`tests/test_workflow.py` | 53 |
| Commit/Recovery Tests | `tests/test_candidate.py`（故障注入） | 含于上 |
| Host Conformance Tests | `tests/test_conformance.py` | 10 |
| End-to-End Tests | `tests/test_e2e.py` | 8（覆盖 §28.6 的 7 个场景） |
| Envelope / 日志 / 安全 / 诊断 | `tests/test_envelope.py`、`tests/test_diagnostics.py` | 14 |

## 3. 端到端场景（§28.6）

1. Source → Evidence → Candidate CREATE → Review → Commit → Search：通过。
2. Candidate UPDATE → Hash Compare → Commit → Search：通过。
3. Candidate DELETE → Deletion Record → Knowledge 文件删除 → Verify：通过。
4. Evidence/Source 删除准入、依赖阻断和失效引用 Warning：通过。
5. Workflow 创建、启动、等待、恢复、完成/失败/中止：通过。
6. Index 不存在时 Markdown 扫描检索；Index 存在但更新失败时 Commit 仍成功：通过。
7. Host 不具备 Conditional 能力时拒绝执行受控操作：通过（用户确认未取得时 `commit_candidate` 等被拒绝）。

## 4. 与规格的偏差与需负责人确认事项

以下均为规格留白处的实现决定或环境限制，未改变领域语义；详见 `docs/implementation-decisions.md`。

1. Phase 0 的上游代码资产（Knowledge Wiki 仓库等）已丢失，负责人决定不参考；无代码级复用。
2. 可引用状态包含 `DELETABLE`，以使「准入后出现新有效依赖 → 恢复 ACTIVE 并拒绝删除」可达成。
3. ID Registry 文件丢失但存在对象时拒绝分配，需显式重建。
4. WorkBuddy 的 Repository 写保护依赖用户配置安全中心规则，Conformance 只能验证 Adapter 侧无写入通道。
5. 项目 `LICENSE` 在工作区已删除，本阶段未新增许可证文件。

## 5. 已知限制

见 `docs/implementation-decisions.md` 第 3 节。

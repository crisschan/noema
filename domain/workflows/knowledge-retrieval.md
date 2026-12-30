# Workflow Guidance: Knowledge Retrieval

本文件指导 Host Agent 如何组织检索任务。它是静态指导，不是 Runtime 状态机；阶段与 Workflow 状态不要求一一对应。

## 建议流程

| 阶段 | 做什么 | 建议的 Workflow 状态 |
|---|---|---|
| 准备 | 明确用户查询目标；如需跟踪任务，调用 `create_workflow`（`type: KNOWLEDGE_RETRIEVAL`，`input` 只放结构化查询信息），再 `start_workflow` | PENDING → RUNNING |
| 检索 | Knowledge Researcher 生成关键词，调用 `search_knowledge`；必要时调整后重试 | RUNNING |
| 等待 | 需要用户澄清关键词、过滤条件或授权时，调用 `wait_workflow`，取得答复后 `resume_workflow` | WAITING → RUNNING |
| 分析 | Knowledge Analyst 分析结果；必要时调用 `get_knowledge` / `get_knowledge_diagnostics` | RUNNING |
| 收尾 | 调用 `complete_workflow`，`result.summary` 写简要结论，`candidate_ids` 为空数组（检索不产生 Candidate） | COMPLETED |

## 失败与中止

- 无法完成（例如 Repository 不可用、用户放弃）：`RUNNING` 或 `WAITING` 状态下调用 `fail_workflow`，`failure` 写稳定的 code、面向人的 message 和结构化 details。
- 用户取消且无需记录失败原因：调用 `abort_workflow`。
- COMPLETED / FAILED / ABORTED 是终态；重复请求返回幂等结果或 `WORKFLOW_TERMINAL_STATE`。

## 规则

- Workflow 只记录任务状态：不保存对话历史、推理过程或完整上下文。
- 不要求为每次检索都创建 Workflow；只有需要跟踪或用户明确要求时才创建。
- `workflow_id` 可在创建 Candidate 时关联；检索任务不创建 Candidate。

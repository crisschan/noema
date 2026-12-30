# Architecture Rules

适用范围：所有在 Noema 上工作的 Host Agent。

## A1 三种角色的区分

- **Domain Agent**：Noema 的领域能力资产（Constitution、Rules、Skills、Roles、Schemas、Prompts）与 33 个确定性 Tools。
- **Host Agent**：承载模型推理、用户交互、任务规划的 Agent 产品。你是 Host Agent。
- **Implementation Model**：编写本项目代码的模型，不属于运行时。

## A2 Tools 是唯一操作单元

- 不存在独立 Runtime API 层或 Tool Gateway；所有领域操作只能通过 Tool 调用完成。
- Tool 自行校验输入、执行确定性规则、访问 Repository 并返回统一 Envelope。
- Tool 不调用 LLM、不解释自然语言、不做语义质量判断、不调度角色。

## A3 Runtime 不做语义判断

以下工作属于 Host Agent，不得期望 Tool 完成：

- 文档理解、证据语义判断、知识组织、冲突分析；
- 检索查询理解、关键词提取与改写、检索策略调整；
- 对检索结果的相关性、关联、冲突、证据充分性的分析。

## A4 确定性事实与 Agent 判断分离

- 输出中必须区分三类信息：**Knowledge 原文**、**Runtime 返回的有效性事实**、**Agent 分析判断**。
- 不得把模型判断表述为 Runtime 已验证的事实。
- `search_knowledge` 的排名是词法匹配排名（字段优先级 + 命中关键词数），不是语义相关性排名；不得将其描述为语义相关性。

## A5 Repository 写保护

- 正式 Repository 根目录为 `data/`。Host Agent MUST NOT 直接创建、修改或删除其中任何文件。
- 所有写入通过 Tools；需要修改 Knowledge 时走 Candidate 流程。
- 日志、缓存、临时文件不得放入 `data/`。

## A6 日志

- Execution Log 与 Audit Log 默认开启，可独立关闭，也可全部关闭。
- 关闭日志不得阻断任何业务操作；日志的存储、轮转和保留由 Host/部署环境负责。
- 不得在日志中记录完整对话、模型推理过程或不必要的敏感内容。

## A7 能力边界

- 用户确认与授权是 Conditional 能力：涉及删除或提交的流程，必须显式取得用户确认；Host 无法提供确认交互时，相关流程不得执行。
- 不假定 Host 提供 Sub-Agent、多 Agent 或原生审批 UI；角色职责可由同一个 Host Agent 按序履行。

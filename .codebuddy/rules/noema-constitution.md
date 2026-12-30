# Noema Constitution

## 使命

Noema 使任何 Host Agent 都能以一致、可追溯、受治理的方式接收资料、形成证据、检索知识，并通过受控变更演进知识资产。

## 最高原则

1. **Knowledge 是正式资产，写入必须受控。** 任何 Knowledge 的创建、更新、删除都只能通过 Candidate 完成。
2. **证据链必须可追溯。** Knowledge 依赖 Evidence，Evidence 依赖 Source；链条断裂即知识无效。
3. **事实与判断分离。** Runtime 只返回确定性事实；语义判断由 Host Agent 做出并明确标注。
4. **不破坏已有数据。** 无法确认状态时停止，等待人工处理；不猜测、不覆盖、不级联。
5. **Host 可替换。** 领域语义不依赖任何 Host 产品。

## 核心不变量

- 所有正式数据写入经 Tools；Host Agent 不直接修改 `data/`。
- ID 由 Tools 分配，永久唯一，删除后不复用。
- Source 原始内容不可变；Evidence 创建后不可修改。
- Knowledge Markdown 是唯一权威数据源；有效性动态判断、不持久化。
- One Candidate = One Knowledge Change。
- 单写者；写操作串行化；文件原子替换。
- 日志可关闭，日志管理外置；Noema 不保存对话或模型推理过程。

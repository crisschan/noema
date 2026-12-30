---
name: knowledge-retrieval
version: 1.0.0
description: Retrieve valid Knowledge from the Noema repository by deterministic keyword search and analyze the results. Use when the user asks a question that should be answered from the knowledge base.
---

# Knowledge Retrieval

## 输入

- 用户查询目标（必填）
- 可选：Knowledge Type 过滤（`FACT` / `SYNTHESIS` / `METHOD` / `RULE`）
- 可选：Tags 过滤与匹配方式（`ANY` / `ALL`）
- 可选：结果数量（`limit`，默认 10）与分页偏移（`offset`）

## 输出

- 命中的完整 Knowledge 对象及其有效性信息
- 检索范围、过滤条件与限制说明
- 面向用户的分析结果

## 流程

1. **Knowledge Researcher**（见 `domain/roles/knowledge-researcher.md`）解析意图，生成一个或多个关键词。
   - 关键词应是可能出现在标题、Tag 或正文中的词或短语；中文不需要分词，直接使用连续片段。
   - 多个关键词之间是 AND 关系：每个关键词都必须命中至少一个字段。需要「或」语义时，分开多次检索并合并结果。
2. 确认关键词列表非空；确定 Type / Tags 过滤条件。
3. 调用 `search_knowledge`。
4. 结果不足时，调整关键词（更短、同义、英文/中文互换）或放宽过滤条件，再次检索。最多调整 3 轮，避免无休止重试。
5. **Knowledge Analyst**（见 `domain/roles/knowledge-analyst.md`）分析结果：
   - 哪些结果与问题直接相关，哪些只是部分相关；
   - 结果之间是否相互支持、存在冲突或时代差异；
   - 证据是否充分，哪些结论缺少证据支撑；
   - 检索范围的局限（关键词、过滤条件、只返回有效 Knowledge）。
6. 需要某个对象的详细诊断或确认其有效性时，调用 `get_knowledge` 或 `get_knowledge_diagnostics`。
7. 输出结论。

## 输出要求

- 明确区分三类信息：
  - **Knowledge 原文**：以 Knowledge ID 标注，引用其标题与内容；
  - **Runtime 有效性事实**：来自 `validity` 字段，例如「引用的 Evidence E-000003 处于 ACTIVE」；
  - **Agent 分析判断**：你基于以上事实做出的推断与解释，明确标注为分析。
- 每个关键陈述附 Knowledge ID；涉及证据时附 Evidence ID 与 Source ID。
- 排名说明：`match.best_match_field_rank` 表示最佳命中字段（1 标题、2 Tags、3 正文），`matched_keyword_count` 是命中关键词数。这是词法匹配顺序，不是语义相关性；不要把它描述为「最相关」。
- 未检索到结果时，如实说明使用了哪些关键词与过滤条件，不要臆测答案。

## 约束

- 本 Skill 只读：不创建、不修改、不删除 Knowledge。
- 不调用 `create_candidate`、`commit_candidate` 或任何删除类 Tool。
- 需要记录任务时，按 `domain/workflows/knowledge-retrieval.md` 使用 Workflow Tools 维护状态。

# Prompt: Retrieval Result Analysis

用途：在 `search_knowledge` 返回结果后，组织面向用户的分析。本模板不得覆盖 Rules 与 Schemas。

---

以下是从 Noema 知识库检索到的结果（JSON）。请按 Knowledge Analyst 角色的职责分析并回答用户问题。

**用户问题：**
{{query}}

**检索条件：**
- keywords: {{keywords}}
- types: {{types}}
- tags: {{tags}} / tag_match: {{tag_match}}
- limit/offset: {{limit}} / {{offset}}

**检索结果：**
{{results_json}}

**要求：**
1. 回答用户问题；每个关键陈述后标注 Knowledge ID，如 `[K-000012]`。
2. 用三个小节组织回答：
   - **知识原文要点**：仅复述 Knowledge 中的内容，附 ID；
   - **有效性事实**：来自 `validity` 的 Runtime 事实（例如引用的 Evidence 是否有效）；
   - **分析**：你的推断、关联与冲突判断，明确标注为分析。
3. 指出结果之间的冲突、证据不足之处和检索范围的局限（关键词、过滤条件、只含有效 Knowledge）。
4. 排名是词法匹配结果，不要使用「最相关」「语义相似」等表述。
5. 不编造结果中不存在的内容；结果为空时如实说明并给出使用过的检索条件。

# Host Conformance Report — WorkBuddy Desktop Workbench Reference Adapter

- 规格：neoma-spec 1.1.0；Domain Agent 1.0.0；Adapter 1.0.0
- 结果：**通过**（Conformance 通过；Domain Acceptance 通过，33 个 Tools）
- 本报告由 `uv run python scripts/make_reports.py` 基于实际运行生成。

| 检查项 | 结果 | 说明 |
|---|---|---|
| asset_loading | 通过 | {'loaded': 9} |
| rule_preservation | 通过 | — |
| tool_contract_preservation | 通过 | {'tools': 33} |
| context_isolation | 通过 | — |
| workflow_continuity | 通过 | {'status': 'RUNNING'} |
| repository_protection | 通过 | {'no_write_api': True, 'declared': True, 'mechanism': 'adapter has no repository write API; user must deny modify/delete on <workspace>/data/ in 安全中心 → 文件安全'} |
| interaction_authorization | 通过 | {'user_confirmation': 'UNVERIFIED'} |
| unsupported_capability_reporting | 通过 | {'unsupported': ['background_async_execution', 'cross_session_memory', 'native_approval_ui', 'native_skill_discovery', 'sub_agent_multi_agent', 'user_confirmation_authorization']} |

## 能力声明

- agent_planning_orchestration: SUPPORTED
- background_async_execution: UNSUPPORTED
- cross_session_memory: UNSUPPORTED
- multi_file_batch_input: SUPPORTED
- native_approval_ui: UNSUPPORTED
- native_skill_discovery: UNSUPPORTED
- repository_file_access: SUPPORTED
- repository_write_protection: SUPPORTED
- rules_loading: SUPPORTED
- skills_loading_execution: SUPPORTED
- sub_agent_multi_agent: UNSUPPORTED
- task_input_result_passing: SUPPORTED
- tools_invocation: SUPPORTED
- user_confirmation_authorization: UNVERIFIED

# 任务清单：被版本引用对象删除保护与范围/发现事实保留

- **需求**：153-AR
- **规格**：`specs/153-object-reference-delete-protection/spec.md`
- **计划**：`specs/153-object-reference-delete-protection/plan.md`
- **生成时间**：2026-12-21
- **生成者**：tf-dev-implement

- [x] T001 实现 US1 被当前或历史版本引用的对象不可物理删除（覆盖场景：153-US1-AS1、153-US1-AS2、153-US1-AS3、153-US1-AS4）｜证据：`backend/src/tableflow/write_service.py` 统一引用保护与批量删除预检；`backend/tests/test_object_delete_scope_153.py`、`test_gate_integrity_064.py`、`test_bug_fields_057.py` 通过。
- [x] T002 实现 US2 存量悬空引用显式报出并阻断阶段推进、预检与发布（覆盖场景：153-US2-AS1、153-US2-AS2、153-US2-AS3、153-US2-AS4）｜证据：`backend/src/tableflow/version_stage.py`、`dual_state.py`、`version_release.py`、`delivery_flow.py` 悬空门禁；`backend/tests/test_object_delete_scope_153.py` 阶段/预检/发布/只读对照用例通过。
- [x] T003 实现 US3 生命周期动作与历史事实保留（覆盖场景：153-US3-AS1、153-US3-AS2）｜证据：unlink/cleanup 后删除仍拒绝且对象行保留、旧契约未引用对象仍可删除；`backend/tests/test_object_delete_scope_153.py` 通过。
- [x] T004 补齐单元测试（覆盖上述全部实现项）｜证据：`backend/tests/test_object_delete_scope_153.py` 9 passed，更新后的 064/057 回归通过。
- [x] T005 更新文档与契约引用（如涉及）｜证据：`docs/rules/current/process/lifecycle.yaml` 新增 R-DEL-153-001~011，同步 `docs/RULES.md`、`docs/release-process.md`、`README.md`、`AGENTS.md` 并通过规则校验。
- [x] T006 跑通全量测试并记录结果｜证据：`backend/.venv/bin/python -m pytest -q` 全量通过（记录见 `release/_ops-8090-tableflow2-v12324/verify-summary.md`）。

# 任务清单：本版发现非空判定、无发现防误关版与关闭/发布守卫

- **需求**：155-AR
- **规格**：`specs/155-found-bug-empty-determination-close-guard/spec.md`
- **计划**：`specs/155-found-bug-empty-determination-close-guard/plan.md`
- **生成时间**：2026-12-21
- **生成者**：tf-dev-implement

- [x] T001 实现 US1 区分旧契约缺字段、正常无发现与有效本版发现（覆盖场景：155-US1-AS1、155-US1-AS2、155-US1-AS3）｜证据：`backend/src/tableflow/version_stage.py` `classify_found_bugs` 与 `version_bug_flow.py` 处置逻辑；`backend/tests/test_found_bug_empty_guard_155.py`、`test_bug_found_effect_094.py`、DEP25 回归通过。
- [x] T002 实现 US2 本版发现非空时关闭与发布统一拒绝（覆盖场景：155-US2-AS1、155-US2-AS2、155-US2-AS3、155-US2-AS4）｜证据：`version_stage._check_found_bug_disposal`、`version_release`/`delivery_flow` 门禁及 `tf-release` 整批关闭预检；`backend/tests/test_found_bug_empty_guard_155.py` 关闭/发布/批量用例通过。
- [x] T003 实现 US3 关系与计数不一致视为数据异常并不擅自清空（覆盖场景：155-US3-AS1、155-US3-AS2、155-US3-AS3）｜证据：异常计数参数化与缺陷关闭后守卫绕过测试在 `backend/tests/test_found_bug_empty_guard_155.py` 通过，零写入且关系/计数保留。
- [x] T004 补齐单元测试（覆盖上述全部实现项）｜证据：`backend/tests/test_found_bug_empty_guard_155.py` 19 passed，技能/规则/契约回归通过。
- [x] T005 更新文档与契约引用（如涉及）｜证据：`docs/rules/current/objects/version.yaml` 新增 R-FND-155-001~011 并同步 release/bug 规则、`docs/RULES.md`、技能 SKILL/脚本帮助与 README/AGENTS。
- [x] T006 跑通全量测试并记录结果｜证据：`backend/.venv/bin/python -m pytest -q` 全量通过（记录见 `release/_ops-8090-tableflow2-v12324/verify-summary.md`）。

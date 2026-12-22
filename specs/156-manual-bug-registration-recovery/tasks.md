# 任务清单：手工缺陷登记失败恢复完整性与职责分工

- **需求**：156-AR
- **规格**：`specs/156-manual-bug-registration-recovery/spec.md`
- **计划**：`specs/156-manual-bug-registration-recovery/plan.md`
- **生成时间**：2026-12-22
- **生成者**：tf-dev-implement

- [x] T001 预览/确认单补齐后续步骤顺序与角色/凭据/条件、caller 能力与步骤绑定（覆盖场景：156-US1-AS1、156-US1-AS2、156-US1-AS3）｜证据：`skills/tf-register/scripts/tf_register.py` 的 `next_steps`/`caller`/`_enrich_steps` 与确认号绑定；`backend/tests/test_registration_recovery_156.py::test_156_preview_steps_roles_and_no_new_cases` 通过；确认单不展示用例/不新增 `new_cases`（086 回归通过）。
- [x] T002 分步执行/恢复先回读实际状态，只补未完成步骤，不重复缺陷/用例/关联、不覆盖首次关闭字段（覆盖场景：156-US2-AS1、156-US2-AS2、156-US2-AS3、156-US2-AS4）｜证据：`tf_register.py::apply_plan`、`_steps_for_bug_entry`、`_reconcile_version_group`；`test_156_dev_apply_partial_then_dev_retry_then_test_recovery_and_idempotent`、`test_156_new_bug_before_write_retry_and_version_reconcile` 通过。
- [x] T003 任一必需步骤未完成不报告整体成功，回执含已完成/未完成步骤、角色凭据与恢复入口；身份项目开发不能绕过测试建例/关联（覆盖场景：156-US2-AS1、156-US2-AS2、156-US3-AS5）｜证据：`tf_register.py` 步骤回执与失败错误；`backend/src/tableflow/identity.py` 角色校验；`test_registration_recovery_156.py` 断言 `result=failed`/`completed_steps`/`pending_steps`/`recovery` 与 403 失败审计。
- [x] T004 版本处置回执对账、安全补齐缺失关闭字段/保留首次理由时间、冲突停止报告；幂等/换主体/混合批次/旧契约兼容（覆盖场景：156-US3-AS1、156-US3-AS2、156-US3-AS3、156-US3-AS4、156-US3-AS5）｜证据：`_version_disposal_problems`/`_reconcile_version_group`/`_version_relation_problems`；`test_156_new_bug_before_write_retry_and_version_reconcile` 部分处置补齐与关系冲突场景通过；既有 `test_bugfix_1213.py`、`test_found_bug_version_disposal_dep25.py`、`test_found_bug_empty_guard_155.py`、`test_dual_state_117_118.py` 回归通过。
- [x] T005 同步技能文档/已安装技能并补回归、静态检查与证据（覆盖场景：156-US1-AS1、156-US3-AS4）｜证据：`skills/tf-register/SKILL.md` 新增 156/157 说明；`.dsh/skills` 与 `~/.dsh/skills` MANIFEST 校验通过；`backend/tests/test_registration_recovery_156.py` 及全量/静态结果见 `release/_ops-8090-tableflow2-v12328/verify-summary.md`。
- [x] T006 修复 BUG-v1.23.28-01：身份模型与旧契约/未迁移项目缺陷关联用例权限校验前移，非测试主体 PATCH/批量写 403 零写入零写代次并留脱敏失败审计（覆盖场景：156-US2-AS1、156-US2-AS2、156-US2-AS3、156-US3-AS4）｜证据：`backend/src/tableflow/identity.py`、`backend/tests/test_bugfix_v12331_156_157.py::test_bug_12328_01_identity_and_legacy_bug_link_only_test_role` 通过；脱敏审计含角色/对象/动作/原因，无凭据。
- [x] T007 修复 BUG-v1.23.28-02：同确认单并发恢复/其他主体完成部分步骤时回读幂等、两回执一致成功、不重复写/不重复递增代次/无多余失败审计（覆盖场景：156-US3-AS1、156-US3-AS2、156-US3-AS3、156-US3-AS5）｜证据：`backend/src/tableflow/confirmation.py`、`backend/src/tableflow/write_service.py`、`backend/src/tableflow/app.py`、`skills/tf-register/scripts/tf_register.py`；`test_bug_12328_02_concurrent_manual_bug_apply_converges_consistent`、`test_bug_12328_02_partial_recovery_concurrent_and_baseline_conflict` 多轮通过；写代次/row.batch 成功审计单次、无额外失败审计。
- [x] T008 补齐 v1.23.31 回归、技能同步（~/.dsh/skills MANIFEST）与全量/静态/前端验证证据（覆盖场景：156-US1-AS1、156-US1-AS2、156-US1-AS3、156-US2-AS4、156-US3-AS1~AS5）｜证据：`release/_ops-8090-tableflow2-v12331/verify-summary.md`、`test_bugfix_v12331_156_157.py`、相关回归、后端全量 pytest、前端测试/构建与 ruff/契约/规则检查；未修改 v1.23.31 用例/第二灯清单与 v1.23.33 spec/用例/灯位。


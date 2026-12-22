# 任务清单：确认单基线完整绑定与实际批写同事务原子校验

- **需求**：157-AR
- **规格**：`specs/157-confirmation-baseline-atomic/spec.md`
- **计划**：`specs/157-confirmation-baseline-atomic/plan.md`
- **生成时间**：2026-12-22
- **生成者**：tf-dev-implement

- [x] T001 确认单完整绑定内容/目标/发现版本/version_effect/受影响版本基线/后续步骤与操作摘要，预览可回读（覆盖场景：157-US1-AS1、157-US1-AS2、157-US1-AS3）｜证据：`skills/tf-register/scripts/tf_register.py::build_plan` 输出 `target_baseline`/`version_baseline`/`expected_revision`/`confirmation_binding`；`test_confirmation_baseline_157.py::test_157_preview_binding_old_confirm_rejected_and_new_confirm_succeeds` 通过。
- [x] T002 服务端写事务内重读目标/版本快照并校验确认绑定与操作摘要，冲突整批零写入、定位对象/字段/预期实际基线并保留脱敏失败审计（覆盖场景：157-US2-AS1、157-US2-AS2、157-US2-AS3、157-US2-AS4、157-US2-AS5）｜证据：`backend/src/tableflow/confirmation.py`、`write_service.py::apply_row_batch`、`app.py::agent_batch_rows`；`test_157_mixed_batch_single_target_change_zero_partial_write`、`test_157_server_transaction_validation_diff_fields_replay_and_missing_target` 通过。
- [x] T003 旧确认冲突后重试/状态恢复仍失效、不静默换新确认；重新预览新确认可成功；新确认后再次变化同样拒绝（覆盖场景：157-US3-AS1、157-US3-AS2、157-US3-AS4、157-US3-AS5）｜证据：确认失败审计永久失效与重新预览流程；`test_157_old_confirm_revoked_after_conflict_even_state_restored_and_server_idempotent`、`test_157_preview_binding_old_confirm_rejected_and_new_confirm_succeeds` 通过。
- [x] T004 超时/未知/并发重复请求幂等重放与只读对账，不重复缺陷/需求/关联/version_effect/版本处置/写代次；R-REL-010 分步恢复仍受基线校验（覆盖场景：157-US3-AS3、157-US3-AS4、157-US3-AS5）｜证据：`confirmation_replay` 路由只读幂等与 `apply_row_batch` 审计校验；`test_157_server_transaction_validation_diff_fields_replay_and_missing_target` 断言重放不增写代次/业务变更；`test_registration_recovery_156.py` 恢复路径与 `test_bugfix_1213.py` 回归通过。
- [x] T005 同步技能文档/已安装技能，保持旧契约与既有确认/关闭/发布/版本处置回归，不新增表/字段/契约（覆盖场景：157-US1-AS1、157-US3-AS2、157-US3-AS4、157-US3-AS5）｜证据：`skills/tf-register/SKILL.md`；`.dsh/skills` 与 `~/.dsh/skills` MANIFEST 校验；`test_skill_tf_register_082.py`、`test_skill_tf_register_086.py`、`test_skill_register_bug_default_094.py`、`test_found_bug_version_disposal_dep25.py`、`test_found_bug_empty_guard_155.py`、`test_dual_state_117_118.py` 回归通过；证据见 `release/_ops-8090-tableflow2-v12328/verify-summary.md`。
- [x] T006 修复 BUG-v1.23.28-03：确认单批写串行加锁先复核已提交审计再校验基线/写入/记代次，并发同确认单只读幂等重放不重复写/不重复递增 write_epoch/不重复成功审计；冲突/外部基线变化零写零代次脱敏失败审计（覆盖场景：157-US2-AS1、157-US2-AS2、157-US2-AS3、157-US3-AS3、157-US3-AS4）｜证据：`backend/src/tableflow/write_service.py`、`backend/src/tableflow/confirmation.py`、`backend/src/tableflow/app.py`、`skills/tf-register/scripts/tf_register.py`；`test_bug_12328_03_concurrent_same_confirmation_requirement_single_write` 多轮通过（写代次 +1、业务变更 +13、row.batch 成功审计 1 条、顺序重放零新增）。
- [x] T007 补齐 v1.23.31 回归、技能同步（~/.dsh/skills MANIFEST）与全量/静态/前端验证证据（覆盖场景：157-US1-AS1、157-US1-AS2、157-US1-AS3、157-US2-AS4、157-US3-AS1~AS5）｜证据：`release/_ops-8090-tableflow2-v12331/verify-summary.md`、`test_bugfix_v12331_156_157.py`、`test_confirmation_baseline_157.py`、`test_registration_recovery_156.py` 等回归、后端全量 pytest、前端测试/构建与 ruff/契约/规则检查；未修改 v1.23.31 用例/第二灯清单与 v1.23.33 spec/用例/灯位。


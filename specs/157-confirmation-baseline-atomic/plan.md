# 实现计划：确认单基线完整绑定与实际批写同事务原子校验

- **需求**：157-AR
- **规格**：`specs/157-confirmation-baseline-atomic/spec.md`
- **生成时间**：2026-12-22
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 确认单完整绑定登记内容、目标与版本基线（P0）

- 覆盖场景：157-US1-AS1、157-US1-AS2、157-US1-AS3
- 实现要点：确认单为每项绑定内容/目标对象、`target_baseline`（存在性或当前目标字段快照/预期修订）、缺陷发现版本/来源/预计 `version_effect`、`version_baseline`（版本标识、发布状态、⑥、本版发现关系/计数、发布条件、关闭字段等完整可见快照与 `expected_revision`）；确认号覆盖登记内容、目标、版本基线、后续步骤/调用主体及批写操作摘要；预览回执可核对顶层/条目基线；内容、目标、发现版本、version_effect、步骤条件或受影响版本业务状态变化使旧确认号失效并需重新读取/预览/确认；不新增业务表/必填字段/契约，旧契约字段/确认期兼容。
- 影响面：`skills/tf-register/scripts/tf_register.py`、`skills/tf-register/SKILL.md`。
- 验证方式：`backend/tests/test_confirmation_baseline_157.py::test_157_preview_binding_old_confirm_rejected_and_new_confirm_succeeds`；`test_skill_tf_register_082.py::test_user_edit_changes_confirmation_id`、`test_skill_register_bug_default_094.py` 回归。

### US2 实际批写时服务端在同一写事务内核验基线并整批拒绝冲突（P0）

- 覆盖场景：157-US2-AS1、157-US2-AS2、157-US2-AS3、157-US2-AS4、157-US2-AS5
- 实现要点：`tf-register --apply` 将确认绑定随 `/api/agent/tables/batch` 提交；新增后端 `confirmation.py` 在 `apply_row_batch` 取得写事务锁后重读当前目标行/版本行快照，与确认绑定逐字段比对并核对操作摘要；无新建/更新项的恢复路径同样走服务端校验；普通关闭/批量关闭/版本处置/通用行更新/关系计数等任何基线变化导致冲突整批零业务写入（不建/改需求/依赖/缺陷、不写关联/用例/version_effect/版本字段），错误定位对象、字段与预期/实际基线并保留脱敏失败审计（无 API Key/口令）；旧确认失败后永久失效（复用既有 write_audit 记录），不依赖客户端最后读取窗口。
- 影响面：`backend/src/tableflow/confirmation.py`（新增）、`backend/src/tableflow/write_service.py`、`backend/src/tableflow/app.py`、`skills/tf-register/scripts/tf_register.py`。
- 验证方式：`test_confirmation_baseline_157.py::test_157_preview_binding_old_confirm_rejected_and_new_confirm_succeeds`、`test_157_mixed_batch_single_target_change_zero_partial_write`、`test_157_server_transaction_validation_diff_fields_replay_and_missing_target`；`test_found_bug_version_disposal_dep25.py`、`test_bugfix_1213.py`、`test_dual_state_117_118.py` 回归。

### US3 冲突后重读/重新预览/重新确认、重试幂等与分步恢复（P1）

- 覆盖场景：157-US3-AS1、157-US3-AS2、157-US3-AS3、157-US3-AS4、157-US3-AS5
- 实现要点：旧确认冲突后重试/重复提交持续拒绝且零业务写入，即使业务状态恢复到旧确认生成时相同值也不得复活，不静默替换新确认号；重新读取最新状态、重新预览得到绑定最新基线的不同确认号后可正常完成登记/处置/建例/关联，新确认后基线再次变化同样拒绝；相同确认单/操作摘要已成功时服务端只读幂等重放，不重复写入/递增写代次，失败/未成功请求按当前基线重新校验并保留脱敏审计；R-REL-010 分步恢复仅补未完成步骤且仍受确认/当前基线/权限校验，冲突时保留已登记缺陷与历史、拒绝剩余新写入；覆盖目标缺失/版本不存在、单字段/单版本变化、客户端提交最新字段仍带旧确认等边界。
- 影响面：`backend/src/tableflow/confirmation.py`、`backend/src/tableflow/app.py`、`backend/src/tableflow/write_service.py`、`skills/tf-register/scripts/tf_register.py`、`backend/tests/test_confirmation_baseline_157.py`。
- 验证方式：`test_confirmation_baseline_157.py::test_157_old_confirm_revoked_after_conflict_even_state_restored_and_server_idempotent`、`test_157_server_transaction_validation_diff_fields_replay_and_missing_target`、`test_157_preview_binding_old_confirm_rejected_and_new_confirm_succeeds`；既有 082/086/094/DEP-25-BR/155/双状态/迁移回归。

## 验证

- 单测范围：`backend/tests/test_confirmation_baseline_157.py`、`test_registration_recovery_156.py`、既有确认/登记/版本处置/关闭/发布/旧契约回归。
- 验证命令：`backend/.venv/bin/python -m pytest -q`；`ruff check .`；契约/漂移/技能字段/规则/规则文档检查。
- 结论：结果与证据记录于 `release/_ops-8090-tableflow2-v12328/verify-summary.md`；未修改 v1.23.28 用例/第二灯清单，未改 v1.23.29 spec/用例/灯位，未发布部署。

## v1.23.31 修复补充（BUG-v1.23.28-03）

- **FIX-157-001 / FIX-157-002 / FIX-157-003（BUG-v1.23.28-03 / 157-AR-C08）**：批写路由不再在外层提前记录写代次；`write_service.apply_row_batch` 在 `BEGIN IMMEDIATE` 取得写锁后串行完成“成功/失败审计复核 + 当前目标/版本基线校验 + 业务写入 + 一次写代次累计”；同主体同确认单同操作并发重放返回只读幂等成功（跳过业务写入、写代次递增与成功 row.batch 审计），冲突/旧确认/外部基线变化仍整批零写入、零写代次、零成功审计并留脱敏失败审计；`confirmation.confirmation_status` + 技能重放回执处理计划重建竞态（已存在/重放），保持旧契约确认单失效兼容；不新增表/字段/契约/业务口径，既有 157 场景与回归保留。
- **验证**：新增 `backend/tests/test_bugfix_v12331_156_157.py` 并发多轮（写代次 +1、业务变更单次、成功批写审计 1 条、冲突拒绝零写）；既有 157/登记/发布回归与全量后端/前端/静态检查通过；证据见 `release/_ops-8090-tableflow2-v12331/verify-summary.md`。


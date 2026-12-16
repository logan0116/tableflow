# 任务清单：需求与Bug统一登记

- **需求**：082-AR
- **规格**：`specs/082-unified-registration/spec.md`
- **计划**：`specs/082-unified-registration/plan.md`
- **生成时间**：2026-12-16
- **生成者**：tf-dev-implement

- [x] T001 实现US1需求不挂版本登记（覆盖场景：082-US1-AS1、082-US1-AS2、082-US1-AS3、082-US1-AS4、082-US1-AS5）｜证据：`tf_register.py`去除版本参数/版本写入，保留五种分派；`test_requirement_registration_is_versionless`、`test_requirement_rejects_version_and_missing_source`覆盖
- [x] T002 实现US2 bug登记字段、来源、发现版本与追加证据（覆盖场景：082-US2-AS1、082-US2-AS2、082-US2-AS3、082-US2-AS4、082-US2-AS5、082-US2-AS6）｜证据：`_bug_plan`；`board@5.yaml`来源收口与必填；`test_bug_registration_requires_fields_source_and_confirmation`、`test_batch_confirmation_and_source_test`、`test_migration_source_mapping`覆盖
- [x] T003 实现US3批确认、确认号与子函数接口（覆盖场景：082-US3-AS1、082-US3-AS2、082-US3-AS3、082-US3-AS4、082-US3-AS5）｜证据：`build_plan`/`apply_plan`、`confirmation_id`、`--apply --confirm`；`test_user_edit_changes_confirmation_id`覆盖修改后旧号失效
- [x] T004 同步契约、模板、来源迁移脚本和适配（覆盖全部实现项）｜证据：`board@5.yaml`、`data/template_board5.py`、`backend/scripts/migrate_bug_fields_082.py`；现有`tf-test-check`来源、`journey_flow`来源与测试模板同步适配
- [x] T005 规则落盘、全量测试与回读（覆盖全部实现项）｜证据：`rules.py` P7/P8/P9/P10并重生成`rules.md`；`test_skill_tf_register_082.py` 6条通过；后端全量通过；前端既有测试与构建通过

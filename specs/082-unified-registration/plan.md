# 实现计划：需求与Bug统一登记

- **需求**：082-AR
- **规格**：`specs/082-unified-registration/spec.md`
- **生成时间**：2026-12-16
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 需求登记不再挂版本（P1）

- 覆盖场景：082-US1-AS1、082-US1-AS2、082-US1-AS3、082-US1-AS4、082-US1-AS5
- 实现要点：`tf-register`移除版本参数与版本写入，保留`in_place`/`change`/`cross`/`new_spec`/`out_of_board`分派；独立需求建行、依赖需求建行、就地修订、不进看板均不再关联或修改版本。
- 影响面：`skills/tf-register/scripts/tf_register.py`、`skills/tf-register/SKILL.md`
- 验证方式：`test_requirement_registration_is_versionless`；`test_requirement_rejects_version_and_missing_source`；B预检确认不带版本参数时正常登记。

### US2 Bug登记字段完整且来源单一（P1）

- 覆盖场景：082-US2-AS1、082-US2-AS2、082-US2-AS3、082-US2-AS4、082-US2-AS5、082-US2-AS6
- 实现要点：`tf-register`新增bug登记，必填标题/状态open/严重度/来源/发现版本/证据；来源只允许`test`/`manual`；发现版本必须显式给出且存在；本版不改版本状态；已有bug编号只追加证据/关联并保留首次发现版本。
- 影响面：`tf_register.py`、`board@5.yaml`、`data/template_board5.py`、`migrate_bug_fields_082.py`、`tf-test-check.py`来源映射、`journey_flow.py`
- 验证方式：`test_bug_registration_requires_fields_source_and_confirmation`、`test_batch_confirmation_and_source_test`、`test_migration_source_mapping`、`test_contract_046`。

### US3 一批登记只确认一次（P1）

- 覆盖场景：082-US3-AS1、082-US3-AS2、082-US3-AS3、082-US3-AS4、082-US3-AS5
- 实现要点：默认只出确认单并给出`confirmation_id`；用户修改输入或看板状态变化后确认号变化，旧号不能写入；`--apply --confirm <id>`一次写入一批；`build_plan`/`apply_plan`作为子函数供其他技能调用；批内任一项预检失败不写任何项。
- 影响面：`tf_register.py`、`SKILL.md`
- 验证方式：`test_batch_confirmation_and_source_test`、`test_user_edit_changes_confirmation_id`、`test_requirement_rejects_version_and_missing_source`。

## 验证

- 单测范围：`tf-register`端到端、契约字段、bug来源迁移映射、技能回归。
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`；`cd frontend && npm test && npm run build`。
- 结论：后端全量测试通过；前端既有测试与构建通过。

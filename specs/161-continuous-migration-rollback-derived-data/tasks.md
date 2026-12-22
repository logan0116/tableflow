# 任务清单：161-AR

- **需求**：161-AR
- **规格**：`specs/161-continuous-migration-rollback-derived-data/spec.md`
- **计划**：`specs/161-continuous-migration-rollback-derived-data/plan.md`
- **生成时间**：2026-12-22
- **生成者**：tf-dev-implement

- [x] T001 实现/验证 US1 连续迁移回退恢复计算字段与派生数据（覆盖场景：161-US1-AS1、161-US1-AS2、161-US1-AS3、161-US1-AS4）｜证据：project_migration.py、`backend/tests/test_migration_rollback_derived_161.py` 通过；project_migration._recompute_project_computed 在回退事务内按恢复后的字段/绑定重算全部受影响表；8→7 恢复旧字段。
- [x] T002 实现/验证 US2 新写入拒绝、快照缺失/损坏拒绝、失败整事务零写入与失败审计（覆盖场景：161-US2-AS1、161-US2-AS2、161-US2-AS3、161-US2-AS4）｜证据：project_migration.py、`backend/tests/test_migration_rollback_derived_161.py` 通过；_require_rollback_preflight 校验来源绑定/双状态映射/字段配置/行原始数据快照，缺失/损坏拒绝不猜默认值；write_epoch 新。
- [x] T003 实现/验证 US3 历史契约读取、旧契约兼容与既有迁移回归（覆盖场景：161-US3-AS1、161-US3-AS2、161-US3-AS3、161-US3-AS4）｜证据：project_migration.py、`backend/tests/test_migration_rollback_derived_161.py` 通过；恢复字段表/行 data/绑定后通过 /api/tables 读取验证 board@7/board@5 旧字段与计算值；不新增契约字段/入口/权限/账本格式；1。
- [x] T004 补齐全量/静态/前端回归与证据（覆盖场景：161-US1-AS1、161-US1-AS2、161-US1-AS3、161-US1-AS4、161-US2-AS1、161-US2-AS2、161-US2-AS3、161-US2-AS4、161-US3-AS1、161-US3-AS2、161-US3-AS3、161-US3-AS4）｜证据：`release/_ops-8090-tableflow2-v12329/verify-summary.md`、`backend/tests/test_migration_rollback_derived_161.py`、后端全量 pytest 与静态/前端检查结果；不修改 v1.23.29 用例/第二灯清单及 v1.23.31 spec/用例/灯位。

# 任务清单：连续迁移回退保留前次迁移身份

- **需求**：147-AR
- **规格**：`specs/147-migration-rollback-identity/spec.md`
- **计划**：`specs/147-migration-rollback-identity/plan.md`

- [x] T001 迁移预检/账本保存每条迁移的直接来源完整绑定快照（契约、revision/digest/bound_at、来源 migration_id、来源 write_epoch 及别名），连续迁移 5→7→8 各自保存来源身份（覆盖场景：147-US1-AS1、147-US2-AS1）｜证据：backend/src/tableflow/project_migration.py、backend/tests/test_migration_rollback_identity_147.py
- [x] T002 回退按来源快照原样恢复绑定身份/代次/元数据：真实 5→7→8→7→5 逐级成功、旧字段/行数据/旧契约读取恢复、全部迁移记录保留且仅目标记录置 rolled_back+时间（覆盖场景：147-US1-AS1、147-US1-AS2、147-US2-AS2）｜证据：backend/tests/test_migration_rollback_identity_147.py
- [x] T003 写后回退严格拒绝且零写入（各层级均不能绕过 write_epoch）、身份错配返回 migration_identity_mismatch、缺失/重复回退拒绝零写入、失败事务回滚且新增脱敏失败审计；管理接口返回 error_code 并校验迁移归属项目（覆盖场景：147-US1-AS3、147-US2-AS2）｜证据：backend/src/tableflow/app.py、backend/tests/test_migration_rollback_identity_147.py
- [x] T004 重复 identity/init/中断恢复在迁移后与回退后不清空/重置 migration_id、write_epoch、迁移账本/绑定元数据与业务数据；完成 107/115/122/143 与旧契约回归、后端全量、前端测试构建及静态契约检查（覆盖场景：147-US2-AS3）｜证据：backend/tests/test_migration_rollback_identity_147.py（4 passed）；backend/.venv/bin/python -m pytest -q（944 passed）；前端 41 passed + build；ruff/契约/漂移/规则/技能字段检查通过

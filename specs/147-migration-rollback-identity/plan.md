# 实现计划：连续迁移回退保留前次迁移身份

- **需求**：147-AR
- **规格**：`specs/147-migration-rollback-identity/spec.md`
- **基线修订**：首次

## 实现项

### US1 连续迁移逐级回退并原样恢复前一绑定身份（P0）

- 覆盖场景：147-US1-AS1、147-US1-AS2、147-US1-AS3
- 实现要点：`backend/src/tableflow/project_migration.py` 的 `preflight` 持久化来源绑定完整快照：`source_binding`（explicit/contract/board/protocol/contract_revision/contract_digest/bound_at/migration_id/write_epoch）及来源别名；`begin_migration` 将完整预检写入 `project_migrations.preflight`，每条连续迁移记录保存其直接来源身份（5→7 来源 5，7→8 来源 7 含 PM7 migration_id/epoch）。`rollback_migration` 按当前迁移记录 preflight 的来源快照原样恢复 `project_contracts`（显式来源恢复 contract/revision/digest/bound_at/migration_id/write_epoch；隐式旧项目删除绑定回到隐式 board@5），不再把 migration_id 置空/epoch 归零；仅把目标迁移记录置 `rolled_back` 并写 `rolled_back_at`，全部历史迁移记录保留；写后 `write_epoch` 变化严格拒绝（先于层级/契约检查，任一请求都不能绕过），身份错配返回 `migration_identity_mismatch`，缺失/重复回退拒绝；回退变更段包裹事务，异常回滚零写入。
- 影响面：`backend/src/tableflow/project_migration.py`。
- 验证方式：`backend/tests/test_migration_rollback_identity_147.py`、115/122/107 回归。

### US2 迁移记录来源元数据、HTTP 拒绝与兼容（P0）

- 覆盖场景：147-US2-AS1、147-US2-AS2、147-US2-AS3
- 实现要点：管理迁移 preflight/begin/apply/rollback 接口失败返回稳定 `error_code`（如 `migration_new_writes`/`migration_identity_mismatch`），失败前先回滚并写脱敏失败审计（无 Key/口令/Token）；apply/rollback 校验迁移属于路径项目，避免跨项目误操作；重复 identity/init 与中断恢复不清空 migration_id/write_epoch/迁移账本/绑定元数据，回退到 board@7/board@5 后旧项目保护按 143 拒绝静默重绑并保持历史与业务数据；真实 5→7→8→7→5 链路与旧契约读取/字段/行恢复一致，107/115/122/143 既有回归保持。
- 影响面：`backend/src/tableflow/app.py`、`backend/tests/test_migration_rollback_identity_147.py`。
- 验证方式：`backend/.venv/bin/python -m pytest -q`（全量 944 passed）、ruff、契约/漂移/规则/技能字段检查。

## 验证

- 单测范围：`backend/tests/test_migration_rollback_identity_147.py`
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`
- 结论：通过

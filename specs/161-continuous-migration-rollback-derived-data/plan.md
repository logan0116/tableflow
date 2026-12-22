# 实现计划：161-AR

- **需求**：161-AR
- **规格**：`specs/161-continuous-migration-rollback-derived-data/spec.md`
- **生成时间**：2026-12-22
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 无新业务写入的连续迁移逐级回退恢复计算字段与派生数据（P0）

- 覆盖场景：161-US1-AS1、161-US1-AS2、161-US1-AS3、161-US1-AS4
- 实现要点：连续迁移回退恢复计算字段与派生数据：project_migration._recompute_project_computed 在回退事务内按恢复后的字段/绑定重算全部受影响表；8→7 恢复旧字段/对象值/options 并重算为原 1/1/true；7→5 同样恢复；业务读取接口验证；连续 5→7→8→7→5→7→8 不累积残留
- 影响面：project_migration.py / app.py
- 验证方式：`cd backend && .venv/bin/python -m pytest -q tests/test_migration_rollback_derived_161.py` 与业务读取/管理接口断言；全量/静态/前端检查。

### US2 新业务写入后禁止直接回退与失败回退整事务零写入（P0）

- 覆盖场景：161-US2-AS1、161-US2-AS2、161-US2-AS3、161-US2-AS4
- 实现要点：新写入拒绝、快照缺失/损坏拒绝、失败整事务零写入与失败审计：_require_rollback_preflight 校验来源绑定/双状态映射/字段配置/行原始数据快照，缺失/损坏拒绝不猜默认值；write_epoch 新写入拒绝 migration_new_writes；回退事务异常整事务回滚，管理 API 捕获异常留脱敏失败审计并返回失败；仅更新被回退记录状态、保留账本/历史
- 影响面：project_migration.py / app.py
- 验证方式：`cd backend && .venv/bin/python -m pytest -q tests/test_migration_rollback_derived_161.py` 与业务读取/管理接口断言；全量/静态/前端检查。

### US3 连续迁移/回退、历史契约读取与旧契约兼容回归（P1）

- 覆盖场景：161-US3-AS1、161-US3-AS2、161-US3-AS3、161-US3-AS4
- 实现要点：历史契约读取、旧契约兼容与既有迁移回归：恢复字段表/行 data/绑定后通过 /api/tables 读取验证 board@7/board@5 旧字段与计算值；不新增契约字段/入口/权限/账本格式；107/115/122/117/143/147/144 回归保持
- 影响面：project_migration.py / app.py
- 验证方式：`cd backend && .venv/bin/python -m pytest -q tests/test_migration_rollback_derived_161.py` 与业务读取/管理接口断言；全量/静态/前端检查。

## 验证

- 单测范围：`backend/tests/test_migration_rollback_derived_161.py`、相关既有回归（见 tasks.md）及后端全量 pytest。
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`；`npx tsc --noEmit && npm test -- --run && npm run build`；ruff 与契约/漂移/技能字段/规则/规则文档检查。
- 结论：实现与自动化回归通过；证据区分开发自动化与后续测试 Agent 独立验收。

# 实现计划：已有业务数据旧项目身份初始化保护

- **需求**：143-AR
- **规格**：`specs/143-legacy-project-binding-guard/spec.md`
- **基线修订**：首次

## 实现项

### US1 正确识别项目类型，禁止静默改绑旧项目（P0）

- 覆盖场景：143-US1-AS1、143-US1-AS2、143-US1-AS3
- 实现要点：`backend/src/tableflow/identity.py` 新增 `_legacy_project_reason`，在写入前检查项目业务行数（`row_records` 关联项目表）、`project_inits` 旧拓扑数据、`project_migrations` 迁移历史；已有显式旧契约绑定的项目继续 `contract_mismatch` 拒绝。已有历史业务数据/旧拓扑/迁移历史的未绑定旧项目一律 409 `contract_mismatch` 拒绝，不执行 `bind_identity_project`/不建表/不建 Agent/Key；真正空白项目正常创建绑定/六表/双 Agent/独立 Key；无业务数据且无旧显式绑定的空壳仅补齐缺失结构；已绑定 board@8 的中断恢复项目重复初始化复用已有表/Agent/Key，保留契约、迁移身份、write_epoch、业务行与账本。
- 影响面：`backend/src/tableflow/identity.py`、`backend/src/tableflow/seed.py`（种子支持显式项目契约，用于测试/演示显式 board@8 夹具）。
- 验证方式：`backend/tests/test_legacy_identity_init_143.py`、127/128/133 回归。

### US2 拒绝零破坏、显式迁移与合法路径兼容（P0）

- 覆盖场景：143-US2-AS1、143-US2-AS2、143-US2-AS3
- 实现要点：拒绝发生在所有持久化前；仅管理入口失败审计记录脱敏失败信息（无 Key/口令/Token）。显式 project_migration 从旧项目迁移到 board@8 后重复 identity/init 幂等恢复、保留迁移身份/epoch/迁移账本/业务数据；旧契约未迁移前读取与迁移工具链保持。同步适配既有身份测试夹具为显式 board@8 启用（`_dual_seed` 显式绑定与 `skill_board` 身份测试夹具），不删减校验、不伪造状态；新增五类项目（真正空白/空壳/无绑定无旧拓扑旧数据/显式旧契约/board@8 中断恢复）专项覆盖拒绝零写入、旧状态保留、显式迁移后恢复与旧契约兼容。
- 影响面：`backend/tests/test_legacy_identity_init_143.py`、既有身份/迁移测试夹具；`backend/src/tableflow/identity.py`。
- 验证方式：`backend/.venv/bin/python -m pytest -q`（全量 944 passed）、ruff、契约/漂移/规则/技能字段检查。

## 验证

- 单测范围：`backend/tests/test_legacy_identity_init_143.py`
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`
- 结论：通过

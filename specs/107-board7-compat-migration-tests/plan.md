# 实现计划：board@6 兼容与 board@6→board@7 迁移回归

- **需求**：107-AR
- **规格**：`specs/107-board7-compat-migration-tests/spec.md`
- **基线修订**：首次

## 实现项

### US1 board@6/protocol@3 旧项目保持兼容（P1）

- 覆盖场景：107-US1-AS1、107-US1-AS2、107-US1-AS3、107-US1-AS4
- 实现要点：新增 `backend/tests/test_board7_compat_migration_107.py`，覆盖 board@6 capabilities、有效 Key 写入、旧身份/跨项目 Key 拒绝和通用写发布状态限制。
- 影响面：契约兼容测试、审计矩阵。
- 验证方式：运行新增 107 测试与全量测试。

### US2 board@6→board@7 显式迁移与回退限制（P1）

- 覆盖场景：107-US2-AS1、107-US2-AS2、107-US2-AS3、107-US2-AS4
- 实现要点：覆盖迁移预检/应用、账本、冻结窗口阻断、无新写入回退、有新写入拒绝回退与 capabilities 返回。
- 影响面：`backend/tests/test_board7_compat_migration_107.py`、审计矩阵。
- 验证方式：运行新增 107 测试与全量测试。

## 验证

- 单测范围：`backend/tests/test_board7_compat_migration_107.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

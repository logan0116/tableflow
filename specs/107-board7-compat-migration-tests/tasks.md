# 任务清单：board@6 兼容与 board@6→board@7 迁移回归

- **需求**：107-AR
- **规格**：`specs/107-board7-compat-migration-tests/spec.md`
- **计划**：`specs/107-board7-compat-migration-tests/plan.md`

- [x] T001 实现 US1 board@6/protocol@3 旧项目保持兼容（覆盖场景：107-US1-AS1、107-US1-AS2、107-US1-AS3、107-US1-AS4）｜证据：backend/tests/test_board7_compat_migration_107.py
- [x] T002 实现 US2 board@6→board@7 显式迁移与回退限制（覆盖场景：107-US2-AS1、107-US2-AS2、107-US2-AS3、107-US2-AS4）｜证据：backend/tests/test_board7_compat_migration_107.py
- [x] T003 补齐单元测试（覆盖上述全部实现项）｜证据：backend/tests/test_board7_compat_migration_107.py 通过
- [x] T004 更新文档与契约引用（如涉及）｜证据：docs/proposals/rule-compliance-matrix.yaml
- [x] T005 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q：814 passed

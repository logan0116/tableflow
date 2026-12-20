# 任务清单：迁移绑定与写入代次保护

- **需求**：122-AR
- **规格**：`specs/122-migration-binding-epoch-guard/spec.md`
- **计划**：`specs/122-migration-binding-epoch-guard/plan.md`

- [x] T001 实现 US1 同契约重复初始化不改写迁移身份与代次（覆盖场景：122-US1-AS1、122-US1-AS2、122-US1-AS3、122-US1-AS4）｜证据：backend/src/tableflow/contract_binding.py、identity.py
- [x] T002 实现 US2 回退校验迁移身份与业务写入历史（覆盖场景：122-US2-AS1、122-US2-AS2、122-US2-AS3、122-US2-AS4）｜证据：backend/src/tableflow/project_migration.py
- [x] T003 补齐重复初始化/写入后回退/身份不匹配/连续迁移回归测试｜证据：backend/tests/test_review_122_123.py 3 passed
- [x] T004 核对旧契约与全新项目兼容｜证据：旧契约拒绝改绑、全新绑定初始值；全量回归通过
- [x] T005 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q 全量通过（878 passed）

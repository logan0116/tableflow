# 任务清单：三表双状态结构与契约/数据迁移

- **需求**：117-AR
- **规格**：`specs/117-object-dual-state-schema/spec.md`
- **计划**：`specs/117-object-dual-state-schema/plan.md`

- [x] T001 实现 US1 三表统一开发状态与测试状态结构（覆盖场景：117-US1-AS1、117-US1-AS2、117-US1-AS3、117-US1-AS4）｜证据：docs/rules/contracts/board@8.yaml、docs/rules/contracts/protocol@5.md、data/template_board8.py
- [x] T002 实现 US2 旧项目兼容与显式迁移（覆盖场景：117-US2-AS1、117-US2-AS2、117-US2-AS3、117-US2-AS4）｜证据：backend/src/tableflow/project_migration.py、backend/src/tableflow/dual_state.py
- [x] T003 补齐契约/模板/迁移映射未知状态回归测试｜证据：backend/tests/test_dual_state_117_118.py 4 passed
- [x] T004 运行契约校验与字段漂移检查｜证据：check_contracts 通过、check_contract_drift 契约与模板字段一致
- [x] T005 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q 全量通过（853 passed）、frontend test/build 通过

# 任务清单：②测试责任、用例库与版本用例清单生命周期门禁

- **需求**：116-AR
- **规格**：`specs/116-case-manifest-lifecycle/spec.md`
- **计划**：`specs/116-case-manifest-lifecycle/plan.md`

- [x] T001 实现 US1 版本测试责任与用例/清单所有权（覆盖场景：116-US1-AS1、116-US1-AS2、116-US1-AS3、116-US1-AS4）｜证据：backend/src/tableflow/identity.py、version_create.py、version_test.py
- [x] T002 实现 US2 清单生命周期、闭合冻结与退回保留（覆盖场景：116-US2-AS1、116-US2-AS2、116-US2-AS3、116-US2-AS4、116-US2-AS5）｜证据：backend/src/tableflow/write_service.py、identity.py、version_test.py
- [x] T003 补齐多测试 Agent/清单冻结/换人重置回归测试｜证据：backend/tests/test_orchestration_manifest_115_116.py
- [x] T004 更新相关规则/接口文档说明｜证据：specs/116-case-manifest-lifecycle/spec.md、version_test/identity 实现
- [x] T005 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q 全量通过（849 passed）

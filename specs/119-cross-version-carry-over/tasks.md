# 任务清单：跨版本挂载、显式顺延与生命周期/发布规则

- **需求**：119-AR
- **规格**：`specs/119-cross-version-carry-over/spec.md`
- **计划**：`specs/119-cross-version-carry-over/plan.md`

- [x] T001 实现显式顺延与跨版本挂载（覆盖场景：119-US1-AS1、119-US1-AS2、119-US1-AS3、119-US1-AS4）｜证据：backend/src/tableflow/carry_flow.py
- [x] T002 实现生命周期/发布/关闭门禁与旧契约兼容（覆盖场景：119-US2-AS1、119-US2-AS2、119-US2-AS3、119-US2-AS4）｜证据：backend/src/tableflow/dual_state.py、version_release.py
- [x] T003 补齐顺延幂等/幂等环/发布关闭回归测试｜证据：backend/tests/test_carryover_closure_119_120.py
- [x] T004 更新规则/接口文档说明｜证据：docs/product/next/2026-12-20-redesign-rollout-closure.md
- [x] T005 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q 全量通过（860 passed）

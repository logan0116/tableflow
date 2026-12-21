# 任务清单：过期顺延识别与重新顺延

- **需求**：125-AR
- **规格**：`specs/125-carryover-staleness/spec.md`
- **计划**：`specs/125-carryover-staleness/plan.md`

- [x] T001 实现 US1 顺延记录状态轮次快照与有效性判定（覆盖场景：125-US1-AS1、125-US1-AS2、125-US1-AS3、125-US1-AS4）｜证据：backend/src/tableflow/db.py、backend/src/tableflow/carry_flow.py
- [x] T002 实现过期后显式重新顺延建立新快照并保留旧记录历史（覆盖场景：125-US1-AS4）｜证据：backend/src/tableflow/carry_flow.py、backend/tests/test_carryover_staleness_125.py
- [x] T003 实现 US2 幂等、目标失效、旧库缺快照保守无效与统一门禁（覆盖场景：125-US2-AS1、125-US2-AS2、125-US2-AS3、125-US2-AS4）｜证据：backend/src/tableflow/carry_flow.py、backend/src/tableflow/dual_state.py、backend/tests/test_carryover_staleness_125.py
- [x] T004 补齐状态回流多轮、重复请求、目标摘挂/关闭、旧记录兼容回归测试（覆盖场景：125-US1-AS1、125-US1-AS2、125-US1-AS3、125-US1-AS4、125-US2-AS1、125-US2-AS2、125-US2-AS3、125-US2-AS4）｜证据：backend/tests/test_carryover_staleness_125.py 2 passed
- [x] T005 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q 全量通过（887 passed）

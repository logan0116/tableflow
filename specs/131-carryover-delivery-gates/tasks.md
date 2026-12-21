# 任务清单：未通过对象重新挂载与交付口径

- **需求**：131-AR
- **规格**：`specs/131-carryover-delivery-gates/spec.md`
- **计划**：`specs/131-carryover-delivery-gates/plan.md`

- [x] T001 建立统一有效范围判定，原计划保留完整项数/真实完成率，仅有效显式顺延/重挂载对象可排除（覆盖场景：131-US1-AS1、131-US1-AS2、131-US1-AS4）｜证据：backend/src/tableflow/dual_state.py、backend/src/tableflow/carry_flow.py、backend/src/tableflow/calculation.py
- [x] T002 ③开发/⑥测试验收与执行结果门禁接入有效范围，无账本或 125 过期保持严格阻断（覆盖场景：131-US1-AS2、131-US1-AS3、131-US2-AS1、131-US2-AS4）｜证据：backend/src/tableflow/dual_state.py、backend/src/tableflow/version_stage.py
- [x] T003 发布预检/发布/普通关闭复用有效范围，不放宽真实必要条件、不伪造完成或改写历史（覆盖场景：131-US1-AS4、131-US2-AS3、131-US2-AS4）｜证据：backend/src/tableflow/version_stage.py、backend/src/tableflow/dual_state.py、backend/tests/test_carryover_delivery_gates_131.py
- [x] T004 复用显式 version.remount/顺延入口与 132 原子账本/重算/代次/审计，确认无自动挂载与幂等（覆盖场景：131-US2-AS1、131-US2-AS2）｜证据：backend/src/tableflow/carry_flow.py、backend/tests/test_version_alive_remount_133.py
- [x] T005 补齐 8/10 历史保持/③门禁/发布关闭/过期恢复回归，同步规则与技能文档并跑通全量检查｜证据：backend/tests/test_carryover_delivery_gates_131.py 2 passed；backend/.venv/bin/python -m pytest -q 全量通过（913 passed）；ruff/契约/漂移/规则/技能字段检查通过

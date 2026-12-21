# 任务清单：顺延目标窗口统一

- **需求**：134-AR
- **规格**：`specs/134-carryover-target-window/spec.md`
- **计划**：`specs/134-carryover-target-window/plan.md`

- [x] T001 实现统一目标窗口判定（planned/alive/未封版/④未done/⑤⑥todo）与中文终态/封版/测试阶段错误语义（覆盖场景：134-US1-AS1、134-US1-AS2、134-US1-AS3、134-US1-AS4）｜证据：backend/src/tableflow/version_scope.py
- [x] T002 普通追加/顺延/重挂载三入口复用同一窗口并统一退①/②/③/④并保留清单/run/证据与幂等（覆盖场景：134-US1-AS1、134-US1-AS4、134-US2-AS1、134-US2-AS3）｜证据：backend/src/tableflow/version_scope.py、backend/src/tableflow/carry_flow.py
- [x] T003 实现冻结/封版/测试阶段/released/dropped/alive=false 目标拒绝零写入与失败混批零部分写入（覆盖场景：134-US1-AS2、134-US1-AS3、134-US2-AS2、134-US2-AS4）｜证据：backend/src/tableflow/carry_flow.py、backend/tests/test_carryover_target_window_134.py
- [x] T004 同步规则与技能说明并保持旧契约/既有 119/125/131/132/133 兼容（覆盖场景：134-US2-AS4）｜证据：docs/rules/current/objects/version.yaml、docs/RULES.md、skills/tf-lifecycle/SKILL.md、skills/tf-dev-plan/SKILL.md
- [x] T005 补齐允许窗口/退灯/冻结/封版/终态/三入口一致/零写入/幂等回归并跑通全量检查｜证据：backend/tests/test_carryover_target_window_134.py 5 passed；backend/.venv/bin/python -m pytest -q 全量通过（924 passed）；ruff/契约/漂移/规则/技能字段检查通过

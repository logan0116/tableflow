# 任务清单：③④⑤⑥与发布关闭统一有效范围及对象状态重核

- **需求**：145-AR
- **规格**：`specs/145-effective-scope-stage-gates/spec.md`
- **计划**：`specs/145-effective-scope-stage-gates/plan.md`

- [x] T001 抽出统一有效范围/对象状态判定，识别 active 顺延失效（快照/对象状态变化）并在③④⑤⑥推进时重核拒绝，灯位/业务数据保持（覆盖场景：145-US1-AS1、145-US1-AS2）｜证据：backend/src/tableflow/dual_state.py、backend/tests/test_effective_scope_stage_gates_145.py
- [x] T002 扩展版本阶段门禁到③开发、④开发验收、⑤测试、⑥测试验收：④⑤按开发条件/有效范围/顺延有效性判定，不错误要求测试已通过；⑥按测试验收与顺延有效口径；发布预检/发布/关闭复用统一口径（覆盖场景：145-US1-AS3、145-US2-AS1）｜证据：backend/src/tableflow/dual_state.py、backend/tests/test_effective_scope_stage_gates_145.py
- [x] T003 覆盖合法顺延/过期顺延/无顺延/对象状态回退四组状态与三类对象/迁移项目，保持 131/133/134/119/125/141/144 与旧契约回归（覆盖场景：145-US2-AS2、145-US2-AS3）｜证据：backend/tests/test_effective_scope_stage_gates_145.py、backend/tests/test_carryover_delivery_gates_131.py、backend/tests/test_carryover_target_window_134.py、backend/tests/test_version_alive_remount_133.py
- [x] T004 运行相关回归、后端全量、前端测试构建与静态契约检查｜证据：backend/.venv/bin/python -m pytest -q（952 passed）；前端 41 passed + build；ruff/契约/漂移/规则/技能字段检查通过

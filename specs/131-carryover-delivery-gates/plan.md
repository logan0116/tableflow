# 实现计划：未通过对象重新挂载与交付口径

- **需求**：131-AR
- **规格**：`specs/131-carryover-delivery-gates/spec.md`
- **基线修订**：首次

## 实现项

### US1 原计划完整保留、未通过项不伪造完成且源版本可正常交付（P1）

- 覆盖场景：131-US1-AS1、131-US1-AS2、131-US1-AS3、131-US1-AS4
- 实现要点：源版本原计划范围关系只读保留，计算字段沿用原计划分母与真实完成状态；有效交付范围仅在对象存在当前有效显式顺延/重挂载快照（125 状态轮次匹配、目标有效且仍挂载、对象未闭环）时排除该对象；`dual_state.version_stage_problems` 对③开发与⑥测试验收统一使用 `_carry_exempt`/有效范围，源版本未通过项保持原状态与证据；目标完成后源版本计算字段仍按有效范围保持 8/10 历史进度，不反写源历史。
- 影响面：`backend/src/tableflow/dual_state.py`、`backend/src/tableflow/carry_flow.py`、`backend/src/tableflow/calculation.py`（复用既有 effective 顺延口径）。
- 验证方式：`backend/tests/test_carryover_delivery_gates_131.py`、`backend/tests/test_carryover_recompute_audit_132.py`、`backend/tests/test_carryover_staleness_125.py`、全量测试。

### US2 显式重挂载入口、跨阶段一致且发布/关闭不放宽（P1）

- 覆盖场景：131-US2-AS1、131-US2-AS2、131-US2-AS3、131-US2-AS4
- 实现要点：复用 133 显式 `version.remount` 与现有显式顺延账本，无自动挂载/自动补账本；`version_stage._check_gate` 对③④⑤⑥按有效范围过滤己显式顺延对象，并对执行结果门禁过滤仅覆盖被排除对象的 run，保证源版本重验时不被已重挂载对象的历史失败结果误阻断；发布预检/正式发布/普通关闭沿用同一有效范围与原真实必要条件，无有效账本或 125 过期保持严格阻断，不伪造灯位、不放宽门禁；旧契约保持原路径。
- 影响面：`backend/src/tableflow/version_stage.py`、`backend/src/tableflow/dual_state.py`、`backend/src/tableflow/carry_flow.py`、规则与技能文档。
- 验证方式：`backend/tests/test_carryover_delivery_gates_131.py`、`backend/tests/test_carryover_closure_119_120.py`、`backend/tests/test_carryover_staleness_125.py`、规则/契约检查与全量测试。

## 验证

- 单测范围：`backend/tests/test_carryover_delivery_gates_131.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

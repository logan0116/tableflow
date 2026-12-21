# 实现计划：③④⑤⑥与发布关闭统一有效范围及对象状态重核

- **需求**：145-AR
- **规格**：`specs/145-effective-scope-stage-gates/spec.md`
- **基线修订**：首次

## 实现项

### US1 ③④⑤⑥每级推进重新核对有效范围、顺延有效性与对象状态（P0）

- 覆盖场景：145-US1-AS1、145-US1-AS2、145-US1-AS3
- 实现要点：`backend/src/tableflow/dual_state.py` 抽出统一 `_scope_problems`：按当前对象状态、有效顺延/重挂载有效性（`_carry_exempt`）与 active 账本状态计算；存在 active 但已失效的顺延记录时统一报“顺延已失效（状态轮次变化或目标失效），有效范围/对象状态需重新核对”，即使对象开发完成也不因旧灯位/旧账本放行。`version_stage_problems` 从仅检查③开发/⑥测试验收扩展为③开发、④开发验收、⑤测试、⑥测试验收：④⑤与③检查开发条件、有效范围与顺延有效性（不要求测试已通过/测试验收已完成）；⑥检查开发+测试闭环与顺延有效性；发布预检/正式发布/普通关闭复用统一 `_test_problems` -> `_scope_problems` 口径，过期顺延/无顺延/对象状态回退一致拒绝。拒绝时由既有事务回滚零写入、灯位保持。
- 影响面：`backend/src/tableflow/dual_state.py`、新增 `backend/tests/test_effective_scope_stage_gates_145.py`。
- 验证方式：`backend/tests/test_effective_scope_stage_gates_145.py`、119/125/131/133/134/141/144 回归。

### US2 三类对象/迁移项目统一与回归（P0）

- 覆盖场景：145-US2-AS1、145-US2-AS2、145-US2-AS3
- 实现要点：统一有效范围判定覆盖独立需求、依赖需求、已知缺陷三类对象及迁移项目（旧契约/双状态映射读取与迁移身份/字段保持）；合法顺延下③④⑤按阶段语义通过（对象测试 pending/run 未因此要求测试通过），⑥按测试验收+顺延有效口径判定；过期顺延、无顺延、对象状态回退在③④⑤⑥及发布预检/正式发布/普通关闭一致拒绝；保留 131 合法顺延后③通过且 8/10、133 单活、134 目标窗口、发布/关闭/旧契约回归，不伪造 done 或放宽门禁。新增专项对每节点覆盖合法/过期/无顺延/状态回退与三类对象断言。
- 影响面：`backend/tests/test_effective_scope_stage_gates_145.py`、相关既有阶段/顺延回归保持。
- 验证方式：`backend/.venv/bin/python -m pytest -q`（全量 952 passed）、ruff、契约/漂移/规则/技能字段检查。

## 验证

- 单测范围：`backend/tests/test_effective_scope_stage_gates_145.py`
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`
- 结论：通过

# 实现计划：顺延目标窗口统一

- **需求**：134-AR
- **规格**：`specs/134-carryover-target-window/spec.md`
- **基线修订**：首次

## 实现项

### US1 顺延/重挂载目标复用普通范围追加窗口（P1）

- 覆盖场景：134-US1-AS1、134-US1-AS2、134-US1-AS3、134-US1-AS4
- 实现要点：在 `version_scope.validate_target_window` 统一目标接收窗口与错误语义：发布状态 `planned`（`released`/`dropped` 明确历史只读拒绝）、未封版（deliveries 存在即拒绝）、board@8 身份项目 `alive=true`、④开发验收≠`done`（允许 `todo/doing/failed`）、⑤测试与⑥测试验收均为 `todo`；普通范围追加、显式顺延与显式重挂载三入口共同调用该函数，保证同一目标状态判定/错误一致且校验先于写入。合法接收有实际新增时，顺延/重挂载与普通追加统一把①②③④退回 `todo`、⑤⑥保持 `todo`，保留原用例清单/测试用例/run/测试版本号与历史证据；已存在对象/重复请求幂等不改灯。
- 影响面：`backend/src/tableflow/version_scope.py`、`backend/src/tableflow/carry_flow.py`。
- 验证方式：`backend/tests/test_carryover_target_window_134.py`、`backend/tests/test_version_scope_append_084.py`、`backend/tests/test_carryover_closure_119_120.py`、全量测试。

### US2 入口一致、失败零写入与兼容边界（P1）

- 覆盖场景：134-US2-AS1、134-US2-AS2、134-US2-AS3、134-US2-AS4
- 实现要点：`carry_over`/`remount` 目标校验统一走 `validate_target_window`，移除仅检查 planned/未封版/alive 的旁路窗口；目标状态优先拒绝（发布/关闭/封版/测试阶段/④done/窗口边界），任一失败在写入前抛出，整事务零写入且只留失败审计；目标退灯与目标关系/账本/重算/写代次/审计同事务；失败混合请求不部分挂载；旧契约保持原有范围追加/旧入口行为，既有 119/125/131/132/133 语义不回归。
- 影响面：`backend/src/tableflow/carry_flow.py`、`backend/src/tableflow/version_scope.py`、规则与技能说明。
- 验证方式：`backend/tests/test_carryover_target_window_134.py`、`backend/tests/test_carryover_recompute_audit_132.py`、`backend/tests/test_carryover_delivery_gates_131.py`、`backend/tests/test_version_alive_remount_133.py`、全量测试。

## 验证

- 单测范围：`backend/tests/test_carryover_target_window_134.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

# 实现计划：已闭合版本普通行写范围保护

- **需求**：139-AR
- **规格**：`specs/139-version-scope-write-guard/spec.md`
- **基线修订**：首次

## 实现项

### US1 普通行写不得删改版本范围（P0）

- 覆盖场景：139-US1-AS1、139-US1-AS2、139-US1-AS3
- 实现要点：`backend/src/tableflow/write_service.py` 的版本范围保护由“仅检测新增成员”改为检测「独立需求管理」「依赖需求管理」「关联的已知bug」（含兼容 `Bug管理`）任何与旧值不同的变化——新增、删除、清空、替换、重排全部拒绝；未实际变化（与新值相同）不误报；单行 PATCH 与 `apply_row_batch` 均复用 `update_row` 校验，失败整批回滚零写入。受管领域命令通过 `allow_version_scope_update=True` 沿用既有窗口/权限/清空/退灯/账本规则：`version.scope.append`、`carry_over`、`remount`、`lifecycle_flow.unlink/rollback`、新增受管 `lifecycle_flow.cleanup_requirements`（`/cleanup`）；生命周期 cleanup 仅允许摘除跨版本重复挂载且不得删除唯一挂载/活动顺延挂载，不退灯。
- 影响面：`backend/src/tableflow/write_service.py`、`backend/src/tableflow/lifecycle_flow.py`、`backend/src/tableflow/app.py`、`backend/src/tableflow/identity.py`、`backend/src/tableflow/contract_binding.py`、`skills/tf-lifecycle/scripts/tf_lifecycle.py`。
- 验证方式：`backend/tests/test_scope_write_guard_139.py`、`backend/tests/test_version_scope_append_084.py`、`backend/tests/test_carryover_*`、全量测试。

### US2 拒绝后零写入与一致性边界（P0）

- 覆盖场景：139-US2-AS1、139-US2-AS2、139-US2-AS3
- 实现要点：拒绝在持久化前抛出，版本范围、六灯、清单、run、对象状态、完成率/发布条件计算字段、write_epoch、业务变更与发布预检不变；仅流水线失败审计记录（脱敏，不记录 API Key/口令）；保留合法 unlink/split/drop/cleanup/追加/顺延/重挂载与旧契约兼容；补充回归覆盖单行/批量、三类对象、零写入、审计与合法命令对照。
- 影响面：`backend/tests/test_scope_write_guard_139.py`、`skills/tf-lifecycle/scripts/tf_lifecycle.py`（cleanup 使用受管入口）。
- 验证方式：`backend/.venv/bin/python -m pytest -q`（全量 930 passed）、ruff、契约/漂移/规则/技能字段检查。

## 验证

- 单测范围：`backend/tests/test_scope_write_guard_139.py`
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`
- 结论：通过

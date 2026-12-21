# 实现计划：顺延/重挂载记录在目标解除挂载后永久失效

- **需求**：141-AR
- **规格**：`specs/141-carryover-unlink-invalidation/spec.md`
- **基线修订**：首次

## 实现项

### US1 目标解除挂载使旧顺延/重挂载记录永久失效（P0）

- 覆盖场景：141-US1-AS1、141-US1-AS2、141-US1-AS3
- 实现要点：`backend/src/tableflow/write_service.py` 在版本行经受管命令更新（unlink/cleanup/其他范围移除）移除范围成员时，对比旧/新关系列表，将 `version_carryovers` 中 `target_version=该版本`、`object_table`/`object_id` 匹配且 `status='active'` 的记录持久标记为 `stale`（保留全部历史字段）；`drop_spec_row` 对受影响版本同步处理。`backend/src/tableflow/carry_flow.py` 的 `valid_carryover_source` 额外检查目标当前是否仍挂载对象，若目标挂载已解除则永久失效旧记录，且不把“对象当前状态/当前目标挂载再次匹配”作为复活依据；只有新的 active 确认记录能通过。显式 remount/carry-over 重新挂回时旧活动记录保留为 stale，创建新记录（新 id/完整字段/active）并维持幂等。
- 影响面：`backend/src/tableflow/write_service.py`、`backend/src/tableflow/carry_flow.py`。
- 验证方式：`backend/tests/test_carryover_unlink_invalidation_141.py`、既有 119/125/131/132/133/134 回归。

### US2 门禁一致、历史保留与幂等（P0）

- 覆盖场景：141-US2-AS1、141-US2-AS2、141-US2-AS3
- 实现要点：`valid_carryover_source` 统一被 `dual_state._test_problems` 使用，⑥测试验收、发布预检、正式发布领域判定、普通关闭均以持久有效账本与目标挂载为准，stale 记录不放行；新增回归覆盖 carry-over/remount、目标 unlink 失效、三类对象、门禁拒绝与重新确认、状态/挂载同形不复活、幂等与旧历史保留；131/132/133/134 既有合法顺延、窗口、单活、账本重算、旧契约兼容保持通过。
- 影响面：`backend/tests/test_carryover_unlink_invalidation_141.py`、相关回归适配（保持既有测试不弱化）。
- 验证方式：`backend/.venv/bin/python -m pytest -q`（全量 936 passed）、ruff、契约/漂移/规则/技能字段检查。

## 验证

- 单测范围：`backend/tests/test_carryover_unlink_invalidation_141.py`
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`
- 结论：通过

# 实现计划：顺延事务即时重算与审计

- **需求**：132-AR
- **规格**：`specs/132-carryover-recompute-audit/spec.md`
- **基线修订**：首次

## 实现项

### US1 顺延账本、目标关系、双版本重算与代次同事务完成（P1）

- 覆盖场景：132-US1-AS1、132-US1-AS2、132-US1-AS3、132-US1-AS4
- 实现要点：`write_service.update_row` 增加可选 `recompute` 控制，`carry_flow.carry_over` 写目标范围关系时跳过中间重算；在目标关系与 `version_carryovers` 账本全部写入后，统一对版本表调用 `calculation.recompute_for_write`，使源版本排除有效顺延对象、目标版本按当前双状态计入并覆盖依赖计算链，立即可回读正确。`contract_binding._project_of_write` 为 `version.carry_over` 归属项目并执行 identity/scope 写前校验；`enforce_write` 对该动作延迟记代次，由 `carry_flow` 仅在真正写入新账本/关系成功后同事务调用 `record_write` 递增一次，幂等重放不递增。
- 影响面：`backend/src/tableflow/contract_binding.py`、`backend/src/tableflow/carry_flow.py`、`backend/src/tableflow/write_service.py`。
- 验证方式：`backend/tests/test_carryover_recompute_audit_132.py`、评审 `scope.py` 顺延计数与代次、`backend/tests/test_carryover_closure_119_120.py`、`backend/tests/test_carryover_staleness_125.py`、全量测试。

### US2 失败/幂等/重新顺延与审计读回一致（P1）

- 覆盖场景：132-US2-AS1、132-US2-AS2、132-US2-AS3、132-US2-AS4
- 实现要点：有效重复请求返回 `already=true`，不新增账本/目标关系/业务变更、不重复重算、不递增写代次；拒绝或重算失败由 `run_write` 整事务回滚账本、目标关系、计算值、代次与业务变更，只保留脱敏失败审计；125-AR 过期后重新顺延保留旧账本 `stale` 历史、建立新活动账本并在同事务重算/递增/记审计；成功审计记录操作者、项目/源版本、目标与对象原因，不含 Key 明文。
- 影响面：`backend/src/tableflow/carry_flow.py`、`backend/src/tableflow/contract_binding.py`、`backend/src/tableflow/write_service.py`。
- 验证方式：`backend/tests/test_carryover_recompute_audit_132.py`、`backend/tests/test_carryover_staleness_125.py`、`backend/tests/test_carryover_closure_119_120.py`、全量测试。

## 验证

- 单测范围：`backend/tests/test_carryover_recompute_audit_132.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

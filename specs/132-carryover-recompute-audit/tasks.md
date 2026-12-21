# 任务清单：顺延事务即时重算与审计

- **需求**：132-AR
- **规格**：`specs/132-carryover-recompute-audit/spec.md`
- **计划**：`specs/132-carryover-recompute-audit/plan.md`

- [x] T001 调整顺延写入顺序，在账本与目标关系全部落定后重算版本表源/目标计算字段（覆盖场景：132-US1-AS1、132-US1-AS3、132-US1-AS4）｜证据：backend/src/tableflow/carry_flow.py、backend/src/tableflow/write_service.py
- [x] T002 为 version.carry_over 补项目归属/身份动作校验并同事务递增写入代次，失败与幂等不误增（覆盖场景：132-US1-AS2、132-US2-AS1、132-US2-AS2）｜证据：backend/src/tableflow/contract_binding.py、backend/src/tableflow/carry_flow.py
- [x] T003 保证幂等重放与过期重新顺延的账本/关系/重算/历史/审计一致（覆盖场景：132-US2-AS1、132-US2-AS3、132-US2-AS4）｜证据：backend/src/tableflow/carry_flow.py、backend/tests/test_carryover_recompute_audit_132.py
- [x] T004 保证重算失败整批回滚账本/关系/代次/业务变更并保留脱敏失败审计（覆盖场景：132-US2-AS2、132-US2-AS4）｜证据：backend/src/tableflow/carry_flow.py、backend/tests/test_carryover_recompute_audit_132.py
- [x] T005 补齐即时回读/代次/幂等/失败回滚/过期重顺延回归并跑通全量检查｜证据：backend/tests/test_carryover_recompute_audit_132.py 4 passed；评审 scope.py 顺延后 epoch 3→4、源 0/1、目标 1/1；backend/.venv/bin/python -m pytest -q 全量通过（906 passed）；ruff/契约/规则/技能字段检查通过

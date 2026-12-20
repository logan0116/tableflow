# 任务清单：高风险规则编号到测试节点的可追溯映射

- **需求**：108-AR
- **规格**：`specs/108-rule-test-traceability/spec.md`
- **计划**：`specs/108-rule-test-traceability/plan.md`

- [x] T001 实现 US1 高风险规则生成可校验的测试节点映射（覆盖场景：108-US1-AS1、108-US1-AS2、108-US1-AS3、108-US1-AS4）｜证据：backend/scripts/rule_traceability.py、docs/proposals/rule-test-traceability.yaml
- [x] T002 实现 US2 映射保持与规则/测试同步（覆盖场景：108-US2-AS1、108-US2-AS2、108-US2-AS3）｜证据：backend/tests/test_rule_traceability_108.py、docs/proposals/rule-compliance-matrix.yaml
- [x] T003 补齐 108 回归测试｜证据：backend/tests/test_rule_traceability_108.py 6 passed
- [x] T004 更新文档与追溯映射｜证据：docs/proposals/rule-test-traceability.yaml
- [x] T005 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q：825 passed

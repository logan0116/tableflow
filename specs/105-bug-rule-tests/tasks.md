# 任务清单：缺陷规则测试补齐与 R-BUG-005 流转口径确认

- **需求**：105-AR
- **规格**：`specs/105-bug-rule-tests/spec.md`
- **计划**：`specs/105-bug-rule-tests/plan.md`

- [x] T001 实现 US1 补 6 条缺陷规则的最小回归断言（覆盖场景：105-US1-AS1、105-US1-AS2、105-US1-AS3、105-US1-AS4）｜证据：backend/tests/test_bug_rules_105.py
- [x] T002 实现 US2 确认 R-BUG-005 是否需要引擎强制流转校验（覆盖场景：105-US2-AS1、105-US2-AS2、105-US2-AS3、105-US2-AS4）｜证据：docs/rules/current/objects/bug.yaml
- [x] T003 补齐单元测试（覆盖上述全部实现项）｜证据：backend/tests/test_bug_rules_105.py 通过
- [x] T004 更新文档与契约引用（如涉及）｜证据：docs/RULES.md 已重新生成
- [x] T005 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q：814 passed

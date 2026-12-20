# 任务清单：全链路技能/规则/文档/测试/追溯适配收口

- **需求**：120-AR
- **规格**：`specs/120-redesign-rollout-closure/spec.md`
- **计划**：`specs/120-redesign-rollout-closure/plan.md`

- [x] T001 实现 US1 全链路技能、契约与文档口径统一（覆盖场景：120-US1-AS1、120-US1-AS2、120-US1-AS3、120-US1-AS4）｜证据：skills/*/SKILL.md、docs/product/next/2026-12-20-redesign-rollout-closure.md、README.md
- [x] T002 实现 US2 测试追溯、验收证据与收口清单（覆盖场景：120-US2-AS1、120-US2-AS2、120-US2-AS3、120-US2-AS4）｜证据：收口文档追溯矩阵、backend/tests/test_carryover_closure_119_120.py
- [x] T003 补齐收口追溯/技能口径回归测试｜证据：backend/tests/test_carryover_closure_119_120.py 3 passed
- [x] T004 运行静态/契约/字段/前端检查｜证据：ruff/check_contracts/check_contract_drift/check_rules/build_rules_doc/check_skill_fields 通过；npm test/build 通过
- [x] T005 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q 全量通过（860 passed）

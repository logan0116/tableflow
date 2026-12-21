# 任务清单：测试 Agent ④前追加用例自动退灯

- **需求**：130-AR
- **规格**：`specs/130-test-case-append-rollback/spec.md`
- **计划**：`specs/130-test-case-append-rollback/plan.md`

- [x] T001 实现服务端按身份项目用例清单实际变化同事务派生退回开发/开发验收（覆盖场景：130-US1-AS1、130-US1-AS2、130-US1-AS3、130-US1-AS4）｜证据：backend/src/tableflow/write_service.py、backend/src/tableflow/identity.py
- [x] T002 保持测试 Agent 直接写开发灯/夹带灯位字段与开发 Key 改清单 403 零写入，保留非责任主体既有校验（覆盖场景：130-US2-AS1、130-US2-AS2、130-US2-AS3）｜证据：backend/src/tableflow/identity.py、backend/src/tableflow/write_service.py、backend/tests/test_case_append_rollback_130.py
- [x] T003 业务变更/计算重算/审计同事务一致并保留原清单、run 与证据（覆盖场景：130-US1-AS1、130-US1-AS4、130-US2-AS4）｜证据：backend/src/tableflow/write_service.py、backend/tests/test_case_append_rollback_130.py
- [x] T004 更新 tf-test-plan 身份项目只写清单/②灯位、旧契约保持兼容并同步规则与技能文档（覆盖场景：130-US1-AS1、130-US2-AS4）｜证据：skills/tf-test-plan/scripts/tf_test_plan.py、skills/tf-test-plan/SKILL.md、docs/rules/current/process/stages.yaml、docs/RULES.md
- [x] T005 补齐新增/重复无变化/④冻结/角色越权/证据保留回归并跑通全量检查｜证据：backend/tests/test_case_append_rollback_130.py 3 passed；评审 design.py 追加 CASE-2 后②done、③todo、清单保留；backend/.venv/bin/python -m pytest -q 全量通过（902 passed）；ruff/契约/规则/技能字段检查通过

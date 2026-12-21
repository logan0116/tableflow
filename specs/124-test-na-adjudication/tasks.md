# 任务清单：测试不适用（na）裁决与验收门禁

- **需求**：124-AR
- **规格**：`specs/124-test-na-adjudication/spec.md`
- **计划**：`specs/124-test-na-adjudication/plan.md`

- [x] T001 实现 US1 na 本次裁决三字段写入校验与旧契约兼容（覆盖场景：124-US1-AS1、124-US1-AS2、124-US1-AS3、124-US1-AS4）｜证据：backend/src/tableflow/dual_state.py、docs/rules/contracts/board@8.yaml、data/template_board8.py
- [x] T002 实现 board@8 契约/模板与迁移补齐 na 字段、历史 na 来源记录及回退清理（覆盖场景：124-US1-AS4）｜证据：data/template_board8.py、backend/src/tableflow/project_migration.py、backend/tests/test_na_adjudication_124.py
- [x] T003 实现 US2 写入/⑥测试验收/发布预检/正式发布共用 na 判定并统一列出缺失字段（覆盖场景：124-US2-AS1、124-US2-AS2、124-US2-AS3、124-US2-AS4）｜证据：backend/src/tableflow/dual_state.py、backend/src/tableflow/version_release.py
- [x] T004 补齐三对象写入、历史证据不充数、迁移回退与统一门禁回归测试（覆盖场景：124-US1-AS1、124-US1-AS2、124-US1-AS3、124-US1-AS4、124-US2-AS1、124-US2-AS2、124-US2-AS3、124-US2-AS4）｜证据：backend/tests/test_na_adjudication_124.py 3 passed
- [x] T005 跑通全量测试与契约/模板/规则漂移检查并记录结果｜证据：backend/.venv/bin/python -m pytest -q 全量通过（887 passed）；check_contracts/check_contract_drift/check_skill_fields/check_rules/build_rules_doc 通过

# 任务清单：RULES_v2 新增设计规则专项用例

- **需求**：106-AR
- **规格**：`specs/106-rules-v2-process-cases/spec.md`
- **计划**：`specs/106-rules-v2-process-cases/plan.md`

- [x] T001 实现 US1 版本与六灯设计规则的专项回归（覆盖场景：106-US1-AS1、106-US1-AS2、106-US1-AS3）｜证据：backend/tests/test_version_create_083.py、test_skill_tf_dev_plan_083.py、test_skill_test_plan_087.py、test_rules_v2_process_cases_106.py
- [x] T002 实现 US2 登记与初始化设计规则的专项回归（覆盖场景：106-US2-AS1、106-US2-AS2、106-US2-AS3、106-US2-AS4、106-US2-AS5）｜证据：backend/tests/test_skill_tf_register_082.py、test_skill_tf_case_085.py、test_skill_tf_init_070.py、test_init_070.py
- [x] T003 实现 US3 发布重放与版本处置失败对账的专项回归（覆盖场景：106-US3-AS1、106-US3-AS2、106-US3-AS3）｜证据：backend/tests/test_release_close_092.py、test_skill_register_bug_default_094.py、test_rules_v2_process_cases_106.py
- [x] T004 补齐单元测试并标注 10 条规则编号｜证据：backend/tests/test_rules_v2_process_cases_106.py 5 passed
- [x] T005 更新文档与规则测试引用｜证据：docs/RULES.md、docs/proposals/rule-compliance-matrix.yaml
- [x] T006 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q：819 passed

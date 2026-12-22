# 任务清单：高风险规则 R-BUG-011 准确测试追踪与 path_only 映射治理建议

- **需求**：DEP-28-BR
- **规格**：`specs/DEP-28-BR-bug-rule-traceability/spec.md`
- **计划**：`specs/DEP-28-BR-bug-rule-traceability/plan.md`
- **生成时间**：2026-12-22
- **生成者**：tf-dev-implement

- [x] T001 审计 R-BUG-011 已有测试实际断言覆盖并形成规则语义→测试函数→断言清单（覆盖场景：DEP-28-BR-US1-AS1、DEP-28-BR-US1-AS4）｜证据：`docs/proposals/rule-test-traceability-path-only-assessment.md`、`release/_ops-8090-tableflow2-v12327/path-only-assessment.md` 记录 19 个真实覆盖函数及断言依据；`backend/tests/test_rule_traceability_dep28.py::test_dep28_rbug011_real_assertions_cover_rule_semantics` 通过；未新增业务断言/未改语义。
- [x] T002 仅在真实覆盖测试函数添加 R-BUG-011 锚点并同步规则源测试引用（覆盖场景：DEP-28-BR-US1-AS1、DEP-28-BR-US1-AS2）｜证据：`backend/tests/test_found_bug_version_disposal_dep25.py`、`test_found_bug_empty_guard_155.py`、`test_bug_found_effect_094.py` 真实覆盖函数 docstring；`docs/rules/current/objects/bug.yaml` R-BUG-011 tests 加入 094；未给 unrelated 函数加锚点，`test_dep28_rbug011_mapping_covered_with_real_nodes_only` 通过。
- [x] T003 补齐 R-BUG-011 追踪映射与审计矩阵并同步规则生成文档（覆盖场景：DEP-28-BR-US1-AS2、DEP-28-BR-US1-AS3、DEP-28-BR-US3-AS1、DEP-28-BR-US3-AS2）｜证据：`docs/proposals/rule-test-traceability.yaml` 新增 R-BUG-011 covered/真实 matched_nodes，summary 71/12/59/0；`docs/proposals/rule-compliance-matrix.yaml` 新增 R-BUG-011 条目与汇总计数；`docs/RULES.md` 含 094 测试引用；`rule_traceability.py --check` 退出码 0；`check_rules.py`、`build_rules_doc.py --check` 通过。
- [x] T004 只读评估 59 条 path_only 映射并给出另立专项结论与分类治理建议（覆盖场景：DEP-28-BR-US2-AS1、DEP-28-BR-US2-AS2、DEP-28-BR-US2-AS3）｜证据：`docs/proposals/rule-test-traceability-path-only-assessment.md`（A 8/B 22/C 29 分类统计、代表样例与判断依据、另立“规则覆盖质量提升专项”结论及范围/优先级/处理策略/验收复核口径）；`release/_ops-8090-tableflow2-v12327/path-only-assessment.md`；明确本轮不逐一改写 59 条，`test_dep28_path_only_assessment_conclusion_and_special_project_recommendations` 通过。
- [x] T005 核对映射 diff 只涉及 R-BUG-011 与生成元数据/统计，其余 59 条 path_only 条目保持原样（覆盖场景：DEP-28-BR-US2-AS3）｜证据：`git diff -- docs/proposals/rule-test-traceability.yaml` 仅 generated_at/summary/R-BUG-011 条目；`test_dep28_only_target_rule_added_and_59_path_only_preserved` 通过；未批量补锚点/升级 covered/伪造节点/改规则高风险域。
- [x] T006 保留既有业务语义、旧契约兼容与 R-BUG-011 相关回归（覆盖场景：DEP-28-BR-US1-AS4、DEP-28-BR-US3-AS2、DEP-28-BR-US3-AS3）｜证据：未修改业务实现/契约字段/规则语义；`test_found_bug_version_disposal_dep25.py`、`test_found_bug_empty_guard_155.py`、`test_bug_found_effect_094.py` 及 DEP-25/155/094/096/097/098/100 相关回归与旧契约测试通过；旧契约缺字段/历史数据兼容保留。
- [x] T007 补齐回归、运行全量/静态/前端检查并记录证据｜证据：新增 `backend/tests/test_rule_traceability_dep28.py` 5 项通过；后端全量 pytest、ruff、契约/漂移/技能字段/规则/规则文档/追踪检查、前端 tsc/test/build 全部通过；结果与开发自动化/测试 Agent 独立设计证据分列于 `release/_ops-8090-tableflow2-v12327/verify-summary.md`。

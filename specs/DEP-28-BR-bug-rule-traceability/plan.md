# 实现计划：高风险规则 R-BUG-011 准确测试追踪与 path_only 映射治理建议

- **需求**：DEP-28-BR（依赖 `108-AR`）
- **规格**：`specs/DEP-28-BR-bug-rule-traceability/spec.md`
- **版本**：`v1.23.27`（与 170-AR 同版）
- **生成时间**：2026-12-22
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 核实 R-BUG-011 实际测试覆盖并补齐准确追踪关系（P0）

- 覆盖场景：DEP-28-BR-US1-AS1、DEP-28-BR-US1-AS2、DEP-28-BR-US1-AS3、DEP-28-BR-US1-AS4
- 实现要点：逐项审计 `R-BUG-011` 规则/检查/反例语义，核实 `test_found_bug_version_disposal_dep25.py`、`test_found_bug_empty_guard_155.py`、`test_bug_found_effect_094.py` 的真实测试函数与实际断言，形成“规则语义→测试函数→断言依据”核实清单（写入评估文档/证据）；仅在真实覆盖函数添加准确规则编号 docstring 锚点，不修改断言/夹具/业务实现、不给无关函数（如 missing_reason/confirmation 绑定）加锚点；将 `test_bug_found_effect_094.py` 加入规则源 `R-BUG-011.tests`；在 `docs/proposals/rule-test-traceability.yaml` 仅补齐 `R-BUG-011` 条目（status=covered、`matched_nodes` 仅真实覆盖函数、evidence_level=test_alias_reference）并同步 `docs/proposals/rule-compliance-matrix.yaml` 的 R-BUG-011 条目与汇总计数；不修改高风险域/优先级/规则语义/契约或旧契约行为。
- 影响面：`docs/rules/current/objects/bug.yaml`、`docs/proposals/rule-test-traceability.yaml`、`docs/proposals/rule-compliance-matrix.yaml`、`docs/RULES.md`、`backend/tests/test_found_bug_version_disposal_dep25.py`、`backend/tests/test_found_bug_empty_guard_155.py`、`backend/tests/test_bug_found_effect_094.py`。
- 验证方式：`backend/tests/test_rule_traceability_dep28.py` 的 mapping/anchor/semantic/一致性测试；`rule_traceability.py --check` 显示高风险 71、covered 12、path_only 59、gaps 0 且退出码 0；R-BUG-011/DEP-25/155/094/096/097/098/100 相关回归与全量后端通过。

### US2 评估 59 条 path_only 映射质量并给出专项治理结论与建议（P1）

- 覆盖场景：DEP-28-BR-US2-AS1、DEP-28-BR-US2-AS2、DEP-28-BR-US2-AS3
- 实现要点：在 `docs/proposals/rule-test-traceability-path-only-assessment.md`（并在 `release/_ops-8090-tableflow2-v12327/path-only-assessment.md` 保留证据副本）记录 59 条 `path_only` 只读评估：按 A 真实覆盖仅缺显式锚点 8 条、B 部分/宽泛套件覆盖 22 条、C 关联弱/映射可能过期需重核 29 条分类统计与代表样例（规则→测试文件/函数→判断依据），明确“值得另立规则覆盖质量提升专项”的结论及范围/优先级/分类处理策略/验收与复核口径；明确本需求仅处理 R-BUG-011、不逐一改写 59 条映射、不批量补锚点/升级 covered、不自动修改规则映射；映射 diff 仅目标规则及生成元数据/统计，既有 59 条 path_only 条目状态/路径/节点/gap 保持原样。
- 影响面：`docs/proposals/rule-test-traceability-path-only-assessment.md`、`release/_ops-8090-tableflow2-v12327/path-only-assessment.md`、`docs/proposals/rule-test-traceability.yaml`、`docs/proposals/rule-compliance-matrix.yaml`。
- 验证方式：`test_rule_traceability_dep28.py::test_dep28_path_only_assessment_conclusion_and_special_project_recommendations`、`test_dep28_only_target_rule_added_and_59_path_only_preserved`；映射/矩阵 diff 审查与 `rule_traceability.py --check` 统计可解释。

### US3 规则/追踪/矩阵一致性与既有行为保留（P1）

- 覆盖场景：DEP-28-BR-US3-AS1、DEP-28-BR-US3-AS2、DEP-28-BR-US3-AS3
- 实现要点：同步 `docs/RULES.md` 中 R-BUG-011 测试引用（含 094 文件）；保持 `docs/rules/current/objects/bug.yaml`、追踪映射、审计矩阵、`docs/RULES.md` 与真实测试锚点一致；不修改 R-BUG-011 业务语义/既有测试断言、不新增契约为/字段、不静默迁移历史数据，旧契约/历史数据与 108-AR 语义保持不变；运行相关静态检查、专项与全量回归；不将开发自动化测试冒充测试 Agent 独立设计。
- 影响面：`docs/RULES.md`、`docs/rules/current/objects/bug.yaml`、`docs/proposals/*`、`backend/tests/test_rule_traceability_dep28.py`、既有 R-BUG-011 相关回归与技能同步（仅 170 tf-test-plan 变更）。
- 验证方式：`test_dep28_rule_source_matrix_mapping_docs_and_check_consistent`、`test_dep28_rbug011_real_assertions_cover_rule_semantics`、`test_dep28_rbug011_mapping_covered_with_real_nodes_only`；`check_rules.py`、`rule_traceability.py --check`、契约/漂移/技能字段/规则文档检查、全量后端/前端构建与既有 DEP-25/155/094/096/097/098/100 回归。

## 验证

- 单测范围：`backend/tests/test_rule_traceability_dep28.py`、`test_case_design_170.py`、`test_found_bug_version_disposal_dep25.py`、`test_found_bug_empty_guard_155.py`、`test_bug_found_effect_094.py`、`test_rule_traceability_108.py` 及全量后端。
- 验证命令：`backend/.venv/bin/python -m pytest -q`；`ruff check .`；`check_contracts.py`、`check_contract_drift.py`、`check_skill_fields.py --strict`、`check_rules.py`、`build_rules_doc.py --check`、`rule_traceability.py --check`；前端 `npx tsc --noEmit && npm test && npm run build`。
- 结论：专项/全量验证与 59 条 path_only 治理结论记录于 `release/_ops-8090-tableflow2-v12327/verify-summary.md`；R-BUG-011 映射仅含真实覆盖节点，无无关路径凑数，未改写其他 59 条映射。

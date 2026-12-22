# 实现计划：测试用例设计能力专项第二阶段（tf-test-plan 风险驱动覆盖分析与第二灯设计质量控制）

- **需求**：170-AR
- **规格**：`specs/170-test-case-design-capability-phase2/spec.md`
- **生成时间**：2026-12-22
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 风险驱动覆盖分析与覆盖维度适用性判断（P0）

- 覆盖场景：170-US1-AS1、170-US1-AS2、170-US1-AS3、170-US1-AS4
- 实现要点：在 `skills/tf-test-plan/scripts/risk_coverage.py` 新增只读分析模块并在 `tf_test_plan.py` 增加只读入口（`--coverage-analysis/--analyze/--analysis/--coverage-report/--report` 等），仅读取现有规格、规则源、独立/依赖需求/缺陷条款、用例库与版本 `用例清单`，不新增第二套数据源、`test-plan.md` 或业务字段。输出风险分级与八类高风险业务域（发布/关闭、缺陷处置、六灯推进、清单冻结/调整、测试结论与责任归属、数据迁移恢复、历史事实保留、跨版本顺延/重挂）及六方向（合法成功、非法拒绝、临界状态、历史一致、失败恢复、下游判定）深度检查、风险提示与定位；低风险查询/文案/界面按实际风险匹配深度；十类覆盖维度（业务规则、验收条件、异常分支、边界、状态组合、生命周期、跨对象/跨版本、历史数据、失败恢复、界面实际可用性）逐维输出 `covered`/`gap`/`insufficient_evidence`/`not_applicable` 及理由，不适用不误报缺口、无具体断言不误报覆盖，Agent/人工负责业务判断。
- 影响面：`skills/tf-test-plan/scripts/risk_coverage.py`、`skills/tf-test-plan/scripts/tf_test_plan.py`、`skills/tf-test-plan/SKILL.md`、`references/risk-coverage-guide.md`、`references/test-agent-test-plan-prompt.md`、`docs/product/test-case-design-phase2-method.md`、`docs/product/test-agent-test-plan-prompt.md`、`docs/README.md`。
- 验证方式：`backend/tests/test_case_design_170.py::test_170_baseline_analysis_matrix_gap_no_new_source_and_repeatable`、`test_170_high_risk_eight_domains_six_directions_and_risk_tips`、`test_170_low_risk_depth_and_applicability_not_applicable_vs_insufficient`、`test_170_boundary_missing_or_bad_spec_and_rule_evidence_gaps`。

### US2 覆盖矩阵、缺口报告与第二灯设计评审清单（P0）

- 覆盖场景：170-US2-AS1、170-US2-AS2、170-US2-AS3、170-US2-AS4
- 实现要点：建立 `coverage_matrix` 明细行（风险/维度/规格条款与验收条件/规则/用例/断言证据/定位）与 `gap_report`（缺覆盖、证据不足、重复/近似用例、无效/断链引用、清单缺失、适用范围不明、规则证据弱/缺映射），逐项给 `reason`/`suggested_action`/`locator`，不以单一数量或百分比替代；重复/近似/多引用提示但不自动删改用例；`review_checklist` 固定分层 `deterministic_errors`（仅既有已确认格式/来源/清单/引用一致性错误，保留既有 `blocking_write`、`new_gate=false`）、`agent_review_risks`（需 Agent/人工复核的风险提示、`blocking=false`）、`user_decisions`（口径冲突/待确认/取舍、候选/影响/需拍板点、`blocking=false`）；上述入口只读、不写业务/清单/灯位/审计，第一阶段不新增强制阻断，既有第二灯确认与写路径校验保持不变。
- 影响面：`skills/tf-test-plan/scripts/risk_coverage.py`、`tf_test_plan.py` 只读分支、`SKILL.md` 与提示词/报告示例。
- 验证方式：`test_case_design_170.py` 的 `test_170_matrix_duplicates_invalid_refs_multi_ref_and_no_auto_modify`、`test_170_review_checklist_three_layers_distinct_and_non_blocking`、`test_170_cli_readonly_analysis_review_reanalysis_zero_writes_and_gaps_non_blocking` 与既有 148/087 回归。

### US3 范围、规则与用例变化后的受影响设计重分析与复用（P1）

- 覆盖场景：170-US3-AS1、170-US3-AS2、170-US3-AS3
- 实现要点：`--reanalyze/--reanalysis/--impact-analysis` 与 `--change/--changes/--change-type/--changed` 支持新增需求/需求变更/历史缺陷/拆分解除/范围调整/用例新增/修改/失效/测试责任变化/规则更新/清单变化；输出 `affected_specs`、`affected_rules`、`affected_dimensions`、`affected_cases`/`existing_cases`、`reuse_suggestions`/`reuse_case_ids`、`new_gaps`、`diff_summary`、`frozen_manifest`、`manifest_action`；优先复用已有具体可判定用例并保留来源关系，不强制重复新建、不自动改写用例或版本清单、不绕过第四灯冻结（仅报告并沿用既有受权 `manifest/adjust`）；历史/冻结/旧契约 `board@5/6/7` 只读兼容，不静默迁移/补写字段/数据源，失效用例不冒充覆盖。
- 影响面：`risk_coverage.py` 重分析/旧契约上下文、`tf_test_plan.py` CLI 参数与分析分支、文档示例。
- 验证方式：`test_case_design_170.py::test_170_reanalysis_changes_reuse_exclusions_frozen_and_old_contract`、CLI 重分析零写入测试及既有旧契约/冻结回归。

### US4 确定性辅助、技能文档/提示词同步与既有行为保留（P1）

- 覆盖场景：170-US4-AS1、170-US4-AS2、170-US4-AS3、170-US4-AS4
- 实现要点：明确 Agent/人工负责业务理解、风险与维度适用性、方法选择、设计质量与用户决策，脚本只做确定性统计/矩阵/定位/提示/既有规格结构前置校验与报告；更新 `tf-test-plan` SKILL.md、测试 Agent 设计提示词、方法规范、报告 JSON 示例、旧契约兼容说明；不新增未确认硬拒绝/门禁/强制字段/表，不改变六节点/唯一测试责任/清单冻结退灯/历史；同步已安装技能与 `MANIFEST.sha256`；保留既有 `tf-test-plan` 写路径、`--select --dry-run` 零副作用与 146/148/152/118/142 等回归；补全 170 专项测试与证据并分列开发自动化测试与测试 Agent 独立设计。
- 影响面：`skills/tf-test-plan/SKILL.md`、`references/*`、`docs/product/*`、`docs/README.md`、技能安装副本与 MANIFEST、`backend/tests/test_case_design_170.py`。
- 验证方式：`test_170_docs_cover_risk_methods_dimensions_review_reanalysis_examples_and_old_contract`、`test_skill_test_plan_087.py`、`test_select_preview_safety_148.py`、全量 pytest/ruff/静态检查/前端测试构建。

## 验证

- 单测范围：`backend/tests/test_case_design_170.py`、`test_rule_traceability_dep28.py`、`test_skill_test_plan_087.py`、`test_test_plan_035.py`、`test_select_preview_safety_148.py`、`test_found_bug_version_disposal_dep25.py`、`test_found_bug_empty_guard_155.py`、`test_bug_found_effect_094.py` 及全量后端。
- 验证命令：`backend/.venv/bin/python -m pytest -q`；`ruff check .`；`check_contracts.py`、`check_contract_drift.py`、`check_skill_fields.py --strict`、`check_rules.py`、`build_rules_doc.py --check`、`rule_traceability.py --check`；前端 `npx tsc --noEmit && npm test && npm run build`。
- 结论：专项与全量验证结果、59 条 path_only 治理评估与独立设计/自动化证据分列见 `release/_ops-8090-tableflow2-v12327/verify-summary.md`。

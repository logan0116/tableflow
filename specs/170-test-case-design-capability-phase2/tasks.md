# 任务清单：测试用例设计能力专项第二阶段（tf-test-plan 风险驱动覆盖分析与第二灯设计质量控制）

- **需求**：170-AR
- **规格**：`specs/170-test-case-design-capability-phase2/spec.md`
- **计划**：`specs/170-test-case-design-capability-phase2/plan.md`
- **生成时间**：2026-12-22
- **生成者**：tf-dev-implement

- [x] T001 实现 US1 风险驱动覆盖分析与覆盖维度适用性判断（覆盖场景：170-US1-AS1、170-US1-AS2、170-US1-AS3、170-US1-AS4）｜证据：`skills/tf-test-plan/scripts/risk_coverage.py` 与 `tf_test_plan.py` 只读入口基于现有规格/规则/用例/清单输出风险分级、八类高风险域六方向分析、低风险深度匹配与十维适用性三态；`backend/tests/test_case_design_170.py` 相关 4 项测试通过。
- [x] T002 实现 US2 覆盖矩阵、缺口报告与第二灯设计评审分层（覆盖场景：170-US2-AS1、170-US2-AS2、170-US2-AS3、170-US2-AS4）｜证据：`risk_coverage.py` 输出 `coverage_matrix`/`gap_report`/`review_checklist` 三类分层与定位，只读零写入且不新增阻断；`test_case_design_170.py` 矩阵/重复断链/评审分层/CLI 零写入与既有写路径测试通过；既有 148/087 回归通过。
- [x] T003 实现 US3 变化后受影响设计重分析与用例复用（覆盖场景：170-US3-AS1、170-US3-AS2、170-US3-AS3）｜证据：`tf_test_plan.py --reanalyze/--change`、`risk_coverage.py` 输出受影响规格/规则/维度/用例/缺口与 `reuse_suggestions`，不自动写清单、冻结仅提示既有 `manifest/adjust`、旧契约/历史只读兼容；`test_170_reanalysis_changes_reuse_exclusions_frozen_and_old_contract` 与 CLI 测试通过。
- [x] T004 实现 US4 确定性辅助、文档/提示词/报告示例同步与既有行为保留（覆盖场景：170-US4-AS1、170-US4-AS2、170-US4-AS3、170-US4-AS4）｜证据：SKILL.md、`references/risk-coverage-guide.md`、`references/test-agent-test-plan-prompt.md`、docs/product 副本与 docs/README 入口更新；职责边界/非阻断/旧契约说明一致；保留 `--select --dry-run` 零副作用与既有 tf-test-plan 写路径。
- [x] T005 补齐单元测试与回归夹具（覆盖上述全部实现项）｜证据：`backend/tests/test_case_design_170.py` 9 项测试覆盖风险分级/六方向/低风险/维度适用性/矩阵缺口/重复断链/评审三类/重分析复用/边界旧契约/CLI 只读零写入与既有校验；`test_rule_traceability_dep28.py` 5 项通过。
- [x] T006 更新文档与规则/追踪/报告引用（如涉及）｜证据：170 方法规范/提示词/报告示例与 docs 入口同步；`docs/proposals/rule-test-traceability-path-only-assessment.md`、`docs/RULES.md`、`docs/proposals/rule-test-traceability.yaml`、`docs/proposals/rule-compliance-matrix.yaml` 按 170/DEP-28 需要同步。
- [x] T007 同步已安装技能并跑通全量测试、静态检查与前端构建｜证据：`scripts/install-skills.sh .dsh/skills` 与 `~/.dsh/skills` 及 MANIFEST 校验通过；后端全量 pytest、ruff、契约/漂移/技能字段/规则/规则文档/追踪检查、前端 tsc/test/build 结果记录于 `release/_ops-8090-tableflow2-v12327/verify-summary.md`（独立设计与自动化证据分列）。

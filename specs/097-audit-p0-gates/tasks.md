# 任务清单：审计P0第二批（闸门收紧与发布fail-closed）

- **需求**：097-AR
- **规格**：`specs/097-audit-p0-gates/spec.md`
- **计划**：`specs/097-audit-p0-gates/plan.md`
- **生成时间**：2026-12-18
- **生成者**：手工设计（v1.20.19）

- [x] T001 收紧③开发闸门到缺陷closed/变更单passed，更新047/board@5说明与测试（覆盖场景：097-US1-AS1、097-US1-AS2）｜证据：`version_stage.NODE_REQUIREMENTS["dev"]`收紧；`test_version_stage_025`先红后绿；`specs/047`/`board@5.yaml`同步
- [x] T002 收紧⑤⑥空清单：有独立规格或已知bug且无run时拒绝；仅无规格无已知bug允许；tf-test-implement同步（覆盖场景：097-US2-AS1、097-US2-AS2）｜证据：`version_stage._check_gate`新增空清单范围判定；`tf-test-implement`空清单precheck同步；`test_version_stage_025`新增有规格/bug拒绝与纯变更允许测试
- [x] T003 tf-release缺`本版发现数`直接拒绝并补回归；同步A6旅程口径skill/RULES说明（覆盖场景：097-US3-AS1、097-US3-AS2、097-US3-AS3）｜证据：`test_audit_p0_097.py`先红后绿；`tf_release.py`缺字段SkillFailure；`tf-test-check/SKILL.md`未封版按run、封版才journey；P32
- [x] T004 更新release-process/AGENTS/board@5/047/RULES台账，不修改RULES_v2评审稿（覆盖场景：097-US3-AS4）｜证据：`docs/release-process.md`重写（无退化/无镜像部署）；`AGENTS.md`明确RULES.md现行/RULES_v2评审稿/board@6默认绑定且契约文档待补全；`docs/RULES.md`P32；未动`docs/RULES_v2.md`
- [x] T005 跑后端全量并推进`v1.20.19`前四灯、更新报告（覆盖场景：097-US1-AS1、097-US3-AS4）｜证据：后端全量`803 passed`；第三灯`tf-dev-implement`通过、097-AR accepted；第四灯`tf-dev-check`通过、测试版本`v1.20.19test`；8090已部署`tableflow:1.20.19`（commit `5f59364`，healthy）

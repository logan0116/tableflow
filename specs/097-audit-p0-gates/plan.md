# 实现计划：审计P0第二批（闸门收紧与发布fail-closed）

- **需求**：097-AR
- **规格**：`specs/097-audit-p0-gates/spec.md`
- **生成时间**：2026-12-18
- **基线修订**：首次
- **生成者**：手工设计（v1.20.19）

## 实现项

### US1 ③开发闸门 closed/passed（P1）

- 覆盖场景：097-US1-AS1、097-US1-AS2
- 实现要点：`version_stage.NODE_REQUIREMENTS["dev"]`收紧；同步`specs/047`与`board@5.yaml`；更新`test_version_stage_025`期望。
- 验证：fixing/verifying/doing拒绝，closed/passed通过。

### US2 ⑤⑥空清单限制（P1）

- 覆盖场景：097-US2-AS1、097-US2-AS2
- 实现要点：`_check_gate`检查run为空且规格/已知bug非空时拒绝；`tf-test-implement`空清单precheck同步；回归测试覆盖有规格/bug拒绝、纯变更允许。
- 验证：`test_audit_p0_097`与既有version_stage/test_implement测试。

### US3 旅程口径、缺字段拒绝与文档一致（P1）

- 覆盖场景：097-US3-AS1、097-US3-AS2、097-US3-AS3、097-US3-AS4
- 实现要点：`tf-release`缺`本版发现数`直接`SkillFailure`；文档更新`skills/tf-test-check/SKILL.md`、`docs/release-process.md`、`AGENTS.md`、`docs/RULES.md`（P32）；不修改`docs/RULES_v2.md`。
- 验证：缺字段发布拒绝回归；文档断言测试。

## 验证

- 后端全量：`803 passed`（`tf-dev-implement`执行）。
- 版本：`v1.20.19` / 097-AR 前四灯。

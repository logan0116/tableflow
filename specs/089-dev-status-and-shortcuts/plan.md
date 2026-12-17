# 实现计划：三类状态写入职责与执行2/4灯快捷编排

- **需求**：089-AR
- **规格**：`specs/089-dev-status-and-shortcuts/spec.md`
- **生成时间**：2026-12-17
- **基线修订**：首次
- **生成者**：手工设计（v1.20.10）

## 实现项

### US1 开发实施写三类状态（P1）

- 覆盖场景：089-US1-AS1、089-US1-AS2、089-US1-AS3、089-US1-AS4
- 实现要点：`tf-dev-implement`收口调用`_write_development_statuses`：规格accepted、依赖passed、bug closed+解决版本+清空剩余；dry-run/plan-only不写；子集只写规格accepted。
- 影响面：`skills/tf-dev-implement/scripts/tf_dev_implement.py`、`SKILL.md`
- 验证方式：`test_dev_implement_writes_three_statuses`（e2e：accepted/passed/closed/解决版本）。

### US2 开发验收只校验并发布测试包（P1）

- 覆盖场景：089-US2-AS1、089-US2-AS2、089-US2-AS3、089-US2-AS4
- 实现要点：`tf-dev-check`验收状态非accepted列入blockers、删除代写accepted；保留`close_case_manifest`闭合与`record_test_version`；`successor_flow`发布不再代关bug。
- 影响面：`skills/tf-dev-check/scripts/tf_dev_check.py`、`SKILL.md`、`backend/src/tableflow/successor_flow.py`
- 验证方式：`test_dev_check_rejects_pending_acceptance_without_writing`、后继测试更新。

### US3 tf-dev-plan执行2灯/4灯（P1）

- 覆盖场景：089-US3-AS1、089-US3-AS2、089-US3-AS3、089-US3-AS4、089-US3-AS5
- 实现要点：`tf-dev-plan`新增`--to 1/2/4`（`--execute-until`别名）与`--test-cmd`；成功后内部子进程调用独立技能；同开发Key；dry-run不调用；no-stage拒绝；`tf-test-plan`角色改软件开发。
- 影响面：`skills/tf-dev-plan/scripts/tf_dev_plan.py`、`SKILL.md`、`skills/tf-test-plan/scripts/tf_test_plan.py`、`SKILL.md`
- 验证方式：`test_dev_plan_to_2_runs_test_plan_internally`、`test_dev_plan_to_4_runs_all_three_internal_skills`。

### US4 开发验收失败退回开发（场景14，P1）

- 覆盖场景：089-US4-AS1、089-US4-AS2、089-US4-AS3、089-US4-AS4
- 实现要点：`tf-dev-check`业务校验异常时写`开发验收=failed`，后端联动`开发=doing`；dry-run/no-stage/已done/非planned/封版预检失败不写；不回滚三类状态；日志保留。
- 验证方式：`test_dev_check_rejects_pending_acceptance_without_writing`（node3 failed/node2 doing）、`test_skill_dev_check_seal_073`（封版预检不写failed）。

### 补充缺口（A类）

- `--to 4`透传封版参数（`--seal`/`--build-receipt`/`--artifact-ref`/`--artifact-digest`/`--source-commit`/`--config-contract`/`--operation-id`/`--expected-revision`）。
- 空版本拒绝`--to 2/4`；目标灯done跳过内部调用幂等。
- bug关闭写`单测结果=pass`。
- 清理`tf-dev-check/SKILL.md`、`successor_flow`、`docs/RULES`旧表述。

## 验证

- 后端全量：`749 passed`。
- 新增测试：`backend/tests/test_skill_dev_status_shortcuts_089.py`（4项，含场景14断言）。
- 前端无改动。
- 规则：P20/P21，规则总数35；`rules.md`重生成。

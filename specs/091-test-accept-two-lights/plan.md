# 实现计划：测试验收只看测试与tf-test-implement执行两灯

- **需求**：091-AR
- **规格**：`specs/091-test-accept-two-lights/spec.md`
- **生成时间**：2026-12-17
- **基线修订**：首次
- **生成者**：手工设计（v1.20.12）

## 实现项

### US1 test-check只验收测试（P1）

- 覆盖场景：091-US1-AS1、091-US1-AS2、091-US1-AS3、091-US1-AS4
- 实现要点：`tf-test-check`表作用域收窄为`ver`/`run`/`case`；删除dep/bug旁证读取、变更回归bug登记与旧汇总bug写入；不通过先写`测试验收=failed`；待执行run不生成bug候选；通过写`测试验收=done`。
- 验证：`test_044_rejection_writes_failed_and_returns_confirmation`、`test_044_change_regression_not_bug_and_not_blocking`、`test_044_passing_acceptance_registers_nothing`。

### US2 失败run确认后由tf-register登记（P1）

- 覆盖场景：091-US2-AS1、091-US2-AS2、091-US2-AS3、091-US2-AS4、091-US2-AS5
- 实现要点：一条完成未通过run→一条bug候选；子进程调用`tf-register`生成确认单（预览，不写）；`--confirm <id>`重跑时校验确认号并经`tf-register --apply --confirm`写入；确认号不一致/run变化拒绝；严重度默认major可由`--severity`覆盖。
- 验证：`test_044_confirm_registers_one_bug_per_failed_run`、`test_044_severity_can_be_overridden`、`test_044_three_failures_make_three_bugs`、`test_maintenance_v165`确认号失效回归。

### US3 tf-test-implement执行两灯（P1）

- 覆盖场景：091-US3-AS1、091-US3-AS2、091-US3-AS3、091-US3-AS4、091-US3-AS5
- 实现要点：`tf-test-implement`新增`--to`/`--execute-until`(1/2)，默认1；第5灯done后内部调用`tf-test-check`；失败带bug确认信息停止；测试未done不调用；dry-run不调用；select禁止同用。
- 验证：`backend/tests/test_skill_test_two_lights_091.py`5项。

## 验证

- 后端全量：后端全量763 passed。
- 新增/更新测试：`test_skill_e2e_083.py`、`test_maintenance_v165.py`、`test_skill_test_two_lights_091.py`。
- 前端无改动。
- 规则：P25/P26，规则总数40；`rules.md`重生成。

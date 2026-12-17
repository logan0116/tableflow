# 任务清单：测试验收只看测试与tf-test-implement执行两灯

- **需求**：091-AR
- **规格**：`specs/091-test-accept-two-lights/spec.md`
- **计划**：`specs/091-test-accept-two-lights/plan.md`
- **生成时间**：2026-12-17
- **生成者**：手工设计（v1.20.12）

- [x] T001 `tf-test-check`只读ver/run/case：删除dep/bug旁证检查、变更回归bug与旧汇总bug写入；通过/失败只看run完成与结果/有效放行（覆盖场景：091-US1-AS1、091-US1-AS2、091-US1-AS3、091-US1-AS4）｜证据：`tf_test_check.py`重写；`test_044_rejection_writes_failed_and_returns_confirmation`、`test_044_change_regression_not_bug_and_not_blocking`
- [x] T002 失败先写`测试验收=failed`；待执行run不生成bug候选；通过写done并回读（覆盖场景：091-US1-AS1、091-US1-AS2、091-US1-AS3）｜证据：`_write_failed`；`test_044_passing_acceptance_registers_nothing`
- [x] T003 失败run逐条bug候选+tf-register子进程确认单+`--confirm`写入+确认号校验+严重度覆盖（覆盖场景：091-US2-AS1、091-US2-AS2、091-US2-AS3、091-US2-AS4、091-US2-AS5）｜证据：`_failed_run_bug_items`、`_invoke_register`；`test_044_confirm_registers_one_bug_per_failed_run`、`test_044_severity_can_be_overridden`、`test_044_three_failures_make_three_bugs`、`test_maintenance_v165`
- [x] T004 `tf-test-implement --to 2`/`--execute-until 2`两灯编排：第5灯done后内部调用tf-test-check；失败带确认信息停止；未done不调用；dry-run跳过；select禁止同用（覆盖场景：091-US3-AS1、091-US3-AS2、091-US3-AS3、091-US3-AS4、091-US3-AS5）｜证据：`_invoke_test_check`；`backend/tests/test_skill_test_two_lights_091.py`5项
- [x] T005 新增P25/P26规则、技能说明与规则文档；同步README/14-scenarios/open-issues/规格（覆盖场景：091-US1-AS1、091-US2-AS1、091-US3-AS1）｜证据：`rules.py`P25/P26（40条）；`rules.md`；`skills/tf-test-check/SKILL.md`、`skills/tf-test-implement/SKILL.md`
- [x] T006 跑后端全量回归（覆盖全部场景）｜证据：后端全量763 passed；新增/更新测试通过
- [x] T007 在8090登记`091-AR`与`v1.20.12`第一灯；不部署（覆盖场景：091-US1-AS1）｜证据：`091-AR`已登记`tableflow2`（确认号`3c32c5232744`），`v1.20.12`前四灯`done`、`测试版本号=v1.20.12test`、`用例清单=14`、run=0；未部署；见`release/_ops-8090-v1212/report.md`

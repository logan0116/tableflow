# 任务清单：三类状态写入职责与执行2/4灯快捷编排

- **需求**：089-AR
- **规格**：`specs/089-dev-status-and-shortcuts/spec.md`
- **计划**：`specs/089-dev-status-and-shortcuts/plan.md`
- **生成时间**：2026-12-17
- **生成者**：手工设计（v1.20.10）

- [x] T001 `tf-dev-implement`写三类状态：规格accepted、依赖passed、已知bug closed+解决版本+清空剩余；dry-run/plan-only不写（覆盖场景：089-US1-AS1、089-US1-AS2、089-US1-AS3、089-US1-AS4）｜证据：`_write_development_statuses`；`test_dev_implement_writes_three_statuses`
- [x] T002 `tf-dev-check`只校验不写状态：非accepted列为blocker并删除代写；保留测试版本号与用例清单闭合（覆盖场景：089-US2-AS1、089-US2-AS2、089-US2-AS3）｜证据：`test_dev_check_rejects_pending_acceptance_without_writing`；`close_case_manifest`/`record_test_version`保留
- [x] T003 发布链路不再代关bug；更新后继测试（覆盖场景：089-US2-AS4）｜证据：`successor_flow.on_release`移除`_close_defect`；`test_successor_076`更新通过
- [x] T004 `tf-dev-plan --to 2/4`内部编排；`--test-cmd`透传；dry-run/no-stage边界；`tf-test-plan`角色软件开发（覆盖场景：089-US3-AS1、089-US3-AS2、089-US3-AS3、089-US3-AS4、089-US3-AS5）｜证据：`test_dev_plan_to_2_runs_test_plan_internally`、`test_dev_plan_to_4_runs_all_three_internal_skills`
- [x] T005 更新技能说明（dev-plan/dev-implement/dev-check/test-plan）与角色标注（覆盖场景：089-US2-AS3、089-US3-AS5）｜证据：四个`SKILL.md`更新
- [x] T006 新增P20/P21规则并同步规则文档（覆盖场景：089-US1-AS1、089-US1-AS2、089-US1-AS3、089-US2-AS1、089-US2-AS4、089-US3-AS1、089-US3-AS2）｜证据：`rules.py` P20/P21；`rules.md`（35条）
- [x] T007 跑后端全量回归（覆盖全部实现场景）｜证据：后端全量749 passed；新增测试4项通过
- [x] T008 在8090登记`089-AR`与`v1.20.10`（第一灯）；不部署（覆盖场景：089-US3-AS1）｜证据：`089-AR`已登记`tableflow2`（确认号`684af9f427ef`），`v1.20.10`前四灯`done`、`测试版本号=v1.20.10test`、`用例清单=17`、run=0；临时桥接已移除；未部署；见`release/_ops-8090-v1210/report.md`
- [x] T009 场景14：dev-check业务失败写`开发验收=failed`并由后端联动`开发=doing`；dry-run/no-stage/已done/非planned/封版预检失败不写；不回滚三类状态（覆盖场景：089-US4-AS1、089-US4-AS2、089-US4-AS3、089-US4-AS4）｜证据：`_mark_dev_accept_failed`；`test_dev_check_rejects_pending_acceptance_without_writing`、`test_skill_dev_check_seal_073`
- [x] T010 `--to 4`封版参数透传；空版本/未挂范围拒绝；已完成灯跳过幂等（覆盖场景：089-US3-AS1、089-US3-AS2、089-US3-AS3、089-US3-AS4、089-US4-AS4）｜证据：`tf_dev_plan.py`参数与编排；`test_dev_plan_to_2/4`
- [x] T011 bug关闭写`单测结果=pass`；清理dev-check/SKILL、successor_flow、docs/RULES旧表述（覆盖场景：089-US1-AS3、089-US2-AS1、089-US2-AS4）｜证据：`_write_development_statuses`；`test_dev_implement_writes_three_statuses`；SKILL/doc更新
- [x] T012 更新089规格/计划/任务、P22规则、规则文档与台账；后端全量回归（覆盖全部场景）｜证据：`rules.py`P22（36条）；后端全量通过

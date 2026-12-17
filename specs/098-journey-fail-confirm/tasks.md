# 任务清单：用户旅程失败只返回缺陷候选与确认信息（A7方案A）

- **需求**：098-AR
- **规格**：`specs/098-journey-fail-confirm/spec.md`
- **计划**：`specs/098-journey-fail-confirm/plan.md`
- **生成时间**：2026-12-18
- **生成者**：手工设计（v1.20.20）

- [x] T001 改造旅程失败测试为A7-A预期并先验证失败（覆盖场景：098-US1-AS1、098-US1-AS2、098-US1-AS3、098-US2-AS1）｜证据：`test_journey_075.py`/`test_successor_076.py`先红（5失败）；改造为候选/无副作用/失败尝试阻断预期
- [x] T002 实现`journey_flow.record_attempt`失败分支只返回`defect_candidate`，不建bug/派修/继任/否决；保留失败run与事件/revision（覆盖场景：098-US1-AS1、098-US1-AS2、098-US1-AS3、098-US2-AS1、098-US2-AS2）｜证据：`journey_flow._defect_candidate`与失败分支；响应`defect_candidate`/`requires_confirmation=true`；不调用`_create_defect/_create_fix_work/ensure_successor`/不写`delivery_vetoes`；事件/rev保留
- [x] T003 适配/精简`test_successor_076.py`与阻塞/展示兼容测试，保证旧veto/后继接口兼容（覆盖场景：098-US2-AS1、098-US2-AS2、098-US1-AS3）｜证据：`test_successor_076.py`重写为候选无副作用/环境阻塞无副作用/后继只读兼容3项；`test_journey_075.py`9项通过
- [x] T004 同步075/076规格、tf-test-implement SKILL、P33规则/RULES.md；不修改RULES_v2评审稿（覆盖场景：098-US2-AS3）｜证据：`specs/075`/`specs/076`、`tf-test-implement/SKILL.md`、P33规则（总数47）、`docs/RULES.md`；`test_audit_p0_098.py`文档回归通过；未改`docs/RULES_v2.md`
- [x] T005 跑后端全量并推进`v1.20.20`前四灯、更新报告（覆盖场景：098-US1-AS1、098-US2-AS3）｜证据：后端全量`802 passed`；第三灯`tf-dev-implement`通过、098-AR accepted；第四灯`tf-dev-check`通过、测试版本`v1.20.20test`；8090已部署`tableflow:1.20.20`（commit `d0b7f287cc87378caed06bf305076f473668023f`，healthy）

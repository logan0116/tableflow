# 任务清单：版本管理范围列增加关联bug项

- **需求**：095-AR
- **规格**：`specs/095-version-range-bug/spec.md`
- **计划**：`specs/095-version-range-bug/plan.md`
- **生成时间**：2026-12-17
- **生成者**：手工设计（v1.20.17）

- [x] T001 新增范围列取值纯函数与页面渲染：独立/依赖/关联的bug三项，值取`-v-bug-ratio`，缺字段/空值显示`—`（覆盖场景：095-US1-AS1、095-US1-AS2、095-US1-AS3）｜证据：`frontend/src/version-range.ts`、`frontend/src/components/VersionManagement.tsx`；`version-range.test.ts`覆盖正常/缺字段/空值/0/0
- [x] T002 先写前端失败回归测试再实现：覆盖正常值、缺字段、空值、0/0、原有独立/依赖（覆盖场景：095-US1-AS1、095-US1-AS2、095-US1-AS3、095-US2-AS1）｜证据：`frontend/tests/version-range.test.ts`；先红（1失败）后绿（3项通过）
- [x] T003 跑前端测试与构建（覆盖场景：095-US2-AS1、095-US2-AS2）｜证据：`npm test` 36 passed；`npm run build`通过
- [x] T004 更新任务/报告/台账并提交（覆盖场景：095-US2-AS2）｜证据：提交`5c3a630`；报告`release/_ops-8090-v1217/report.md`
- [x] T005 推进`v1.20.17`前四灯（覆盖场景：095-US1-AS1、095-US2-AS2）｜证据：第二灯done；第三灯`tf-dev-implement`通过（后端全量792 passed、095-AR accepted）；第四灯`tf-dev-check`通过并写`测试版本号=v1.20.17test`；8090已部署`tableflow:1.20.17`（commit `55d0791`，healthy，页面资产含`关联的bug`）

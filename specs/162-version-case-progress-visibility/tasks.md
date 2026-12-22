# 任务清单：版本列表用例设计数量与执行进度可见性

- **需求**：162-AR
- **规格**：`specs/162-version-case-progress-visibility/spec.md`
- **计划**：`specs/162-version-case-progress-visibility/plan.md`

- [x] T001 扩展用例进度模型与共用组件：保留 `用例清单`/run 字段口径，输出独立设计数量/执行进度文案与可访问名称，无 run/空清单/旧契约缺字段不伪造（覆盖场景：162-US1-AS1、162-US1-AS2、162-US2-AS1、162-US2-AS2、162-US2-AS3、162-US2-AS4）｜证据：`frontend/src/case-progress.ts`、`frontend/src/components/CaseProgressView.tsx`、`frontend/tests/version-display-162-163.test.ts`。
- [x] T002 版本列表/详情接入分行可读进度并保持既有列、筛选、详情与用例口径一致；移除仅 title 截断展示（覆盖场景：162-US1-AS1、162-US1-AS2、162-US1-AS3、162-US1-AS4、162-US3-AS3）｜证据：`frontend/src/components/VersionManagement.tsx`、`frontend/src/components/VersionModal.tsx`、`frontend/tests/case-progress.test.ts`。
- [x] T003 响应式与可读/可访问样式：1440/1280 正常表格列宽不截断，768/390 堆叠卡片显示字段标签与完整关键进度，页面无横向溢出/无 ellipsis 隐藏、正文对比度保持（覆盖场景：162-US1-AS2、162-US1-AS3、162-US1-AS4、162-US3-AS1、162-US3-AS2、162-US3-AS4）｜证据：`frontend/src/workspace.css`；真实浏览器 1440/1280/768/390 几何/可见性/可访问名称/零写入断言 `release/_ops-8090-tableflow2-v12332/browser/browser-verification.json` 与 `version-list-*.png`。
- [x] T004 运行前端 `tsc --noEmit`、`npm test -- --run`（60 passed，含新增 162/163 回归与既有断言未删弱）、`npm run build`、`scripts/contrast_check.py` 及后端相关回归/全量；证据保存 `release/_ops-8090-tableflow2-v12332/verify-summary.md`，不改后端接口/字段/契约/规则/技能，不写真实业务数据，不发布部署（覆盖场景：162-US3-AS3、162-US3-AS4）｜证据：`release/_ops-8090-tableflow2-v12332/verify-summary.md`、`frontend-test.log`（60 passed）、`frontend-build.log`、`frontend-tsc.log`、`contrast-check.log`、`browser/browser-verification.json` 与四视口截图、`backend-targeted.log`（59 passed）、`pytest-full-final.log`（1093 passed）。

# 缺陷修复任务清单：BUG-v1.23.39-03

- **缺陷**：`BUG-v1.23.39-03`；**修复版本**：`v1.23.41`
- **计划**：`specs/BUG-v1.23.39-03-version-list-release-column/plan.md`

- [x] T001 移除列表发布列三行固定占位并保留核心信息（覆盖：C01、C02）｜证据：`VersionManagement.tsx` 删除 `release-history-line`/`delivery-line`/`deployment-line`，保留 `ReleaseChip`、发布条件与 `.release-summary` 条件渲染；`frontend/tests/version-bugs-041.test.ts` 覆盖无占位/仅核心信息；浏览器四视口 `bug_03_list_release_column` 断言 planned 行仅 2 个 span、无占位文本/元素。
- [x] T002 真实发布/交付/部署按版本摘要且不串行（覆盖：C03）｜证据：`release-history.ts::releaseListSummary` 仅返回真实事实并按 `versionId` 过滤部署；浏览器 `v1.0.0` 摘要 `历史发布 已正式发布 · 交付 已发布 · 部署 现场甲 已部署 v1.0.0`，`v1.1.0/v1.2.0` 无摘要；详情事实区“发布状态/历史正式发布/交付记录/当前部署”及 aria 完整。
- [x] T003 四视口布局/键盘/筛选/对比度/零写入与旧契约（覆盖：C04、C05、C06）｜证据：浏览器 1440/1280/768/390 `no_overflow`、发布列对比度最小 5.47、行 Enter 打开/Escape 关闭、筛选 `v1.1.0` 正常、旧契约 `legacy7` 发布列无占位且详情保持旧布局；`ui-verification.json::zero_write` 前后一致；前端 tsc/84 tests/build/contrast 与静态检查通过。

- 完整验证日志/回执与浏览器证据索引：`release/_ops-8090-tableflow2-v12341/verify-summary.md`、`release/_ops-8090-tableflow2-v12341/browser/ui-verification.json`。

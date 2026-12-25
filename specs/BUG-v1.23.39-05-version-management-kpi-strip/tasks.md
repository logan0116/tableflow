# 缺陷修复任务清单：BUG-v1.23.39-05

- **缺陷**：`BUG-v1.23.39-05`；**修复版本**：`v1.23.41`
- **计划**：`specs/BUG-v1.23.39-05-version-management-kpi-strip/plan.md`

- [x] T001 顶部挂载概览看板并保证八项同源（覆盖：C01、C02）｜证据：`VersionManagement.tsx` 顶部 `<KpiStrip>` + `App.tsx` 传入既有 `overview` 状态；四视口浏览器 `bug_05_kpi_strip` 对比 GET overview 字段逐项一致（idproj: latestReleased v1.0.0 / inProgress v1.2.0 / casesTotal 2；legacy7 全八项），位置在 tabs 下、筛选/列表上方，无遮挡。
- [x] T002 加载/失败/重试/空态/桶明细恢复（覆盖：C03）｜证据：`overview-parse.ts`/`api.ts` 边界校验；浏览器延迟加载 `aria-busy=true`+“正在加载项目统计…”；故障队列依次验证 503、500、非 JSON、缺字段、网络失败显示 `role=alert` 且键盘重试后恢复；空项目显示 `—`；legacy7 四个计数桶键盘打开，明细行与 overview 计数一致，桶 503 后重试恢复；`ui-verification.json::bug_05_failures_retry`、`bug_05_buckets`、`bad_responses`（仅预期 GET 5xx）。
- [x] T003 切换/刷新/迟到响应/四视口/读屏/零写入与回归（覆盖：C04、C05、C06、C07）｜证据：浏览器 1440/1280/768/390 位置/对比度最小 5.25/无截断/无溢出，其他页签切换返回正常；挂起 idproj overview 切到 idlong 后旧响应放行不串项目，刷新更新并恢复；`ui-verification.json::zero_write` 前后 DB 哈希/行数/audit/交付/部署一致；`frontend/tests/version-bugs-041.test.ts` 与既有 `kpi-format.test.ts`/069 后端测试保持通过；前端 tsc/84 tests/build/contrast、后端全量与静态检查通过。

- 完整验证日志/回执与浏览器证据索引：`release/_ops-8090-tableflow2-v12341/verify-summary.md`、`release/_ops-8090-tableflow2-v12341/browser/ui-verification.json`。

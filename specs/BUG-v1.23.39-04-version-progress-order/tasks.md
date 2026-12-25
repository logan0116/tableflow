# 缺陷修复任务清单：BUG-v1.23.39-04

- **缺陷**：`BUG-v1.23.39-04`；**修复版本**：`v1.23.41`
- **计划**：`specs/BUG-v1.23.39-04-version-progress-order/plan.md`

- [x] T001 六节点单一有序列表与顶部说明条移除（覆盖：C01、C02）｜证据：`VersionProgress.tsx` 删除 `rail-responsibility`/`rail-order-note` 与 dev/test 分组，改为 `facts.map((fact,index)=>step(fact,index))`；浏览器四视口 `bug_04_detail_progress` 断言 DOM label 顺序与 `data-stage-index=1..6`、无 `.rail-group`、无两条说明文本。
- [x] T002 责任文案去重/封版标注/旧契约兼容（覆盖：C03、C04）｜证据：`responsibility.ts::stageOwnerDisplay` 与 `VersionProgress.tsx` 去重逻辑；正常/长名称/未指派夹具不出现 `开发 Agent · 开发 Agent`/`null`/`undefined`；`.step-seal` 仅④灯一处；旧契约 `legacy7` 详情保留 `rail-group dev/test`。
- [x] T003 键盘/对比度/四视口/零写入与静态/build（覆盖：C05、C06）｜证据：浏览器四视口六节点 Tab 依次聚焦 `1..6` 且 outline 可见、Escape 关闭；rail 对比度最小 6.29、无溢出/截断；`ui-verification.json::zero_write` 一致；前端 tsc/84 tests/build/contrast、后端/静态全量通过（见 v1.23.41 验证日志）。

- 完整验证日志/回执与浏览器证据索引：`release/_ops-8090-tableflow2-v12341/verify-summary.md`、`release/_ops-8090-tableflow2-v12341/browser/ui-verification.json`。

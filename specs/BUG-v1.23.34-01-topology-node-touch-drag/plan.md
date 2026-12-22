# 修复实现计划：BUG-v1.23.34-01

- **缺陷**：`BUG-v1.23.34-01`（`165-AR-C06`）
- **修复版本**：`v1.23.36`
- **规格**：`specs/165-topology-touch-scroll/spec.md`（v1.23.36 修复补充）

## 实现项

- 覆盖场景：165-US2-AS1、165-US2-AS2、165-US2-AS3、165-US2-AS4、165-US3-AS1、165-US3-AS2、165-US3-AS3。
- 根因：Chrome 对 SVG 内部节点矩形/组合不按 `touch-action:none` 阻止手势；触摸命中节点矩形主体时触发 `pointercancel`/`lostpointercapture`，节点未移动。
- 修复：`TopologyGraphView.tsx` 在 SVG 上挂载非 passive `touchstart` 监听，仅当触摸起点位于 `.topology-node`（含所有后代 rect/text）时 `preventDefault()` 阻止浏览器手势；空白/padding/连线/标签/纵向页面保持原生滚动；卸载清理监听无泄漏。
- 验证：`frontend/tests/topology-touch-labels-165-166.test.ts`（68 passed）；真实 Chrome CDP 390/768/1440/1280 触摸矩形/文字/Agent、阈值/长距离/取消/移出/重置/鼠标对照/零写入见 `release/_ops-8090-tableflow2-v12336/browser/browser-verification.json`。

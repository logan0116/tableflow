# 修复实现计划：BUG-v1.23.34-02

- **缺陷**：`BUG-v1.23.34-02`（`165-AR-C13`）
- **修复版本**：`v1.23.36`
- **规格**：`specs/165-topology-touch-scroll/spec.md`（v1.23.36 修复补充）

## 实现项

- 覆盖场景：165-US2-AS1、165-US2-AS2、165-US2-AS3、165-US2-AS4、165-US3-AS1、165-US3-AS2、165-US3-AS3。
- 根因：与 `BUG-v1.23.34-01` 同源；组合路径中节点矩形触摸拖动被 pointercancel 取消导致节点未移动。
- 修复：复用节点及后代局部 touchstart 阻止默认手势；空白滑动、取消/移出回退、重置、再次滚动、键盘/读屏列表保持；项目切换/空拓扑无状态串用。
- 验证：真实 Chrome CDP 390/768 组合路径（空白滑动→节点 rect/text 拖动→取消/移出→重置→再次滑动→键盘焦点/读屏）、多轮重置/多节点、项目切换/空拓扑、零写入见 `release/_ops-8090-tableflow2-v12336/browser/browser-verification.json` 与 `browser/390-touch-combo.png`。

# 修复任务清单：BUG-v1.23.34-01

- [x] T001 定位复现节点 rect 触摸拖动 pointercancel 根因并实现节点及后代局部 touchstart 阻止默认手势、空白保持原生滚动，保留取消/移出回退、重置与键盘/读屏行为（覆盖场景：165-US2-AS1、165-US2-AS2、165-US2-AS3、165-US2-AS4、165-US3-AS1、165-US3-AS2）｜证据：`frontend/src/components/TopologyGraphView.tsx`、`frontend/tests/topology-touch-labels-165-166.test.ts`、`release/_ops-8090-tableflow2-v12336/browser/browser-verification.json`。
- [x] T002 跑前端 tsc/test/build/对比度、后端定向/全量、静态 6 项与四视口真实浏览器回归并保存脱敏证据（覆盖场景：165-US2-AS1、165-US2-AS2、165-US2-AS3、165-US2-AS4、165-US3-AS3）｜证据：`release/_ops-8090-tableflow2-v12336/fix-verify-summary.md`、`frontend-test-fix.log`（68 passed）、`browser/browser-verification.json`、`browser/390-touch-rect-drag.png`。

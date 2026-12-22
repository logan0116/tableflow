# 修复任务清单：BUG-v1.23.34-02

- [x] T001 修复组合路径节点触摸拖动同源根因并验证空白/取消/重置/再次滚动/键盘焦点/读屏与项目切换/空拓扑无残留状态（覆盖场景：165-US2-AS1、165-US2-AS2、165-US2-AS3、165-US2-AS4、165-US3-AS1、165-US3-AS2、165-US3-AS3）｜证据：`frontend/src/components/TopologyGraphView.tsx`、`frontend/tests/topology-touch-labels-165-166.test.ts`；`release/_ops-8090-tableflow2-v12336/browser/browser-verification.json`（390_combo/390_region_gestures/project_switch）、`browser/390-touch-combo.png`。
- [x] T002 跑前端 tsc/test/build/对比度、后端定向/全量、静态 6 项与 390/768/1440/1280 浏览器回归并保存脱敏证据（覆盖场景：165-US1-AS1、165-US1-AS2、165-US1-AS3、165-US1-AS4、165-US3-AS4）｜证据：`release/_ops-8090-tableflow2-v12336/fix-verify-summary.md`、`frontend-test-fix.log`（68 passed）、`browser/browser-verification.json`。

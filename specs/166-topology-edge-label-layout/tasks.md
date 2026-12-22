# 任务清单：拓扑图连线标签布局不越界且仅重叠错开

- **需求**：166-AR
- **规格**：`specs/166-topology-edge-label-layout/spec.md`
- **计划**：`specs/166-topology-edge-label-layout/plan.md`

- [x] T001 实现标签完整块边界布局算法：主/副标签宽度、行高、换行、碰撞盒；仅重叠/过近边错开，自然分离边保持默认偏移 0；共享中点/多入口/版本多行按自然顺序确定性避让，保留 ≥54 既有密集断言；0/1/多条边安全无 NaN，不增删合并边/文案/tone，不改节点基础布局口径（覆盖场景：166-US1-AS1、166-US1-AS2、166-US1-AS3、166-US1-AS4、166-US2-AS1、166-US2-AS2、166-US2-AS4、166-US3-AS3）｜证据：`frontend/src/topology.ts`、`frontend/tests/topology-touch-labels-165-166.test.ts`、既有 `topology-workspace.test.ts`/`init-topology.test.ts` 断言通过。
- [x] T002 标签边界/长文案安全与动态随动：完整块约束在 viewBox 安全边距内，长主/副标签换行保留全文不截断、读屏隐藏列表保留原文；默认布局极端长标签自动扩展画布高度并重算；节点拖动后按当前坐标重算标签仍不越界/不重叠、重置恢复默认；空/无边沿用既有提示（覆盖场景：166-US2-AS2、166-US2-AS3、166-US2-AS4、166-US3-AS2、166-US3-AS4）｜证据：`frontend/src/topology.ts`、`frontend/src/components/TopologyGraphView.tsx`；真实浏览器 `browser/topology-long-1440.png`/`topology-long-390.png`、`browser/browser-verification.json`（long/shared/版本/拖动重置几何）。
- [x] T003 接入渲染与既有交互/可访问性保持：按当前节点位置渲染连线路径与分行主/副标签（保留原 class/ARIA/title/隐藏节点连线有序列表/Tab 顺序/焦点/重置/165 触摸滚动）；1440/1280/768/390 标签均在内容可视范围无越界/裁切/重叠且不被节点/相邻元素遮挡，390/768 触摸可达最右标签（覆盖场景：166-US1-AS1、166-US1-AS2、166-US1-AS3、166-US3-AS1、166-US3-AS2、166-US3-AS3）｜证据：`frontend/src/components/TopologyGraphView.tsx`、`frontend/src/workspace.css`；四视口截图 `browser/topology-3pairs-{1440,1280,768,390}.png`、`topology-shared-*.png`、`topology-version-1440.png`、`browser/browser-verification.json`。
- [x] T004 回归与证据：`tsc --noEmit`、`npm test -- --run`（67 passed，既有断言未删弱）、`npm run build`、`contrast_check.py`、后端定向/全量、静态契约/规则 6 项全部通过；未改后端接口/字段/契约/规则/技能/业务数据/凭据，未改 v1.23.34 用例或清单，未动 v1.23.35，未发布部署，自动化与测试 Agent 独立验收分开（覆盖场景：166-US1-AS4、166-US3-AS1、166-US3-AS2、166-US3-AS4）｜证据：`release/_ops-8090-tableflow2-v12334/verify-summary.md`、`frontend-tsc.log`、`frontend-test.log`、`frontend-build.log`、`contrast-check.log`、`browser/browser-verification.json`、`backend-targeted.log`、`pytest-full.log`。

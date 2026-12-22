# 实现计划：拓扑图连线标签布局不越界且仅重叠错开

- **需求**：166-AR
- **规格**：`specs/166-topology-edge-label-layout/spec.md`
- **基线修订**：首次

## 实现项

### US1 桌面三对设备/Agent 场景下所有连线标签位于可视范围（P0）

- 覆盖场景：166-US1-AS1、166-US1-AS2、166-US1-AS3、166-US1-AS4
- 实现要点：
  - `frontend/src/topology.ts`：新增完整标签块度量/换行与 `layoutEdgeLabels` 几何布局，按主标签 + 副标签（字体/行高/换行/宽度）计算碰撞盒；默认 `placeLabels` 仅将布局偏移写回既有 `labelOffset`，不改变节点/连线 id/数量/顺序/文案/tone 与 `layoutTopology` 节点基础坐标。
  - `frontend/src/components/TopologyGraphView.tsx`：使用 `layoutEdgeLabels(graph, positions)` 按当前节点位置渲染连线路径与主/副标签 `<tspan>`（保留 `.topology-edge-label`/`.topology-edge-sub`、完整文案不截断、隐藏节点/连线列表不变）；三对节点高度 288 时自然分离标签保持中点/偏移 0，首尾不再越出到 -26.67/314.67；1/2/3/4+ 对节点/连线自适应，不特殊硬编码 3 条边。
- 验证方式：单测覆盖三对节点高度 288/1-4 对节点/共享端点；真实浏览器 1440/1280/768/390 测量标签块 `getBBox` 位于 SVG viewBox 内（上下左右安全边距）、互不重叠、不被节点遮挡、与 a11y 列表一致；截图 `topology-3pairs-*.png`、`topology-shared-*.png`、`topology-long-*.png`、`topology-version-1440.png`。

### US2 仅对重叠/过近的边错开并核对标签边界（P0）

- 覆盖场景：166-US2-AS1、166-US2-AS2、166-US2-AS3、166-US2-AS4
- 实现要点：
  - 碰撞检测仅合并标签块重叠/过近（含水平/垂直完整块）的边，组成避让组按自然顺序确定性排列：分离边保持自然中点/默认偏移 0；重叠/共享中点边按固定最小间距（满足既有 077 密集断言 ≥54）错开，顺序稳定可复现；同源/同目标/多入口/跨行/版本多职责均按边一一对应不丢失不合并。
  - 边界安全：标签块按完整宽度/行高/换行（长主副标签不截断、原文保留于 SVG 与读屏列表）被约束在 viewBox 上下左右安全边距内；默认布局遇极端长标签/未适配画布高度时 `placeLabels` 仅扩展画布高度（保留宽度与节点/连线语义）并重新布局，不压缩重叠；节点拖动后动态重算仍将标签约束在可视范围并可重置恢复；空拓扑/0 边返回空布局无除零/NaN。
- 验证方式：单测覆盖仅重叠边错开/分离边 0 偏移/6 条共享中点/长标签换行全文/0/1/4+边/版本多行/动态拖动边界；真实浏览器 shared/long 项目四视口与版本拓扑几何断言、拖动标签随动与重置、长标签 a11y 全文、截图与 `browser-verification.json`。

### US3 多屏幕尺寸、数据口径、可访问列表与既有交互回归（P1）

- 覆盖场景：166-US3-AS1、166-US3-AS2、166-US3-AS3、166-US3-AS4
- 实现要点：
  - 1440/1280/768/390 标签均在内容可视范围无裁切/重叠；390/768 触摸横向滚动可访问最左/最右标签且不被边框/滚动条/相邻标签遮挡（与 165 协同，画布内容宽度/高度语义保持）；节点/连线数据口径、默认节点坐标、隐藏节点/连线有序列表、Tab 焦点/ARIA/title/对比度保持；节点拖动后标签随连线动态重算安全约束，重置恢复默认；旧契约/身份模型/初始化弹窗复用同一组件布局生效，无后端/接口/契约/规则改动与业务写入。
- 验证方式：真实浏览器四视口/390 触摸横向滚动/拖动重置/焦点与 a11y 断言；前端 `tsc --noEmit`、`npm test -- --run`（67 passed，含新增 7 项）、`npm run build`、对比度检查与既有 151/147/164 拓扑/身份/响应式回归通过，既有断言未删弱；后端定向/全量通过；证据脱敏保存 `release/`。

## 验证

- 单测范围：`frontend/tests/topology-touch-labels-165-166.test.ts`、`topology-workspace.test.ts`、`init-topology.test.ts`、`topology-redesign-151.test.ts`、`identity-topology-copy.test.ts` 等既有回归
- 验证命令：`cd frontend && npx tsc --noEmit && npm test -- --run && npm run build`；`python3 scripts/contrast_check.py`；`cd backend && .venv/bin/python -m pytest -q`
- 结论：通过（详见 `release/_ops-8090-tableflow2-v12334/verify-summary.md`）

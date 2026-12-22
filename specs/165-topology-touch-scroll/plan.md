# 实现计划：拓扑图触摸横向滚动与节点拖动区分

- **需求**：165-AR
- **规格**：`specs/165-topology-touch-scroll/spec.md`
- **基线修订**：首次

## 实现项

### US1 触屏在窄屏画布空白区域可横向滑动访问全部拓扑内容（P0）

- 覆盖场景：165-US1-AS1、165-US1-AS2、165-US1-AS3、165-US1-AS4
- 实现要点：
  - `frontend/src/styles.css`：将 `.topology-graph` 由 `touch-action: none` 改为 `touch-action: pan-x pan-y`，保留页面纵向滚动和画布/容器横向原生滚动；仅 `.topology-node` 及其后代 `rect`/`text` 设置 `touch-action: none` 与 `user-select: none`，节点上触摸拖动不被浏览器滚动取消，空白/连线/标签/边框内 padding 交还原生滚动。
  - `frontend/src/workspace.css`：`.topology-page .topology-graph-frame` 保留 `overflow-x: auto`、`-webkit-overflow-scrolling: touch`，追加 `touch-action: pan-x pan-y`、`overscroll-behavior-x: contain`；`.topology-page .topology-graph { touch-action: pan-x pan-y; }`、`.topology-page .topology-node, .topology-page .topology-node * { touch-action: none; }`；`frontend/index.html` 补齐移动视口 meta（`width=device-width, initial-scale=1`），使 390/768 触摸移动视口与桌面窄屏断点一致。
  - 画布内容宽度/viewBox 语义、节点/连线数据、默认布局坐标、重置/提示/可访问列表不变；内容完整适配时不强制滚动/留白拉伸（768 桌面窄屏内容适配时 `scrollLeft` 保持 0、全部节点/标签在画框内）。
- 验证方式：真实 Chrome 触摸视口（390×844 移动触摸：画框可见 330 / 内容 616；768×1024 触摸适配）用 CDP 真实触摸事件从 SVG 空白、画框 padding、连线路径、连线标签起点横向滑动，校验 `scrollLeft` 从 0 增大、连续滑动达到最大滚动位置、最右节点/标签进入画框无裁切；1440/1280 桌面布局/滚动回归、页面无异常横向溢出；保存截图与 `browser/browser-verification.json`。

### US2 节点拖动与画布原生滚动互不冲突且可恢复（P0）

- 覆盖场景：165-US2-AS1、165-US2-AS2、165-US2-AS3、165-US2-AS4
- 实现要点：
  - `frontend/src/components/TopologyGraphView.tsx`：仅节点 `<g>` 的 `onPointerDown` 启动本地拖动；拖动记录 `pointerId`/捕获目标，只接受相同指针的 move/up；空白/连线/标签无 pointerdown 拖动入口、无全局 preventDefault/滚动锁定。
  - 移出 SVG 边界（move 坐标越界）、`pointercancel`、`lostpointercapture`、节点捕获释放/中断时安全结束并回退该次拖动偏移、释放 pointer capture；正常释放保留节点本地偏移并联动对应连线/标签；重置布局清空全部偏移并更新按钮禁用状态；连续拖动/重置可恢复；触摸/鼠标行为一致，全程零业务写。
- 验证方式：真实触摸拖动节点（只改该节点、其他节点不动、画布 `scrollLeft` 不变、连线/标签路径更新）、鼠标拖动、空白/连线/标签/画框 padding 起点只滚动不拖节点保持重置禁用、`touchCancel` 与移出 SVG 后回退且后续滚动/拖动正常、重置按钮键盘/点击恢复默认与禁用；单测 `topology-touch-labels-165-166.test.ts` 结构断言；网络无写请求、临时库 sha256/记录数前后一致。

### US3 触屏可达性、内容无遮挡、键盘/重置/无业务写入与多宽度验证（P1）

- 覆盖场景：165-US3-AS1、165-US3-AS2、165-US3-AS3、165-US3-AS4
- 实现要点：
  - 保留节点 Tab 焦点顺序/ARIA/`<title>`、隐藏节点/连线有序文字列表、重置按钮名称/禁用状态/键盘可用、SVG/frame 语义；画布尺寸/滚动条/边框视觉保留；1440/1280 桌面无异常横向溢出/滚动锁定；空拓扑/无连线沿用既有提示无滚动陷阱；项目/视图切换本地状态不串。
  - 真实浏览器四视口（1440/1280/768/390）几何/可访问性/焦点/对比度/零写入断言；前端类型检查、单测、构建、对比度与既有拓扑/身份/响应式/后端回归通过，既有断言不删弱；证据脱敏保存 `release/`。
- 验证方式：`browser/verify_browser.py` + 四视口截图/`browser-verification.json`；`frontend/tests/topology-touch-labels-165-166.test.ts` 及既有 151/147/164 测试；`scripts/contrast_check.py`；后端定向/全量。

## 验证

- 单测范围：`frontend/tests/topology-touch-labels-165-166.test.ts`、既有拓扑/身份/响应式/工作台前端测试及后端拓扑读接口相关回归
- 验证命令：`cd frontend && npx tsc --noEmit && npm test -- --run && npm run build`；`python3 scripts/contrast_check.py`；`cd backend && .venv/bin/python -m pytest -q`
- 结论：通过（详见 `release/_ops-8090-tableflow2-v12334/verify-summary.md`）

## v1.23.36 修复实现（BUG-v1.23.34-01 / BUG-v1.23.34-02）

- 覆盖缺陷：`BUG-v1.23.34-01`（165-AR-C06：390 真实 CDP 触摸拖动节点被 pointercancel 取消，节点未移动）、`BUG-v1.23.34-02`（165-AR-C13：组合路径中节点触摸拖动失败）；覆盖既有场景 165-US1-AS1~AS4、165-US2-AS1~AS4、165-US3-AS1~AS4。
- 根因：Chrome 对 SVG 内部节点 `<rect>`/`<g>` 上 `touch-action:none` 未按预期阻止浏览器平移手势，命中节点矩形主体时在阈值内触发 `pointercancel`/`lostpointercapture`；命中文字后代时同款手势可通过，导致测试仅偶然通过/失败。
- 修复：`frontend/src/components/TopologyGraphView.tsx` 在 SVG 上挂载非 passive 原生 `touchstart` 监听（`{ passive: false }`），仅在触摸起点 `target.closest(".topology-node")`（节点矩形与标题/副标题/元信息等全部后代）时 `preventDefault()` 阻止浏览器手势；空白、画框 padding、连线路径、连线标签不阻止，保持原生横向滚动与页面纵向滚动；组件卸载/节点数变化清理监听无泄漏；保留既有 pointer capture、pointercancel/移出 SVG 安全回退、重置、键盘焦点/读屏列表与标签动态布局。
- 验证与证据：`frontend/tests/topology-touch-labels-165-166.test.ts` 增加 BUG-v1.23.34-01/02 局部 touchstart 回归断言（总计 68 passed）；真实 Chrome（Playwright CDP，390×844 `has_touch+is_mobile+device_scale_factor=2`，与测试 Agent 同参数/同 topo165 夹具）实测节点中心 `rect`、标题/副标题/元信息 `text`、Agent 节点 `rect`/`text` 全部持续 pointermove/pointerup 无 pointercancel，40×12 八步仅移动对应节点、不滚动画布/页面、其他节点不变、连线/标签联动、重置恢复；5/15/40/80px 阈值、多节点、touchCancel/移出 SVG 回退、空白/padding/路径/标签起点仅原生滚动、空白纵向滚动、组合路径、项目切换/空拓扑、768/390/1440/1280 几何/鼠标对照与零写入见 `release/_ops-8090-tableflow2-v12336/browser/browser-verification.json` 与 `browser/*.png`。
- 质量与边界：前端 tsc/68 tests/build/对比度、后端定向与全量、`ruff`/`check_contracts`/`check_contract_drift`/`check_skill_fields --strict`/`check_rules`/`build_rules_doc --check` 通过；未改 166 标签算法/数据口径/后端接口/契约/规则/技能，未改 v1.23.36 用例/第二灯清单/v1.23.34 历史失败 run/v1.23.35，不发布部署。

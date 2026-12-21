# 实现计划：项目拓扑页面视觉与信息呈现重新设计

- **需求**：`151-AR`
- **规格**：`specs/151-topology-redesign/spec.md`
- **生成时间**：2026-12-21
- **基线修订**：首次
- **状态**：已实现（仅前端展示层/CSS/新增测试；未改业务逻辑、数据口径、接口、权限、路由或页签位置）
- **覆盖场景**：151-US1-AS1、151-US1-AS2、151-US1-AS3、151-US2-AS1、151-US2-AS2、151-US2-AS3、151-US3-AS1、151-US3-AS2

## 1. 现状盘点与设计起点

### 1.1 入口、路由与视图分派（不可变）

- `frontend/src/App.tsx`：`page === "topology"` 渲染 `<TopologyPage init={init.data} error={init.error} identity={identity.data} currentVersionId={currentVersion?.id} onRefresh={...} />`；页面状态栏 alerts 继续读取 `init.error`/`readiness.problems`。
- `frontend/src/workspace.ts`：`pages.topology = "项目拓扑"`，`pageOrder = ["home","specs","deps","bugs","cases","topology"]`，`parseRoute` 支持 `?page=topology`/`?project=p&page=topology`，`actionFor` 的 topology 引导保持。
- `frontend/src/components/TopologyPage.tsx`：`identity?.identity_model` 为真时直接渲染 `IdentityPage`；否则按版本号降序维护 `versionId` 状态（优先保留当前选择/当前版本，默认取最新），构建 `buildProjectTopology(init)` 与 `buildVersionTopology(init, versionId)`，渲染旧契约拓扑与管理视图；本地 error/loading 文案与分支保持不变。

### 1.2 board@8 身份模型视图（`IdentityPage.tsx`）

- 根容器 `card page-card`，首部 `topo-head` 仅一个 `h2`“项目身份”和一行契约说明；
- `topo-admin` 直接放 `<label>`、原生 `<input type="password" autoComplete="off">` 和说明文字，输入框没有 `.field` 包装，视觉上挤在一条工具栏中；
- Agent 卡片使用 `init-grid`（宽屏 1.1fr/0.9fr）与 `card topo-card`，卡片头 `h3` 显示“角色 · 名称”、次行 `agent_id · 状态`，`facts` 显示 Key 标识/未签发；
- 四个操作按钮（复制 Prompt / 复制 Key / 换发 Key / 吊销 Key）在 `topo-admin-actions` 中同样式并排，未区分主次/危险操作，也没有按“需要口令”分组提示；
- 错误 `empty-row role="alert"` 与通知 `quiet role="status"` 为普通文本，视觉权重不稳定；`copyPrompt`（无需口令）、`requireToken`（校验口令）、`copyKey`（调 `adminRevealKey`）、`reissue`（`adminReissueIdentityKey` + `onRefresh`）、`revoke`（`adminRevokeKey` + `onRefresh`）、`sessionStorage` 读写逻辑已实现，必须原样保留。

### 1.3 旧契约/兼容拓扑与管理视图

- `TopologyManagement.tsx` 外层 `topology-page`：先渲染 `topo-admin` 状态条（只读视图/管理已解锁 + 进入管理或新建设备/创建 Agent/退出管理），未解锁时仅状态条；解锁后 `children` 之后追加 `manage-block` Agent 名册表与 API Key 表；另含解锁、创建 Agent、新建设备、Key 明文/Prompt 等弹层与 `Escape` 关闭/确认逻辑。
- `TopologyPage.tsx` 主体：`init-grid` 两列卡片“设备 ↔ Agent”（`init.devices.length`/`init.agents.length`）与“版本 ↔ Agent”（`topo-toolbar` 版本下拉 + `TopologyGraphView` + `selectedVersion` facts：本版开发/本版验收/委派状态/修订 + 问题提示）；其下 `init-grid detail-grid` 三列 `<details class="card page-card topology-details">`：入口明细/隔离披露/收件演练回执，含计数与“暂无…”空态。
- `TopologyGraphView.tsx`：`.topology-panel` 内 `.topology-toolbar`（`graph.note` + 重置布局按钮）→ 可选 `topology-warning` → `svg.topology-graph`（固定 `GRAPH_WIDTH=720`/`graph.height` viewBox、`role="img"`、边 `.topology-edge`、节点 `.topology-node` `tabIndex=0`/`role="img"`/`aria-label`/`<title>`）→ `.topology-a11y.sr-only` 节点/连线文字列表 → `.topology-hint`。
- 数据结构与投影全部来自 `frontend/src/topology.ts`（`buildProjectTopology`/`buildVersionTopology`/`layoutTopology`/`stateLabel`/`agentRoleLabel`）；`GRAPH_WIDTH=720`、`NODE_WIDTH=200`、`NODE_HEIGHT=72`、`NODE_GAP_Y=16`、`TOP_PAD=20` 等布局常量不修改口径；旧契约/迁移兼容只读字段。
- 现有管理表格：`manage-block` 内 `.table-scroll` + `.grid-table`（Agent 名册：Agent/角色/所属设备/联测状态/删除；API Key：Agent/标签、Key 标识、状态、签发时间/复制/吊销）；弹层使用 `.modal`/`.form`/`.field`/`.key-reveal` 等既有类。

### 1.4 样式与视觉问题清单

- 样式来源：`frontend/src/styles.css`（`.topology-panel`/`.topology-graph`/`.topology-node*`/`.topology-edge*`/`.topology-empty/warning/hint/details` 等较老样式，局部硬编码 `color-mix` 色彩）；`frontend/src/workspace.css`（设计 token `--page/--surface/--surface-2/--ink/--ink-2/--ink-3/--line/--line-2/--line-soft/--accent/--accent-tint/--ok/--warn/--bad/--neutral-tint/--radius/--radius-sm/--shadow/--shadow-sm/--font/--mono`，以及 `.topology-page`/`.init-grid`/`.topo-card`/`.topo-head`/`.topo-admin*`/`.detail-grid`/`.manage-block`/`.facts`/`.agent-role-chip`/`.key-reveal` 等）。
- 每张 `topo-card` 内又套 `topology-panel` 边框，形成卡中卡双层边框；`styles.css` 与 `workspace.css` 对 `topology-details` 有重复/分散定义；状态 chip（`.chip`/`.agent-role-chip`）与按钮（`.btn`）在 topo 区与工作台其他页视觉语言不完全一致。
- 页面缺少“标题区 + 概览/统计 + 状态/管理权限”统一页头；身份视图无页面级 h1/概览，旧视图顶部管理条与两图卡片之间缺清晰主次；错误/空/加载状态平铺在 `empty-row`/`quiet`，层次弱。
- 窄屏：`.init-grid` ≤900 单列、`.detail-grid` ≤900 单列；但 `.topology-graph` 固定 viewBox 整体缩小，200×72 节点内 11–13px 文本在 390px 宽度被缩到约 6–7px，连线主/副标签和长节点文本可读性差；`.topo-admin`/action 按钮在 ≤560 才简单换行，工具栏与身份口令输入在中等宽度易挤。
- 现有前端测试（必须保持通过、不得删弱）：`init-topology.test.ts`（拓扑图节点/边/标签/空态/布局/078/角色）、`topology-workspace.test.ts`、`ui-cleanup-136-138.test.ts`（页签顺序与路由）、`workspace.test.ts`、`remove-next-step-137.test.ts`、`kpi-format.test.ts`、`version-grouping.test.ts` 等；`scripts/contrast_check.py` 检查 `styles.css` 结构色令牌对白底对比度。

## 2. 设计原则与不可变边界

- **只改展示层**：允许修改 `TopologyPage.tsx`/`IdentityPage.tsx`/`TopologyManagement.tsx`/`TopologyGraphView.tsx` 的 JSX 结构、纯展示子组件、className/ARIA/展示派生统计与 CSS；不得修改 `frontend/src/topology.ts`、`frontend/src/api.ts`、`frontend/src/types.ts` 的数据结构/接口约定、`App.tsx` 的取数与路由、`workspace.ts` 的页签顺序/路由解析，不做任何后端/数据库/接口/权限变更。
- **不新增业务能力**：所有概览统计/状态徽标只能由现有 `identity`/`init` 字段计算（如 `identity.agents.length`、活跃 Key 数、`init.devices.length`、`init.agents.length`、`init.entries.length`、`readiness.problems.length` 等）；不得伪造/推断权限或新增字段；拓扑图数据模型仍由 `topology.ts` 投影。
- **权限与安全边界原样**：管理口令只从输入框/sessionStorage 读取；复制 Key、换发、吊销、解锁弹层/自动恢复校验/管理员 API 调用/错误处理/确认/Escape/剪贴板失败提示保持原逻辑和文案语义；不将管理口令写入其它存储或日志；不绕过 admin API。
- **性能/交互不变**：拓扑图 `GRAPH_WIDTH`/viewBox/节点坐标计算、pointer 拖动偏移与重置、版本选中逻辑保持；不得因 CSS 改动破坏 SVG 点击/拖动/焦点。

## 3. 具体分层布局与视觉提升方案

### 3.1 统一页面骨架（两套视图共用）

1. **页面标题区（Page Header）**：在 `TopologyPage`/`IdentityPage` 顶部建立一致的标题区：
   - 左侧：`h1` 风格主标题“项目拓扑”，下一行模式副标题（身份模型：`项目身份 · {identity.contract}`；旧契约：`设备、Agent 与版本责任`）。
   - 右侧/次行：状态与摘要信息组：身份模型显示契约徽标、Agent 数量、活跃 Key 数量；旧契约显示设备/Agent/入口数量与就绪 chip（正常/待处理），只读或管理已解锁状态徽标；不放管理口令明文。
   - 标题区使用既有 `--page`/`--surface`/`--line`/`--ink*`/`--accent` 与 `--radius`/`--shadow-sm`，与版本管理页 `.page-workspace` 的首屏语言一致；不引入新的大色块或深色主题。
2. **管理/操作区**：旧契约的管理状态条提升为独立 toolbar（只读/已解锁 badge + 说明 + 主/次操作按钮）；身份模型把口令输入与说明做成清晰的“管理操作”分组卡片；操作区与主体间用间距和层级分隔，避免与数据卡片同权重。
3. **主体内容区**：身份视图 = 双 Agent 卡片网格；旧契约 = 两图卡片网格 + 详情折叠区 + （解锁后）名册/Key 管理块。所有区块使用统一 `section`/卡片头结构：标题（semantic heading 级别不跳跃）、简短说明/计数、右侧工具；卡片间距使用 16/20/24 层级。
4. **页脚/辅助提示**：保留拓扑拖动提示、只读管理说明、空态/错误/通知文案与位置语义，样式统一。

### 3.2 board@8 身份视图设计

- 顶部标题区：`项目身份` 信息与契约徽标/统计摘要；将原 `topo-head` 的 `h2` 调整到页面标题体系，Agent 卡片内标题统一为 `h3`（不跳级）。
- 管理操作分组：统一卡片/区块，label 与 input 用 `.field` 风格（或等价一致样式），输入框加 `id`/label 关联提示；说明“仅保存在本标签页 sessionStorage”；错误/通知紧邻口令区或卡片上方，统一 `.form-error`/inline alert 样式，保留 `role="alert"`/`role="status"`。
- Agent 卡片：宽屏两列、卡片内顶部角色色带或角色徽标（`开发 Agent`/`测试 Agent`）与名称作为第一层级，状态 chip（active 等）右对齐；`agent_id` 与 Key 标识使用 mono + `title` 完整展示（长值不撑破）；操作区按主次分组：`复制 Prompt` 次级、`复制 Key` 主要（无 Key 禁用）、`换发 Key` 警告/次级危险边界、`吊销 Key` 危险样式（无 Key 禁用）；仍保留原有 `disabled`、`requireToken`、确认/失败提示与刷新流程。
- 空/无 Key/错误/通知状态：显示统一占位与提示，不新增接口；窄屏 ≤900 单列，≤560 动作按钮换行/占满可用宽度且不溢出。

### 3.3 旧契约拓扑视图设计

- 顶部标题区 + 概览摘要（设备、Agent、入口数量；`readiness.problems` 显示为“待处理”chip/提示，不伪造正常状态）。
- 管理状态条：左状态 badge（只读/管理已解锁）+ 说明，右侧动作（进入管理/新建设备/创建 Agent/退出管理）；解锁前后视觉状态明确（accent tint + 文案 + 图标/徽标，不仅靠颜色）；保留原有按钮禁用（无可建设备时创建 Agent 禁用）、title 提示和全部 modal 逻辑。
- 两张图卡片：统一卡片头（标题 + 计数/说明 + 右侧版本 select 对齐）；移除/压平 `topology-panel` 与 `topo-card` 双重边框（保留图形内部容器必要的轻分隔）；SVG 画布使用统一浅色底、合理 padding/min-height；节点与边沿用既有语义配色（设备蓝/开发蓝/测试黄/双角色绿/版本黄 + ok/warn/danger/muted 描边与边色），统一半径/描边宽度/字体 scale；节点内长标题/副标题保持截断并通过 `<title>`/`aria-label` 提供全文；边标签保留主/副标签、背景描边避免压线；空白/警告提示统一。
- 版本卡片 facts：本版开发/本版验收/委派状态/修订以统一 `.facts` 布局呈现，问题提示使用警告样式；版本下拉保持排序/选择逻辑。
- 详情区：入口明细/隔离披露/收件演练回执三类 `<details>` 统一为同层三列卡片（≤900 单列），summary 带计数/图标/展开态样式，展开后列表统一间距/行高/状态 chip；空态保留“暂无…”文案且不坍塌。
- 管理块（解锁后）：Agent 名册与 API Key 两表使用统一表头/行高/边线/状态 chip/危险操作（删除/吊销）与 `.table-scroll` 横向滚动；长 Key/名称截断与 `title`；弹层表单统一 `.field`/`.form-actions` 样式，保留现有 `ModalShell`/Escape/复制提示/错误展示。窄屏表格横向滚动容器不撑破页面、操作按钮可点。

### 3.4 响应式与可访问性落点

- 断点沿用现有：`>900px` 两列/三列；`≤900px` `.init-grid`/`.detail-grid` 单列；`≤560px` 工具栏/按钮/表单重排；补充 `≤1200px` 间距收缩与 `≤560px` 顶部操作区换行规则。
- 拓扑图窄屏可读性：不改变 `topology.ts` 坐标/数据；通过 CSS 允许图容器在极窄宽度横向滚动（保持最小可读宽度）或使用可读的最小图形宽度，并保留 `sr-only` 文字列表作为键盘/窄屏/读屏等价路径；确保 SVG 的 `viewBox`/拖动坐标换算仍正确（`TopologyGraphView.scale()` 基于实际 bounding rect，CSS 宽度变化需回归验证）。
- 标题语义：`TopologyPage` 标题区使用 `h1`/`h2`，卡片标题 `h3` 不跳跃；身份/旧视图共享标题层级。确保 `IdentityPage`/`TopologyPage` 都只有一个页面主标题（页面内已有其它标题保持合理级别）。
- 键盘/焦点：所有按钮、select、input、summary、details、SVG 节点保持可聚焦，`:focus-visible` 统一 2px accent outline/drop-shadow；保留节点 `tabIndex=0`/`role="img"`/`aria-label`/`title`、`sr-only` 节点与连线列表；管理解锁状态/动作提供可读文案（不仅颜色）；modal `Escape` 与焦点行为不回归。
- 对比度：文字/背景组合（`--ink`/`--ink-2`/`--ink-3` on `--surface`/`--surface-2`/`--page`，accent/ok/warn/bad 文本与 tint）满足 WCAG AA（正常文本 ≥4.5:1、大字/图形 ≥3:1）；状态/角色/错误/危险操作同时有文本或形状/图标语义，不仅靠颜色；保留 `scripts/contrast_check.py` 结构色检查通过。

### 3.5 关键样式/组件命名建议（实现时落地，不改变业务）

- 可在 `frontend/src/components/` 新增纯展示组件（如页面标题/概览区块、状态 chip 包装）或直接复用现有组件；不新增数据请求。
- 样式集中在 `frontend/src/workspace.css`（topo 页面布局/卡片/工具栏/表格/响应式）与 `frontend/src/styles.css`（SVG 图形/节点/边/错误空态基础样式），复用既有 token；如需新增 token，遵循现有命名并同步对比度检查。
- 需要改动的前端源码文件（仅展示层）：`frontend/src/components/TopologyPage.tsx`、`IdentityPage.tsx`、`TopologyManagement.tsx`、`TopologyGraphView.tsx`、`frontend/src/workspace.css`、`frontend/src/styles.css`；可新增纯展示组件文件与对应前端测试文件。明确不改：`frontend/src/topology.ts`、`frontend/src/api.ts`、`frontend/src/types.ts`（如无必要）、`frontend/src/App.tsx`、`frontend/src/workspace.ts`、任何后端/技能/契约文件。

## 4. 必须保留的功能与交互清单（逐项核对）

### 4.1 `IdentityPage`

- 视图分派：`identity.identity_model` 为真走 `IdentityPage`，`?page=topology` 不变。
- 展示：项目契约、开发/测试 Agent 名称/角色/`agent_id`/状态/Key 标识或“未签发”。
- 管理口令：`type="password"`、`autoComplete="off"`、仅 sessionStorage 初始读取/保存；`requireToken` 空口令错误文案“需要先输入管理口令并解锁…”及 `role="alert"`。
- 动作：复制 Prompt（无需口令、不含 Key）、复制 Key（无有效 Key 禁用；调 `adminRevealKey` 并写剪贴板；失败错误）、换发 Key（调 `adminReissueIdentityKey`，通知并 `onRefresh`）、吊销 Key（无 Key 禁用，调 `adminRevokeKey`，通知并 `onRefresh`）；通知 `role="status"`/错误 `role="alert"`。

### 4.2 旧拓扑页 + `TopologyGraphView`

- `TopologyPage` 的 `currentVersionId` 默认选择、版本降序列表、`selectedVersion` facts（本版开发/本版验收/委派状态/修订/问题）与空版本文案。
- 设备↔Agent 与版本↔Agent 图的数据/节点/边/角色/状态色调/标签/空态/警告/提示来自 `topology.ts`，不改口径；`TopologyGraphView` 保留 `role="img"`/`aria-label`、节点 `tabIndex`/`role="img"`/`aria-label`/`<title>`、pointer 拖动本地偏移、拖动提示、重置布局按钮及 `disabled` 条件、`sr-only` 节点与连线文字列表、focus-visible。
- 详情：入口明细、隔离披露、收件演练回执三类 `<details>` 的计数/字段/空态文案与顺序；不折叠丢失数据。
- 状态：加载中“正在读取项目拓扑…”、读取失败“项目拓扑读取失败：{error}”、未初始化/无设备/无 Agent/无版本/无入口等既有空态文案。

### 4.3 `TopologyManagement`

- 管理解锁：只读/管理解锁状态、`进入管理` 解锁弹层、保存口令自动恢复校验（`adminListKeys`）、失效清理会话、`退出管理` 清理状态/密码/keys/revealed/弹层。
- 解锁动作：`新建设备`（名称/IP）、`创建 Agent`（名称/角色 dev|test/所属设备，无设备禁用）、创建后 `Agent 已创建` 弹层展示明文/复制 Key/复制 Prompt/关闭刷新；`吊销 Key`/`删除 Agent` 二次确认（`window.confirm`）与错误处理；`Escape` 关闭当前 modal/revealed；剪贴板失败/权限错误文案。
- 名册/表格字段：Agent 表全部列；API Key 表的 Agent/标签、Key 标识、状态、签发时间、复制/吊销、已吊销行样式与禁用；不新增/删除列或改变权限调用。

## 5. 回归、视觉证据与验证方式

### 5.1 自动化回归

- 既有测试必须全绿且不得删弱：`frontend/tests/init-topology.test.ts`、`topology-workspace.test.ts`、`ui-cleanup-136-138.test.ts`、`workspace.test.ts`、`remove-next-step-137.test.ts`、`kpi-format.test.ts`、`version-grouping.test.ts` 等；`npm test`、`npx tsc --noEmit`、`npm run build`。
- 新增前端回归（建议 `frontend/tests/topology-redesign-151.test.ts`）：静态/结构断言与纯展示逻辑测试：
  - 路由 `?page=topology`、`pageOrder` 末尾 `topology`、页签文案“项目拓扑”；
  - `IdentityPage` 保留关键文案/`type="password"`/`autoComplete="off"`/sessionStorage/`role="alert"`/`role="status"`/四类动作/`onRefresh`/禁用条件/`agent_id`/Key 展示；
  - `TopologyPage`/`TopologyManagement` 保留两图标题/版本选择/facts 标签/三类 details/空态/管理解锁、新建设备、创建 Agent、Escape、名册/Key 表头字段/admin API 调用；
  - `TopologyGraphView` 保留 `role="img"`、`aria-label`、`tabIndex`、`title`、`sr-only` 文字列表、拖动/重置/提示；
  - CSS 断点/单列/无 overflow/页面标题层级/token 使用/focus-visible/对比度检查（`python3 scripts/contrast_check.py` + 新增关键文本对比度断言）；
  - 反向断言不得修改 `topology.ts`/`App.tsx`/`workspace.ts`/`api.ts` 的数据接口与路由语义，不得出现无关新接口或删减功能。
- 现有后端全量、ruff、契约/漂移/规则/技能字段检查保持通过（本需求不改后端，用于确认无越界改动）。

### 5.2 可观测视觉验收证据（不写入源码，保存 release 证据目录）

- 启动真实前端（Vite 构建/开发服务）+ 临时后端/已有只读看板数据，使用桌面/窄屏视口截图：
  - 视口：1440×900、768×1024、390×844；
  - board@8 身份视图：默认/管理口令缺失错误/错误口令/复制后通知/无有效 Key/长名称+长 agent_id；
  - 旧契约拓扑视图：默认只读、管理解锁态、空项目（无设备/无 Agent/无版本）、长名称/多入口/多版本、加载/错误提示（可构造或 mock 只读响应）；
  - 每张截图保存到 `release/_ops-8090-tableflow2-v12320/visual-evidence/`（或测试临时目录并按约定归档），并记录浏览器/视口/步骤/时间/对应提交/源码指纹；截图不加入 Git 源码。
- 机器断言证据：DOM 语义（标题层级、label、role、aria-label、summary/details）、键盘 focus-visible 检查、布局（宽屏列数/≤900 单列/≤560 按钮换行/无横向溢出）、关键颜色对比度、既有功能交互（复制/失效口令/管理解锁/新建/吊销确认/Escape 等可由前端测试或真实页面交互验证）。
- 证据目录包含执行命令、测试输出摘要与截图清单；不得把截图写入 `frontend/src`/`frontend/tests`，不得伪造通过或改历史证据。

## 6. 验证

- 单测范围：既有前端全部测试 + 新增 `frontend/tests/topology-redesign-151.test.ts`；后端全量/静态检查用于边界确认。
- 验证命令：`cd frontend && npm test && npx tsc --noEmit && npm run build`；`python3 scripts/contrast_check.py`；`cd backend && .venv/bin/python -m pytest -q` 与静态脚本；视觉截图按 5.2 执行并归档证据。
- 实际结论：通过。
  - 前端：`npm test` **51 passed**；`npx tsc --noEmit` 通过；`npm run build` 通过；`python3 scripts/contrast_check.py` 全部达标。
  - 后端全量：**972 passed**；`ruff check .`、`check_contracts.py`、`check_contract_drift.py`、`check_skill_fields.py --strict`、`check_rules.py`、`build_rules_doc.py --check` 全部通过。
  - 视觉/布局证据：`release/_ops-8090-tableflow2-v12320/visual-evidence/` 归档 11 张真实浏览器截图（identity/legacy 1440/768/390、身份错误、旧拓扑解锁/空/错误/加载）、`manifest.json`（截图 SHA256、源码指纹、环境/命令/状态）与 `layout-checks.json`（各断点 `scrollWidth==innerWidth`、列数、无双层边框、图形滚动、焦点节点/文字列表/详情、主/危险色与 role 语义实测）；脚本在 `visual-evidence/scripts/`。
  - 新增实现文件：`frontend/src/components/TopologyHero.tsx`；修改：`IdentityPage.tsx`、`TopologyPage.tsx`、`TopologyManagement.tsx`、`TopologyGraphView.tsx`、`frontend/src/styles.css`、`frontend/src/workspace.css`；新增测试：`frontend/tests/topology-redesign-151.test.ts`。未修改 `topology.ts`、`App.tsx`、`workspace.ts`、`api.ts`、`types.ts` 或任何后端/技能/契约/测试用例与第二灯。

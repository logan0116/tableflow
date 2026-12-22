# 实现计划：身份模型读取状态区分与拓扑页告警

- **需求**：164-AR
- **规格**：`specs/164-identity-read-state-and-topology-alerts/spec.md`
- **基线修订**：首次

## 实现项

### US1 身份读取未完成或失败时不误判旧项目/未初始化（P0）

- 覆盖场景：164-US1-AS1、164-US1-AS2、164-US1-AS3、164-US1-AS4
- 实现要点：
  - 新增 `frontend/src/read-state.ts`：`parseProjectIdentity`/`parseProjectInit` 对 HTTP 成功但非 JSON/畸形/缺字段响应抛出明确中文格式错误；`resolveTopologyReadState` 统一建模五种互斥状态（`loading` / `error` / `identity` / `legacy` / `uninitialized`），身份模型 `identity_model=true` 优先，身份未知/失败时绝不根据旧 init `initialized=false`/readiness 判为旧契约或尚未初始化。
  - `frontend/src/api.ts`：`fetchProjectIdentity`/`fetchProjectInit` 使用上述解析校验，非 JSON 错误转换为“项目身份/拓扑响应格式异常，请重试”，503/500/超时/网络异常保留可定位原因。
  - `frontend/src/components/TopologyPage.tsx`：所有 hooks 在状态分支前调用（冷启动 loading→legacy 切换 hooks 顺序稳定）；新增 `identityError`/`onRetryIdentity`/`onRetryInit`：
    - 身份加载：仅显示 `data-topology-state="loading"`、`role="status"`、`aria-live="polite"`、`aria-busy="true"` 与“正在读取项目身份与拓扑…”；不显示旧拓扑入口/管理/旧告警。
    - 身份失败：仅显示 `data-topology-state="error"`、`role="alert"`、“项目身份读取失败：{原因}”与可访问重试按钮（`aria-label="重试读取项目身份"`）；不显示加载态/旧入口/未初始化告警。
    - 身份模型成功：直接展示 `IdentityPage`（主体/凭据/管理能力）；旧 init 未初始化/503/畸形/慢响应均不覆盖、不阻塞、不触发旧告警。
    - 旧契约身份确认后仍需等旧 init 成功：旧 init 加载显示旧拓扑加载态且无旧入口/告警；旧 init 失败显示“项目拓扑读取失败：{原因}”+重试按钮；成功后才展示旧入口/旧管理/真实 readiness 告警。
    - 已确认尚未初始化：仅身份确认非身份模型且旧 init 成功、`initialized=false` 且空设备/Agent/入口名册时展示 `data-topology-state="uninitialized"`、显式“已确认尚未初始化”徽标/提示与初始化引导；不显示为身份模型页。
  - `frontend/src/App.tsx`：新增独立 `identityRetry`/`initRetry` 计数器作为只读 `useRead` key 的一部分，重试只重新 GET 身份或旧拓扑，不触发初始化/写库；`TopologyPage` 增加 `identityError`/retry 回调；移除拓扑页独立的旧 init error 顶层告警，readiness 告警严格限定 `identity.data && !identity.data?.identity_model && !identity.loading && !identity.error && !init.loading && !init.error && init.data.readiness.problems.length>0`；首页旧 init 读取告警同样仅在已确认旧契约时展示。
- 验证方式：真实 Chrome（Playwright 异步路由控延迟/失败）验证冷启动慢身份（旧 init 快返未初始化）、503/500/网络 abort/非 JSON/缺字段/畸形 shape、键盘 Enter/Space 重试恢复、旧 init 失败不覆盖身份页；前端单测 `identity-read-state-164.test.ts` 覆盖解析器/五态/源码门禁；证据 `release/_ops-8090-tableflow2-v12333/browser/browser-verification.json` 与 `164-*-01-loading.png`/`02-identity.png`/`03-error.png`。

### US2 五种状态明确区分并仅在确认后展示对应页面与告警（P0）

- 覆盖场景：164-US2-AS1、164-US2-AS2、164-US2-AS3、164-US2-AS4
- 实现要点：
  - 五态文案/结构/可访问语义互斥：loading（role=status/aria-busy）、error（role=alert+重试）、identity（`IdentityPage`）、legacy（旧 `TopologyManagement`，`data-topology-state="legacy"`）、uninitialized（旧拓扑页空状态+“已确认尚未初始化”+引导+告警，`data-topology-state="uninitialized"`）。
  - `frontend/src/components/TopologyManagement.tsx` 增加可选 `state` 属性并写入根节点 `data-topology-state`；保留旧契约设备↔Agent、版本↔Agent、进入管理、只读视图、演练/隔离、版本责任与真实 readiness 告警行为；旧契约 board@5/6/7 与旧管理入口可用。
  - `frontend/src/workspace.css` 增加确认未初始化提示条 `.topology-state-banner`、重试按钮间距/长文本换行；不改变颜色语义与既有组件视觉。
  - 仅身份模型/确认旧契约/确认尚未初始化分别展示对应内容；未知/加载/失败状态绝不出现旧入口、旧管理操作或“项目尚未初始化/项目拓扑待处理”告警。
- 验证方式：真实浏览器驱动五态并对照断言互斥；已确认旧契约注入真实 readiness 问题（缺少默认责任/入口未联测）验证告警原文案；已确认未初始化空项目验证引导/徽标/告警；四视口截图与 DOM/几何断言；零业务写入/无自动初始化/迁移。

### US3 冷启动、慢响应、异常恢复、项目切换与旧契约告警回归（P1）

- 覆盖场景：164-US3-AS1、164-US3-AS2、164-US3-AS3、164-US3-AS4
- 实现要点：
  - `useRead` 按 `projectId/tick/retry` key 立即清空旧数据、忽略迟到响应；`TopologyPage` hooks 顺序稳定；项目切换立即进入新项目加载态并清除旧项目身份页/旧拓扑/错误/告警；旧项目迟到成功/失败不覆盖当前项目；URL/浏览器后退/刷新一致。
  - 同项目先失败后重试成功、先成功后刷新失败、重试/刷新乱序仅最新结果生效；加载/失败期间全局导航与业务表独立读取不被阻塞；重试按钮键盘 Tab/Enter/Space 可操作且焦点可见；状态不只靠颜色；无未捕获 Promise/控制台异常。
  - 边界：identity 非 JSON/畸形/缺字段/503/500/网络异常/超时安全失败；旧 init 异常/畸形安全失败可重试；项目 404/空项目列表沿用既有 EmptyState 优雅提示；深链/后退初入不闪现旧入口/告警；零自动初始化/onboard/迁移/业务写入，证据脱敏无凭据。
- 验证方式：真实浏览器 `verify_164.py` 覆盖延迟/失败/乱序/切换/后退/404/空列表/键盘/四视口截图；前端 `tsc --noEmit`、`npm test -- --run`（77 passed，新增 164 测试与既有 147/151/165/166/167/168 等回归）、`npm run build`、`scripts/contrast_check.py`；后端全量与定向、静态 6 项通过；未改后端接口/契约/规则/技能，未动 v1.23.33 用例/清单/v1.23.37 spec/用例/灯位。

## 验证

- 单测范围：`frontend/tests/identity-read-state-164.test.ts`，既有身份/拓扑/旧契约/响应式/工作台前端测试
- 验证命令：`cd frontend && npx tsc --noEmit && npm test -- --run && npm run build`；`python3 scripts/contrast_check.py`；`cd backend && .venv/bin/python -m pytest -q`
- 结论：通过（详见 `release/_ops-8090-tableflow2-v12333/verify-summary.md`）

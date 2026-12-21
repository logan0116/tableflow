# 任务清单：项目拓扑页面视觉与信息呈现重新设计

- **需求**：`151-AR`
- **规格**：`specs/151-topology-redesign/spec.md`
- **计划**：`specs/151-topology-redesign/plan.md`
- **生成时间**：2026-12-21
- **状态**：已完成（仅前端展示层/CSS/新增测试；保留全部既有功能、接口、权限、路由与数据口径）

- [x] T001 建立两套视图共用的页面标题区/概览/状态徽标骨架：身份视图显示契约/Agent/活跃 Key 摘要，旧拓扑显示设备/Agent/入口/就绪摘要；保持 `?page=topology`、视图分派、`App.tsx` 取数与最右「项目拓扑」页签不变（覆盖场景：151-US1-AS1、151-US2-AS1）｜证据：frontend/src/components/TopologyHero.tsx、IdentityPage.tsx、TopologyPage.tsx、frontend/tests/topology-redesign-151.test.ts（路由/页签/视图分派与不新增 fetch/API）
- [x] T002 重设计 board@8 身份视图：管理口令分组与 label/input 样式、双 Agent 角色色带/状态/次级 mono 标识、复制 Prompt/Key/换发/吊销主次与危险操作、错误 `role="alert"`/通知 `role="status"`、禁用/口令校验/onRefresh/sessionStorage 语义完整保留（覆盖场景：151-US1-AS1、151-US1-AS2）｜证据：IdentityPage.tsx、workspace.css、frontend/tests/topology-redesign-151.test.ts、visual-evidence/identity-*.png、identity-error-1440.png
- [x] T003 重设计旧契约拓扑图卡片与图形样式：统一卡片头/消除双层边框/图形边距与节点边标签可读性，保留两图数据模型/版本筛选/facts/空态/节点焦点/title/aria-label/本地拖动/重置布局/`sr-only` 文字列表与无业务写入（覆盖场景：151-US2-AS1、151-US2-AS2）｜证据：TopologyPage.tsx、TopologyGraphView.tsx、styles.css、workspace.css、frontend/tests/topology-redesign-151.test.ts、visual-evidence/legacy-readonly-*.png、layout-checks.json（panelBorderTop=0px）
- [x] T004 重设计旧契约详情与管理区：入口明细/隔离披露/收件演练回执详情卡、管理只读/解锁状态条、Agent 名册与 API Key 表格/危险操作/弹层表单、新建设备/创建 Agent/解锁/复制/吊销/删除/确认/Escape/admin API 与权限策略全部保留并视觉统一（覆盖场景：151-US2-AS3）｜证据：TopologyPage.tsx、TopologyManagement.tsx、workspace.css、frontend/tests/topology-redesign-151.test.ts、visual-evidence/legacy-unlocked-1440.png
- [x] T005 完成响应式断点与长文本/加载/错误/空态适配：>900 双列/三列、≤900 单列、≤560 工具栏按钮换行与表格不溢出、拓扑图窄屏可读（保持 `topology.ts` 坐标/数据口径与 `scale()` 拖动正确），长名称/agent_id/Key 截断保留完整 title/aria-label（覆盖场景：151-US1-AS3、151-US2-AS1、151-US2-AS3）｜证据：workspace.css 断点规则、frontend/tests/topology-redesign-151.test.ts、layout-checks.json（1440/768/390 scrollWidth==innerWidth）、visual-evidence/legacy-empty/error/loading-1440.png
- [x] T006 完成可访问性与对比度：标题层级 h1/h2/h3、键盘可达与 focus-visible、label 关联、alert/status 语义、管理锁可感知、状态/角色/危险不仅靠颜色、关键文本/图形满足 WCAG AA，保留 `scripts/contrast_check.py` 通过（覆盖场景：151-US3-AS1）｜证据：TopologyHero/IdentityPage/TopologyPage/TopologyManagement/TopologyGraphView 语义与 ARIA、frontend/tests/topology-redesign-151.test.ts 对比度≥4.5 断言、scripts/contrast_check.py 全部达标
- [x] T007 补齐新增前端回归（`frontend/tests/topology-redesign-151.test.ts` 覆盖路由/页签/全部保留功能/结构/响应式/无障碍/对比度/边界不变）并保证既有 init-topology/topology-workspace/ui-cleanup-136-138/workspace/137/077/078 等测试不删弱、`npm test`/`tsc --noEmit`/`npm run build` 通过（覆盖场景：151-US3-AS1、151-US3-AS2）｜证据：npm test 51 passed；npx tsc --noEmit 通过；npm run build 通过；既有测试全部保持通过
- [x] T008 执行真实前端桌面/窄屏截图与机器断言证据归档（1440×900、768×1024、390×844；身份视图与旧拓扑只读/管理解锁/错误/空态/长文本等），记录命令/环境/源码指纹且截图不入源码；确认未改后端/接口/权限/业务逻辑/数据与 `topology.ts` 口径，运行后端全量/ruff/契约/漂移/规则/技能字段检查（覆盖场景：151-US3-AS1、151-US3-AS2、151-US1-AS3、151-US2-AS2）｜证据：release/_ops-8090-tableflow2-v12320/visual-evidence/manifest.json、layout-checks.json、11 张截图与 scripts/；后端全量 972 passed；ruff/契约/漂移/规则/技能字段检查通过；未改 topology.ts/App.tsx/workspace.ts/api.ts/后端/技能/契约

# 实现计划：六节点责任主体展示与现行规则一致（身份模型与旧契约兼容）

- **需求**：168-AR
- **规格**：`specs/168-stage-responsibility-display/spec.md`
- **基线修订**：首次

## 实现项

### US1 身份模型项目各界面六节点责任展示与实际分工一致（P0）

- 覆盖场景：168-US1-AS1、168-US1-AS2、168-US1-AS3、168-US1-AS4
- 实现要点：
  - 新增 `frontend/src/responsibility.ts`：集中定义 `board@8/protocol@5` 责任口径“开发 Agent 负责①版本需求设计、③开发、④开发验收；测试 Agent 负责②测试设计、⑤测试、⑥测试验收”，`stageOwner` 对身份模型返回非连续成员 `[dev,test,dev,dev,test,test]`，旧契约保留 `[dev×4,test×2]`；`identityStageGroups` 输出开发①③④/测试②⑤⑥分组；`stageOwnerFallback` 身份模型缺失显示“未指派”，不虚构 A/B。
  - `frontend/src/components/VersionProgress.tsx`：`VersionLights` 身份模型 aria/title 带阶段序号与责任角色；`StageRail` 新增 `identityModel/contract/identityAgents`，身份模型使用真实 identity Agent 名称（开发甲/测试乙/自定义名称），非连续分组 `.rail-group.dev`（①③④）与 `.rail-group.test`（②⑤⑥），每阶段显示序号、名称、责任主体、状态、aria-label 与 data-owner，并显示责任说明与①→⑥阶段顺序；旧契约分支原样保留“开发/验收 · 1–4 灯/5–6 灯”。
  - `frontend/src/components/VersionManagement.tsx`：表尾按当前绑定分别显示身份模型责任口径（无版本时不展示，避免误称）或旧契约兼容说明；`VersionLights` 传入身份上下文；`VersionModal.tsx` 传入 `identityModel/contract/identityAgents`，身份模型使用“封版时测试 Agent”/“测试验收记录”文案，旧契约保留原词；`App.tsx` 传递 identity agents 与 `identityLoading`。
  - `frontend/src/components/IdentityPage.tsx`：身份页展示“六节点责任”区块，使用真实 Agent 卡片名称；`frontend/src/components/TopologyPage.tsx` 身份读取中显示加载态避免瞬态旧拓扑/错误请求。
  - `frontend/src/topology.ts`：`buildVersionTopology` 支持身份上下文，身份模型版本↔Agent 连线标签为“开发 Agent · ①③④”“测试 Agent · ②⑤⑥”、节点/说明使用实际 Agent 名称与责任口径；旧契约默认调用保持“开发 1–4”“验收 5–6”。`InitView.tsx` 读取 identity 并合并真实 Agent 到拓扑，身份模型显示责任说明/测试 Agent 文案，旧契约不变。
  - `frontend/src/workspace.css`：身份模型阶段栏 3/3 对称网格与窄屏自适应换行、步骤序号/责任主体/阶段顺序说明、责任说明卡片样式；长名称 `overflow-wrap:anywhere` 不裁切/不重叠/不产生横向溢出。
- 验证方式：真实 Chrome 1440/1280/390/768 对身份模型项目 `idproj`/长名称 `idlong`/空版本 `idempty` 检查版本首页、版本详情阶段栏、身份页帮助、真实名称/未指派回退/aria/几何无溢出/不重叠；证据 `release/_ops-8090-tableflow2-v12335/browser/browser-verification.json`、`migration-verification.json` 与 `168-*.png`。

### US2 旧契约项目保留必要兼容且按当前绑定切换展示（P0）

- 覆盖场景：168-US2-AS1、168-US2-AS2、168-US2-AS3、168-US2-AS4
- 实现要点：
  - 所有身份判定只依据当前项目 `/identity` 的 `identity_model`/`contract`（`board@8` 前缀），不新增后端接口/字段/缓存/第二数据源；旧契约 `board@5/6/7` 保持原阶段分组、表尾、模态文案与拓扑标签，不强制套用①③④/②⑤⑥，不静默迁移。
  - `App` 基于 `useRead` 的键按项目即时切换并传 `identityLoading`，`TopologyPage` 加载中不渲染旧管理页；混合项目切换、刷新、直达 URL 均按当前绑定重新读取；显式迁移完成后 `/identity` 绑定更新，界面按 board@8 展示新责任，迁移历史/旧数据保留由既有后端流程保证（前端不写迁移/不补字段）。
  - 旧契约/历史缺字段继续按旧字段/unknown 优雅展示，不崩溃、不伪造责任/通过；空版本/未初始化状态不误称角色负责不存在阶段。
- 验证方式：真实浏览器 `legacy5/6/7` 版本首页/详情/旧拓扑页保留旧文案与旧分组；混合项目 `idproj↔legacy5` 切换/刷新/直达 URL 无串用/错误请求；`migrate5` 显式迁移前旧展示→迁移后新展示且 project_migrations 记录保留；证据 `browser-verification.json`（legacy_views/mixed_switch/empty）与 `migration-verification.json`、`168-legacy-*.png`、`168-migration-*.png`。

### US3 桌面/窄屏展示、可读性、可访问性与回归验证（P1）

- 覆盖场景：168-US3-AS1、168-US3-AS2、168-US3-AS3、168-US3-AS4
- 实现要点：
  - 阶段栏/详情/首页/身份帮助在四视口完整可读；责任分组/步骤/长名称换行/窄屏滚动不隐藏关键责任与状态；阶段语义分组/aria-label/序号/状态同时以文本+图形+aria表达，不只靠颜色/位置，角色/状态对比度符合既有要求。
  - 展示调整不改六节点名称/顺序/状态/灯位/计算/门禁/权限/测试责任/后端接口/契约/规则/业务数据；不改旧契约兼容行为与既有身份/进度/拓扑/复制/旧契约交互。
- 验证方式：四视口真实浏览器 DOM/几何/可访问与截图断言；前端 tsc/73 tests/build、`scripts/contrast_check.py`、后端定向/全量、静态 6 项全部通过；未改 v1.23.35 用例/第二灯清单、未动其他版本、未发布部署；证据日志见 `release/_ops-8090-tableflow2-v12335/`。

## 验证

- 单测范围：`frontend/tests/copy-feedback-responsibility-167-168.test.ts`、既有 `identity-topology-copy.test.ts`/`init-topology.test.ts`/`version-display-162-163.test.ts`/`topology-redesign-151.test.ts`/`topology-workspace.test.ts`
- 验证命令：`cd frontend && npx tsc --noEmit && npm test -- --run && npm run build`；`python3 scripts/contrast_check.py`；`cd backend && .venv/bin/python -m pytest -q`
- 结论：通过（详见 `release/_ops-8090-tableflow2-v12335/fix-verify-summary.md`）

## 修复补充（v1.23.37，BUG-v1.23.35-01 / BUG-v1.23.35-02）

- **修复版本**：`v1.23.37`；关联缺陷：`BUG-v1.23.35-01`、`BUG-v1.23.35-02`。
- **BUG-v1.23.35-01（表尾责任说明与应用范围副说明对比度）**：`frontend/src/workspace.css` 将 `.table-foot` 正文颜色从 `var(--ink-3)`（`#858a92`，对 `--surface-2 #faf9f6` 为 3.30:1）调整为 `var(--ink-2)`（`#50555d`，对 `#faf9f6` 为 7.13:1、对 `#ffffff` 为 7.50:1），追加 `overflow-wrap:anywhere` 与 `span { min-width: 0 }` 防长名称/窄屏溢出；不改变文案、字号、布局语义、分组、阶段数据与 aria。
- **BUG-v1.23.35-02（无版本旧契约表尾误称责任）**：`frontend/src/components/VersionManagement.tsx` 表尾责任说明改为 `rows.length > 0 ? ... : null` 统一门禁，身份模型与旧契约在空版本/无版本时均只保留“范围：…”副说明与既有空态“当前范围内没有版本”；有版本时旧契约 board@5/6/7 保留“六节点状态取自版本表：开发 1–4 灯，验收 5–6 灯。”，身份模型保留“六节点责任：开发 Agent 负责①③④/测试 Agent 负责②⑤⑥”原文案；不改六节点数据/规则/权限/接口/契约，不静默迁移/补写，零写入。
- **验证方式**：新增 `frontend/tests/v12337-footer-fixes.test.ts` 覆盖 token 对比度计算/空版本门禁/兼容文案；真实 Chrome 四视口（1440/1280/768/390）`browser/verify_footer.py` 对 `idproj/idempty/idlong/legacy5/6/7/leg5empty/6empty/7empty` 独立计算 `.table-foot` 与每个 span 的 computed color/background 对比度 ≥4.5:1、验证空版本无任何责任声称、有版本兼容/新口径保留、键盘 Enter 打开详情/Escape 关闭/aria 不回归、无溢出/异常/写请求，证据 `release/_ops-8090-tableflow2-v12337/browser/browser-verification.json` 与四视口截图；前端 tsc/79 tests/build、`scripts/contrast_check.py`、后端全量/定向、静态 6 项全部通过。

# 实现计划：已发布版本后续关闭的历史发布事实与当前状态区分

- **需求**：163-AR
- **规格**：`specs/163-released-version-close-history/spec.md`
- **基线修订**：首次

## 实现项

### US1 发布后因缺陷转 dropped 仍准确显示历史正式发布与当前关闭（P0）

- 覆盖场景：163-US1-AS1、163-US1-AS2、163-US1-AS3、163-US1-AS4
- 实现要点：
  - 新增 `frontend/src/release-history.ts` 展示事实模型：依据既有版本 `发布状态`/`发布时间`、既有交付记录 `status`（sealed/released）与既有 `workspace.deliveries`/`deployments` 只读数据，分别计算当前发布状态（计划中/已发布/已终止）、历史正式发布事实（已正式发布/曾正式发布/从未正式发布/未核实）、交付记录状态（无交付记录/已封版 · 未发布/已发布（交付记录已发布）/未核实）与当前部署状态；不新增字段/接口/第二数据源/历史回填。
  - 已正式发布且交付记录仍 `released` 的版本后续 `dropped` 时，当前状态显示“已终止”，历史正式发布显示“曾正式发布”，交付记录显示“已发布（交付记录已发布）”；不得出现“已封版 · 未发布”或掩盖历史正式发布的文案；`planned` 直接转 `dropped` 无交付显示当前已终止+无交付/未封版未交付+历史从未正式发布；已封版后转 `dropped`（交付 sealed）显示当前已终止+交付已封版未发布+历史从未正式发布，区分封版与正式发布。
  - `frontend/src/components/VersionManagement.tsx` 列表行发布/交付区与现场行分别展示当前发布状态、历史正式发布、交付记录、当前部署，列表/现场行/详情统一来源；`frontend/src/components/VersionModal.tsx` 版本事实/封版来源/交付记录/现场展示同四维事实与交付记录状态，保持历史字段与关闭理由/时间（如界面展示）可读。
- 验证方式：`version-display-162-163.test.ts` 状态矩阵单测；真实浏览器四视口列表/现场行/详情截图与 DOM 断言；查看前后临时库数据/写代次零变化。

### US2 当前发布状态、历史正式发布事实、交付记录状态与当前部署状态分别准确呈现（P0）

- 覆盖场景：163-US2-AS1、163-US2-AS2、163-US2-AS3、163-US2-AS4
- 实现要点：
  - 当前 `released`+交付 `released`：当前已发布、历史已正式发布、交付记录已发布；`planned`+交付 `sealed`：当前计划中、历史从未正式发布、交付已封版 · 未发布（尚未正式发布）；无交付记录（现代/旧契约缺字段）明确显示无/未核实，不猜测曾发布或未发布；无交付但当前 `released` 兼容标注无交付记录（未核实），不显示未发布。
  - 当前部署按既有部署回执独立计算（`deployed`/`rolled_back` latest per target，忽略 risk/followup）， `deploymentSummary` 多目标分别展示实际部署/回退/未核实；`versionReleaseFacts` 行为不因部署其他版本/回退/无回执改变历史发布与交付已发布事实；旧契约通过 App 传入 `identityModel`/`contract` 使用兼容口径，缺字段以未核实/缺少记录标注、不补写/改绑。
- 验证方式：单测覆盖 status/delivery/deployment 矩阵；真实浏览器夹具覆盖当前 released、released→dropped、planned→sealed、planned→dropped、sealed→dropped、无交付、部署多目标/回退/风险未核实。

### US3 其他关闭/封版/无交付组合、屏幕尺寸与既有发布/交付语义保留（P1）

- 覆盖场景：163-US3-AS1、163-US3-AS2、163-US3-AS3、163-US3-AS4
- 实现要点：
  - 保留既有发布/关闭/缺陷处置/交付/部署后端逻辑、字段、事件与历史数据不改写；前端仅使用既有字段/回执；版本列表既有列、筛选、最新标记、现场行、详情交互、六灯/范围/发现/用例进度/负责人/变更说明保持。
  - 1440/1280/768/390 真实浏览器验证四维关键文字直接可见、可分行/堆叠、不依赖 hover、无裁切/遮挡/横向溢出；四维分组带可访问名称/语义，正文对比度 ≥4.5:1、不只靠颜色；证据与截图脱敏保存 `release/_ops-8090-tableflow2-v12332/`。
  - 前端 `tsc --noEmit`、`npm test -- --run`、`npm run build`、对比度检查及后端相关发布/交付/关闭/缺陷处置/版本列表回归通过，既有断言不删弱，不发布部署。
- 验证方式：真实浏览器脚本/截图/JSON、前端测试/构建/对比度、后端相关定向与全量回归。

## 验证

- 单测范围：`frontend/tests/version-display-162-163.test.ts`、既有前端/后端回归
- 验证命令：`cd frontend && npx tsc --noEmit && npm test -- --run && npm run build`；`cd backend && .venv/bin/python -m pytest -q`
- 结论：通过（详见 `release/_ops-8090-tableflow2-v12332/verify-summary.md`）

# 缺陷修复计划：BUG-v1.23.39-05

- **规格**：`specs/BUG-v1.23.39-05-version-management-kpi-strip/spec.md`
- **根因**：`KpiStrip` 未挂载；组件自行 fetch 且无重试/响应形状校验；样式用
  `white-space: nowrap; text-overflow: ellipsis` 截断长版本号/标签；App 已有 overview
  `useRead` 状态可作为唯一数据源。
- **修复**：
  - `frontend/src/components/KpiStrip.tsx` 改为受控展示组件（`overview/loading/error/onRetry`），
    明确 loading(`role=status`,`aria-busy`)/error(`role=alert`+重试按钮)/ready/空态；
    计数按钮保留 `data-kpi-key`/`aria-label`/桶明细，项目切换重置选中桶。
  - `frontend/src/components/VersionManagement.tsx` 在页签下、`.card.page-card`（筛选+列表）之前
    挂载 `<KpiStrip .../>`；`frontend/src/App.tsx` 传入既有 `overview.data/loading/error` 与
    `setTick` 重试，不新增数据源/后端字段。
  - `frontend/src/api.ts` + `frontend/src/overview-parse.ts`：在既有 overview/bucket 响应边界
    校验对象/必填字段/计数非负整数/版本字段 nullable string，非 JSON/网络失败转换为可定位中文错误；
  - `frontend/src/components/KpiBucketModal.tsx`：桶明细加载/失败提示与重试；
  - `frontend/src/styles.css`：`.kpi-strip` 两排四项网格、390 仍两列、标签/数值允许换行、
    无省略截断，增加 loading/error/retry/focus-visible 样式；`workspace.css` 修复列表静默/
    六灯状态文本对比度。
- **不改动**：后端接口/字段/统计口径（069 测试保持）、既有 `kpi-format.ts` 口径、技能/契约。
- **验证**：新增 `frontend/tests/version-bugs-041.test.ts` 覆盖解析/错误/结构/布局/CSS；
  真实 Chrome 四视口及故障注入证据 `release/_ops-8090-tableflow2-v12341/browser/ui-verification.json`
  与 `v12341-kpi-*.png`、`v12341-kpi-error/loading/empty`、`v12341-bucket-1440.png`、`v12341-legacy-*.png`。

# 缺陷修复计划：BUG-v1.23.39-03

- **规格**：`specs/BUG-v1.23.39-03-version-list-release-column/spec.md`
- **根因**：`VersionManagement.tsx` 发布列把 `versionReleaseFacts` 与全局 `deploymentSummary`
  固定渲染成三行占位；列表没有“仅真实事实摘要/无事实不展示”的展示模型。
- **修复**：
  - `frontend/src/release-history.ts` 新增并导出 `releaseListSummary(facts, deployments, versionId?)`：
    仅收集真实 `historical.state === "released"`、`delivery.state in {released,sealed,other}`、
    且 `versionId` 归属匹配的 `deployed/rolled_back` 部署事实；无真实事实返回 `null`。
  - `frontend/src/components/VersionManagement.tsx` 删除固定三行占位 DOM，按每行
    `releaseListSummary(releaseFacts, allDeployments, row.id)` 条件渲染 `.release-summary`；
    保留发布状态徽标、发布条件、行级 aria-label 与详情弹窗“版本事实”区。
  - `frontend/src/workspace.css` 以 `.release-summary` 替换旧三行样式，保留换行与对比度。
- **不改动**：后端 interface/字段/契约、`VersionModal` 事实区结构/口径、069 概览接口。
- **验证**：`frontend/tests/version-bugs-041.test.ts` + 既有 `version-display-162-163` 等回归；
  真实 Chrome 四视口证据见 `release/_ops-8090-tableflow2-v12341/browser/ui-verification.json`
  与 `v12341-list-*.png`、`v12341-legacy-detail-*.png`。

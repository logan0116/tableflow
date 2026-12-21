# 实现计划：移除界面“下一步”提示引导

- **需求**：137-AR
- **规格**：`specs/137-remove-next-step-guidance/spec.md`
- **基线修订**：首次

## 实现项

### US1 移除首页版本管理顶部的“下一步”提示条（P1）

- 覆盖场景：137-US1-AS1、137-US1-AS2、137-US1-AS3
- 实现要点：`frontend/src/App.tsx` 移除 `VersionNextBar` 导入及首页顶部条件渲染块（含 `onOpenTopology` 旧传参），不保留 `.next-bar` 容器或空白占位；保留版本列表/筛选、打开版本详情、刷新、项目切换、页签切换等既有入口与无版本/加载/错误状态展示；`frontend/src/components/VersionManagement.tsx` 移除 `VersionNextBar` 组件定义及仅供其使用的导入与 `stamp` 辅助函数。
- 影响面：`frontend/src/App.tsx`、`frontend/src/components/VersionManagement.tsx`。
- 验证方式：`frontend/tests/remove-next-step-137.test.ts`、前端测试与构建、页面交互回归。

### US2 移除版本详情弹窗“下一步”面板并保留 actionFor/其他能力（P1）

- 覆盖场景：137-US2-AS1、137-US2-AS2、137-US2-AS3
- 实现要点：`frontend/src/components/VersionModal.tsx` 移除 `.next-panel` 区块（标签、建议标题/原因/回执）及仅供其使用的 `actionFor`/`nameAgents`/`workEventLabels`/`hint`/`receipt` 引用，弹窗直接从「六节点进度」开始；保留 `actionFor` 实现/导出及 `frontend/tests/workspace.test.ts` 既有断言、六节点进度、范围与验收、交付与验收、工作记录、关联查看、原始记录、关闭（×/ESC/遮罩）交互；`frontend/src/workspace.css` 清理 `.next-bar`/`.next-panel`/`.next-label`/`.next-title`/`.next-reason`/`.next-receipt`/`.next-side`/`.next-body`/`.next-ver` 及相关响应式规则，保留其他在用样式（136/138 页签与品牌区样式、其他只读提示等）；不改后端接口/权限/数据。
- 影响面：`frontend/src/components/VersionModal.tsx`、`frontend/src/workspace.css`、`frontend/tests/remove-next-step-137.test.ts`。
- 验证方式：`frontend/tests/remove-next-step-137.test.ts`、`frontend/tests/workspace.test.ts`、`cd frontend && npm test && npm run build`、后端全量与静态/契约检查。

## 验证

- 单测范围：`frontend/tests/remove-next-step-137.test.ts`
- 验证命令：`cd frontend && npm test && npm run build`
- 结论：通过

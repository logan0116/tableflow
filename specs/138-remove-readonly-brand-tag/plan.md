# 实现计划：移除左上角品牌区“业务只读”标签

- **需求**：138-AR
- **规格**：`specs/138-remove-readonly-brand-tag/spec.md`
- **基线修订**：首次

## 实现项

### US1 删除品牌区“业务只读”标签并保留顶部控件（P1）

- 覆盖场景：138-US1-AS1、138-US1-AS2、138-US1-AS3
- 实现要点：从 `frontend/src/App.tsx` 的 `.brand` 品牌区移除 `<span className="readonly-tag">业务只读</span>`；保留 logo SVG、`TableFlow` 文字、项目名 `.top-project`、项目切换 `.top-project-select`、刷新按钮 `.top-actions` 及顶栏其余结构与交互；清理 `frontend/src/workspace.css` 中 `.readonly-tag` 规则及 `@media (max-width: 820px)` 中的 `.readonly-tag` 选择器引用，保留 `.seg-label`、`.top-rule` 等其他样式。
- 影响面：`frontend/src/App.tsx`、`frontend/src/workspace.css`、`frontend/tests/ui-cleanup-136-138.test.ts`。
- 验证方式：`frontend/tests/ui-cleanup-136-138.test.ts`、前端测试与构建。

### US2 只读权限与其他只读说明不受影响（P1）

- 覆盖场景：138-US2-AS1、138-US2-AS2、138-US2-AS3
- 实现要点：不改后端鉴权/接口/数据/看板/权限/技能，保持人侧只读语义与其他位置只读说明（`App.tsx` 的「只读 · 字段由 Agent 定义」、`VersionManagement.tsx` 的「只读 · 原表增强」）；不触碰 136-AR/137-AR 范围；新增源码级回归断言确保无 `.readonly-tag`/「业务只读」残留且品牌与顶部控件、其他只读提示仍在。
- 影响面：`frontend/src/App.tsx`、`frontend/src/workspace.css`、`frontend/tests/ui-cleanup-136-138.test.ts`。
- 验证方式：`cd frontend && npm test && npm run build`、后端全量 `backend/.venv/bin/python -m pytest -q`、静态/契约检查。

## 验证

- 单测范围：`frontend/tests/ui-cleanup-136-138.test.ts`
- 验证命令：`cd frontend && npm test && npm run build`
- 结论：通过

## v1.23.11 修复项（BUG-v1.23.10-02）

- 覆盖缺陷：`BUG-v1.23.10-02`（138-AR-C01：旧 `styles.css` 的 `.brand` 纵向 flex/margin/padding/border 仍生效，品牌区溢出 52px 顶栏、logo 顶部被裁切）。
- 实现要点：`frontend/src/workspace.css` 的 `.brand` 明确重置 `flex-direction: row`、`align-items: center`、`margin: 0`、`padding: 0`、`border-bottom: 0`，保留 `gap: 8px`、logo 尺寸与 `TableFlow` 字体，设置 `white-space: nowrap; flex: none`；不改后端/权限/接口/数据/其他只读提示与顶部控件行为。
- 验证方式：新增 CSS 回归断言；`cd frontend && npm test && npm run build`；后端全量、静态/契约检查。

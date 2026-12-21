# 实现计划：项目拓扑页签移至最右侧

- **需求**：136-AR
- **规格**：`specs/136-topology-tab-right/spec.md`
- **基线修订**：首次

## 实现项

### US1 项目拓扑页签移到最右侧且功能不变（P1）

- 覆盖场景：136-US1-AS1、136-US1-AS2、136-US1-AS3
- 实现要点：调整 `frontend/src/workspace.ts` 中 `pages` 的键顺序，使 `pageOrder` 产出 `home → specs → deps → bugs → cases → topology`，即顶部页签显示顺序为 版本管理、独立规格需求、依赖变更需求、缺陷、测试用例、项目拓扑；保留 `pages.topology` 标签、路由键 `topology`、`parseRoute/routeQuery`、默认页回退、页面内容、选中态与「查看项目拓扑」等既有跳转入口不变。
- 影响面：`frontend/src/workspace.ts`、`frontend/src/App.tsx`（渲染按 `pageOrder`，无需改动）。
- 验证方式：`frontend/tests/ui-cleanup-136-138.test.ts`、`frontend/tests/workspace.test.ts`、前端测试与构建。

### US2 仅调整展示顺序且守住前端边界（P1）

- 覆盖场景：136-US2-AS1、136-US2-AS2、136-US2-AS3
- 实现要点：仅调整页签顺序，不改后端接口、看板数据、数据库、权限校验、技能或其他页面内容；不触碰 `137-AR`/`138-AR` 的范围；新增页签顺序、路由键与直达 URL/默认回退回归断言，覆盖窄屏页签栏沿用既有横向滚动样式；既有前端测试保持通过。
- 影响面：`frontend/src/workspace.ts`、`frontend/tests/ui-cleanup-136-138.test.ts`。
- 验证方式：`cd frontend && npm test && npm run build`、后端全量 `backend/.venv/bin/python -m pytest -q`、静态/契约检查。

## 验证

- 单测范围：`frontend/tests/ui-cleanup-136-138.test.ts`
- 验证命令：`cd frontend && npm test && npm run build`
- 结论：通过

## v1.23.11 修复项（BUG-v1.23.10-01）

- 覆盖缺陷：`BUG-v1.23.10-01`（136-AR-C06：420px 窄屏页签栏继承旧 `styles.css` 的 `flex-wrap: wrap` 换行、不可横向滚动、项目拓扑不在最右端）。
- 实现要点：`frontend/src/workspace.css` 的 `.tabs` 明确 `flex-wrap: nowrap`、保留 `overflow-x: auto` 与隐藏滚动条，`.tab` 设置 `flex: 0 0 auto` 与 `white-space: nowrap`，确保各宽度下六页签单行、可横向滚动、项目拓扑位于最右端且不挤压页面；不改变路由/选中态/页面内容与桌面页签布局。
- 验证方式：新增 CSS 回归断言；`cd frontend && npm test && npm run build`；后端全量、静态/契约检查。

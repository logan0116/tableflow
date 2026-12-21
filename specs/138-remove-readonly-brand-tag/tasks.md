# 任务清单：移除左上角品牌区“业务只读”标签

- **需求**：138-AR
- **规格**：`specs/138-remove-readonly-brand-tag/spec.md`
- **计划**：`specs/138-remove-readonly-brand-tag/plan.md`

- [x] T001 删除 App.tsx 品牌区「业务只读」标签，保留 logo、TableFlow 文字、项目名、项目切换与刷新等顶部控件（覆盖场景：138-US1-AS1、138-US1-AS2、138-US1-AS3）｜证据：frontend/src/App.tsx、frontend/tests/ui-cleanup-136-138.test.ts
- [x] T002 清理 workspace.css 中无用 .readonly-tag 规则及媒体查询选择器引用，保留其他在用样式与其他位置只读提示（覆盖场景：138-US1-AS2、138-US2-AS1、138-US2-AS2）｜证据：frontend/src/workspace.css、frontend/src/components/VersionManagement.tsx、frontend/tests/ui-cleanup-136-138.test.ts
- [x] T003 补充源码级回归断言并完成前端测试/构建、后端全量、静态契约检查（覆盖场景：138-US1-AS1、138-US2-AS3）｜证据：frontend/tests/ui-cleanup-136-138.test.ts（2 passed，前端共 38 passed）；cd frontend && npm test && npm run build 通过；backend/.venv/bin/python -m pytest -q（924 passed）；ruff/契约/漂移/规则/技能字段检查通过
- [x] T004 修复 BUG-v1.23.10-02：`.brand` 显式重置旧纵向 flex/margin/padding/border 为横向居中无多余边距，logo 与 TableFlow 文字不裁切不溢出，顶部项目名/切换下拉/刷新等控件与只读提示保持不变（覆盖场景：138-US1-AS1、138-US1-AS2、138-US1-AS3、138-US2-AS1、138-US2-AS2）｜证据：frontend/src/workspace.css；frontend/tests/ui-cleanup-136-138.test.ts（v1.23.11 修复断言新增，前端共 39 passed）；cd frontend && npm test && npm run build 通过；backend/.venv/bin/python -m pytest -q（924 passed）；ruff/契约/漂移/规则/技能字段检查通过

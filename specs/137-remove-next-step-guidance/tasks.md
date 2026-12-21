# 任务清单：移除界面“下一步”提示引导

- **需求**：137-AR
- **规格**：`specs/137-remove-next-step-guidance/spec.md`
- **计划**：`specs/137-remove-next-step-guidance/plan.md`

- [x] T001 移除首页版本管理顶部 VersionNextBar「下一步」提示条渲染及组件定义/导入/旧参数，不保留空白占位，保留版本列表/筛选/详情/刷新/切换等交互（覆盖场景：137-US1-AS1、137-US1-AS2、137-US1-AS3）｜证据：frontend/src/App.tsx、frontend/src/components/VersionManagement.tsx、frontend/tests/remove-next-step-137.test.ts
- [x] T002 移除版本详情弹窗顶部 .next-panel「下一步」面板及相关 hint/回执引用，直接从六节点进度开始，保留详情其余区段与关闭/关联查看交互（覆盖场景：137-US2-AS1、137-US2-AS2）｜证据：frontend/src/components/VersionModal.tsx、frontend/tests/remove-next-step-137.test.ts
- [x] T003 保留 actionFor 实现/导出与 workspace.test.ts 既有断言，清理不再使用的 .next-* 样式/导入/辅助函数且不误删 136/138 样式与其他只读提示（覆盖场景：137-US2-AS2、137-US2-AS3）｜证据：frontend/src/workspace.ts、frontend/tests/workspace.test.ts、frontend/src/workspace.css、frontend/tests/remove-next-step-137.test.ts
- [x] T004 完成前端回归断言、前端测试/构建、后端全量与静态/契约检查（覆盖场景：137-US1-AS3、137-US2-AS3）｜证据：frontend/tests/remove-next-step-137.test.ts（2 passed，前端共 41 passed）；cd frontend && npm test && npm run build 通过；backend/.venv/bin/python -m pytest -q（924 passed）；ruff/契约/漂移/规则/技能字段检查通过

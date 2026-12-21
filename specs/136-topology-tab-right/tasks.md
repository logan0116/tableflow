# 任务清单：项目拓扑页签移至最右侧

- **需求**：136-AR
- **规格**：`specs/136-topology-tab-right/spec.md`
- **计划**：`specs/136-topology-tab-right/plan.md`

- [x] T001 调整页签展示顺序为 版本管理、独立规格需求、依赖变更需求、缺陷、测试用例、项目拓扑，项目拓扑位于最右侧（覆盖场景：136-US1-AS1）｜证据：frontend/src/workspace.ts、frontend/tests/ui-cleanup-136-138.test.ts
- [x] T002 保留 topology 路由键/直达 URL/选中态/默认页/页面内容及其他五页签顺序与点击切换行为不变（覆盖场景：136-US1-AS2、136-US1-AS3、136-US2-AS1）｜证据：frontend/tests/workspace.test.ts、frontend/tests/ui-cleanup-136-138.test.ts
- [x] T003 补充前端回归断言并完成前端测试/构建、后端全量、静态契约检查（覆盖场景：136-US1-AS3、136-US2-AS2、136-US2-AS3）｜证据：frontend/tests/ui-cleanup-136-138.test.ts（2 passed，前端共 38 passed）；cd frontend && npm test && npm run build 通过；backend/.venv/bin/python -m pytest -q（924 passed）；ruff/契约/漂移/规则/技能字段检查通过
- [x] T004 修复 BUG-v1.23.10-01：`.tabs` 显式 `flex-wrap: nowrap` 并保留横向滚动，`.tab` 不收缩不换行，窄屏/桌面六页签单行、项目拓扑最右且选中态/路由不变（覆盖场景：136-US1-AS1、136-US1-AS2、136-US2-AS2、136-US2-AS3）｜证据：frontend/src/workspace.css；frontend/tests/ui-cleanup-136-138.test.ts（v1.23.11 修复断言新增，前端共 39 passed）；cd frontend && npm test && npm run build 通过；backend/.venv/bin/python -m pytest -q（924 passed）；ruff/契约/漂移/规则/技能字段检查通过

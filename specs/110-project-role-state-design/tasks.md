# 任务清单：TableFlow 简化改造总纲设计

- **需求**：110-AR
- **规格**：`specs/110-project-role-state-design/spec.md`
- **计划**：`specs/110-project-role-state-design/plan.md`

- [x] T001 实现 US1 去拓扑后的单人项目双 Agent 身份与权限总纲（覆盖场景：110-US1-AS1、110-US1-AS2、110-US1-AS3）｜证据：docs/product/next/2026-12-20-role-state-redesign-design.md 第 2-4、11 节
- [x] T002 实现 US2 ②灯归测试 Agent 的六灯责任与用例清单生命周期（覆盖场景：110-US2-AS1、110-US2-AS2、110-US2-AS3）｜证据：docs/product/next/2026-12-20-role-state-redesign-design.md 第 5 节
- [x] T003 实现 US3 对象双状态、双验收与跨版本挂载总纲（覆盖场景：110-US3-AS1、110-US3-AS2、110-US3-AS3、110-US3-AS4）｜证据：docs/product/next/2026-12-20-role-state-redesign-design.md 第 6-10 节
- [x] T004 补齐文档校验测试｜证据：backend/tests/test_redesign_design_110.py 4 passed
- [x] T005 更新总纲决策与拆分清单｜证据：docs/product/next/2026-12-20-role-state-redesign-design.md、specs/110-project-role-state-design/spec.md
- [x] T006 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q 全量通过

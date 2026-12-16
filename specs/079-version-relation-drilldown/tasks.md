# 任务清单：版本详情关联下钻

- **需求**：079-AR
- **规格**：`specs/079-version-relation-drilldown/spec.md`
- **计划**：`specs/079-version-relation-drilldown/plan.md`
- **生成时间**：2026-12-16
- **生成者**：tf-dev-implement

- [x] T001 实现 US1 从版本详情打开关联条目与明细（覆盖场景：079-US1-AS1、079-US1-AS2、079-US1-AS3）｜证据：`VersionModal.tsx` 的 `ScopeLink`、`App.tsx` 的关联列表回调与既有 `RelationListModal`/`RelationModal` 复用；提交 f107072
- [x] T002 实现 US2 五类关联保持同一套下钻语义（覆盖场景：079-US2-AS1、079-US2-AS2、079-US2-AS3）｜证据：`fieldFor` 覆盖 `-v-indep`、`-v-dep`、`-v-bug`、`-v-found`、`-v-runs`，目标表从 relation 字段配置读取；`workspace.test.ts` 覆盖解析
- [x] T003 补齐单元测试（覆盖上述全部实现项）｜证据：`frontend/tests/workspace.test.ts` 新增 relation 目标表解析测试；沿用既有列表/明细交互
- [x] T004 更新文档与契约引用（如涉及）｜证据：`specs/079-version-relation-drilldown/spec.md`、`plan.md`、`tasks.md`
- [x] T005 跑通全量测试并记录结果（覆盖上述全部实现项）｜证据：`cd frontend && npm test && npm run build` 通过：33 tests、构建成功；提交 f107072 + 后续工具与测试提交

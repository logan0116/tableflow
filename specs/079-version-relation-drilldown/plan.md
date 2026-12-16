# 实现计划：版本详情关联下钻

- **需求**：079-AR
- **规格**：`specs/079-version-relation-drilldown/spec.md`
- **生成时间**：2026-12-16
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 从版本详情打开关联条目与明细（P1）

- 覆盖场景：079-US1-AS1、079-US1-AS2、079-US1-AS3
- 实现要点：版本详情「范围与验收」里的关系项改用 `ScopeLink`；非空时调用关联回调，先关闭版本详情，再按 relation 字段的 `table_id` 打开既有「关联条目」列表；列表选中条目沿用既有「关联明细」弹层。
- 影响面：`frontend/src/components/VersionModal.tsx`、`frontend/src/App.tsx`、`frontend/src/workspace.css`
- 验证方式：前端单测与构建；由 B 从真实入口点击五类关联并核对列表/明细。

### US2 五类关联保持同一套下钻语义（P1）

- 覆盖场景：079-US2-AS1、079-US2-AS2、079-US2-AS3
- 实现要点：按字段 id 后缀定位独立需求、依赖需求、已知缺陷、本版发现、测试用例的源 relation 字段；目标表、名称列、状态列、结果列全部从字段配置读取；空关系或没有目标表配置时保持静态文本。
- 影响面：`frontend/src/workspace.ts`（新增 `relationTargetTableId`）、版本详情关联行；不新增后端接口与数据源。
- 验证方式：前端单测验证目标表解析；B 覆盖五类关联与缺失/失效边界。

## 验证

- 单测范围：`frontend/tests/workspace.test.ts` 新增 relation 目标表解析测试；前端全套单测。
- 验证命令：`cd frontend && npm test && npm run build`
- 结论：`cd frontend && npm test && npm run build` 通过（33 tests）。

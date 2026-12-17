# 实现计划：版本管理范围列增加关联bug项

- **需求**：095-AR
- **规格**：`specs/095-version-range-bug/spec.md`
- **生成时间**：2026-12-17
- **基线修订**：首次
- **生成者**：手工设计（v1.20.17）

## 实现项

### US1 范围列展示关联的bug（P1）

- 覆盖场景：095-US1-AS1、095-US1-AS2、095-US1-AS3
- 实现要点：新增纯函数`frontend/src/version-range.ts`（`versionRangeItems`）聚合独立/依赖/关联的bug三项；`VersionManagement.tsx`范围列改用该函数渲染；值取`-v-bug-ratio`，缺字段/空值显示`—`，带悬停说明。
- 验证：`frontend/tests/version-range.test.ts`（正常`9/9`、缺字段、空值、`0/0`、原有独立/依赖）。

### US2 回归与构建（P1）

- 覆盖场景：095-US2-AS1、095-US2-AS2
- 实现要点：先写前端失败测试再实现（红→绿）；执行`npm test`与`npm run build`。
- 验证：前端测试33+项通过、构建通过。

## 验证

- 前端：`npm test`、`npm run build`。
- 后端全量：`792 passed`（`tf-dev-implement`执行）。
- 版本：`v1.20.17` / 095-AR 登记并推进前四灯。

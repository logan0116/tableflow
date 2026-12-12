# 实现计划：系统工程角色统计条

- **需求**：069-AR
- **规格**：`specs/069-systems-kpi-strip/spec.md`
- **基线修订**：首次

## 实现项

### US1 进入系统工程角色就看到交付总量（P1）

- 覆盖场景：069-US1-AS1、069-US1-AS2、069-US1-AS3
- 实现要点：后端新增只读聚合 `GET /api/projects/{project_id}/overview`，一次返回八项；版本侧按发布状态取 released 的最大语义版本与全部 planned 版本。前端新增 `KpiStrip`，两排各四项渲染，排在表格页签之上，上排版本/需求/用例、下排进行中版本/未处理数/bug 数与规格顺序一致。
- 影响面：`backend/src/tableflow/overview.py`（新增）、`app.py`（新路由）、`frontend/src/components/KpiStrip.tsx`（新增）、`frontend/src/kpi-format.ts`（新增）、`frontend/src/App.tsx`、`api.ts`、`types.ts`、`styles.css`
- 验证方式：pytest 断言接口返回的版本与计数；`tsc --noEmit` 与生产构建通过；`formatOverview` 单测断言八个标签与顺序。

### US2 处理与未处理沿用看板判据（P1）

- 覆盖场景：069-US2-AS1、069-US2-AS2、069-US2-AS3、069-US2-AS4
- 实现要点：按契约名称解析判据字段（版本发布状态、独立需求验收状态、依赖需求回归状态、缺陷状态），SQL 一次计数：accepted 为已处理、pending/rejected 为未处理、dropped 不计；passed 为已处理、todo/doing/failed 为未处理；缺陷状态非 closed 即未解决。缺表或字段缺失按空集计 0，不报错。
- 影响面：`backend/src/tableflow/overview.py` 计数实现、`board_rules.semver_key`（语义序公开入口）、`backend/tests/test_overview_069.py`
- 验证方式：pytest 覆盖 dropped 两侧都不计、failed 计入未处理依赖需求、verifying 计入未解决缺陷、缺表返回 0。

### US3 只影响系统工程角色（P2）

- 覆盖场景：069-US3-AS1、069-US3-AS2、069-US3-AS3
- 实现要点：统计条只在 `role === "systems"` 时渲染；统计取项目全局值，不接版本筛选的 `versionScope`；切换表格不重新请求；顶部刷新按钮通过 remount key 让统计条随表格一起重取。
- 影响面：`frontend/src/App.tsx`（角色条件、刷新令牌）、`frontend/src/styles.css`
- 验证方式：`tsc --noEmit` 与生产构建通过；`formatOverview` 单测断言多个进行中版本用顿号连接、空值占位符与 0 的区分。

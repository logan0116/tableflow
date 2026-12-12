# 任务清单：系统工程角色统计条

- [x] T001 后端 overview 模块：按项目定位版本/独立需求/依赖需求/用例/缺陷五表，按契约名称解析判据字段（覆盖场景：069-US1-AS1、069-US2-AS1、069-US2-AS2、069-US2-AS3、069-US2-AS4）
- [x] T002 后端只读路由 `GET /api/projects/{project_id}/overview`，项目不存在返回 404（覆盖场景：069-US1-AS1、069-US1-AS2、069-US1-AS3）
- [x] T003 后端单测 `test_overview_069.py`：计数口径、dropped 两侧不计、缺表降级、版本语义序（覆盖场景：069-US1-AS2、069-US1-AS3、069-US2-AS1、069-US2-AS2、069-US2-AS3、069-US2-AS4）
- [x] T004 前端 `api.ts`/`types.ts`/`kpi-format.ts`：八项标签与顺序、空值占位符、多版本顿号连接（覆盖场景：069-US1-AS1、069-US1-AS3、069-US3-AS3）
- [x] T005 `KpiStrip` 组件与样式：两排各四项，排在表格页签之上（覆盖场景：069-US1-AS1、069-US1-AS2）
- [x] T006 `App.tsx` 接入：仅系统工程角色渲染、随刷新重取、不接版本筛选（覆盖场景：069-US3-AS1、069-US3-AS2、069-US3-AS3）
- [x] T007 前端单测 `kpi-format.test.ts`：占位符与 0 的区分、顿号连接（覆盖场景：069-US1-AS3、069-US3-AS3）
- [x] T008 README 特性表补一条统计条说明（覆盖场景：069-US1-AS1）
- [x] T009 跑通后端 pytest 与前端 `tsc --noEmit`/`npm test`/`npm run build` 并记录结果（覆盖场景：069-US1-AS1、069-US2-AS1、069-US3-AS1）

# 任务清单：一屏工作台、项目拓扑与四个表页

- [x] T001 工作台默认入口、版本清单、当前版本面板与下一步（覆盖 077-US1-AS1、077-US1-AS3）｜证据：frontend/src/App.tsx、frontend/src/components/Workbench.tsx；浏览器自查工作台、版本清单、下一步与最近回执
- [x] T002 版本详情抽屉、封版来源、验收记录与后继定位（覆盖 077-US1-AS2、077-US2-AS1）｜证据：frontend/src/components/VersionDrawer.tsx；浏览器自查封版来源、验收记录、后继、原始记录与用例执行清单
- [x] T003 项目拓扑页：两张拓扑、版本切换、默认分工、隔离披露和演练回执（覆盖 077-US3-AS1、077-US3-AS2）｜证据：frontend/src/components/TopologyPage.tsx、frontend/tests/topology-workspace.test.ts；浏览器自查双拓扑、版本切换、默认分工、隔离披露与演练回执
- [x] T004 四个表页的只读导航、字段渲染、关联、筛选与版本联动（覆盖 077-US3-AS3）｜证据：frontend/tests/workspace.test.ts；浏览器自查四表页、版本筛选默认全部版本与工作台联动
- [x] T005 直接定位、返回上下文、键盘、窄屏、浅色主题、错误与缺证状态（覆盖 077-US2-AS2、077-US2-AS3、077-US3-AS3）｜证据：frontend/tests/workspace.test.ts；浏览器自查版本/行直达与返回、760px 窄屏、设置与项目切换
- [x] T006 更新 DEP-19 相关条款，执行前后端全量验证、生产构建与浏览器开发自查（覆盖 077-US1-AS1、077-US1-AS2、077-US1-AS3、077-US2-AS1、077-US2-AS2、077-US2-AS3、077-US3-AS1、077-US3-AS2、077-US3-AS3）｜证据：backend pytest 645 项通过；frontend npm test 29 项通过；npm run build 通过；浏览器自查完成；DEP-19-BR 回归自查通过（022/026/030/031/069）

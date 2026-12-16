# 任务清单：项目拓扑管理（人侧配置写例外）

- [x] T001 管理写边界、管理口令校验、审计与项目级名册字段（覆盖 078-US1-AS1、078-US1-AS2、078-US1-AS3、078-US2-AS4、078-US3-AS3）｜证据：backend test_admin_078 管理写、审计与原子失败用例通过；auth/init_flow/app 实现管理接口、角色/设备/IP 字段与 human-request 审计。
- [x] T002 项目拓扑页解锁/退出管理、设置入口移除与 Key 列表/吊销界面（覆盖 078-US1-AS1、078-US1-AS2、078-US1-AS3、078-US3-AS1、078-US3-AS2）｜证据：浏览器 8096 实测解锁/退出、Key 列表与吊销；顶栏设置按钮与旧设置弹层已移除；frontend build 通过。
- [x] T003 新建设备、创建 Agent、设备绑定、角色与 IPv4/重复校验（覆盖 078-US2-AS1、078-US2-AS2）｜证据：浏览器新建设备（测试台 118）、创建 Agent（C，测试角色）并出现在拓扑；重复 IP 弹层报错且设备数未增；backend test_admin_078 覆盖创建与拒绝。
- [x] T004 创建 Agent 时签发一次性 Key、原子失败与既有 Key 兼容（覆盖 078-US2-AS3、078-US3-AS1）｜证据：浏览器 Key 明文只在 Agent 已创建弹层出现，关闭后不可再读；backend test_admin_078 验证原子失败、Key 主体/项目与一次性明文，test_admin_045 验证既有 Key 列表与吊销。
- [x] T005 旧项目兼容、业务只读边界、全量测试、生产构建与浏览器自查（覆盖 078-US1-AS1、078-US1-AS2、078-US1-AS3、078-US2-AS1、078-US2-AS2、078-US2-AS3、078-US2-AS4、078-US3-AS1、078-US3-AS2、078-US3-AS3）｜证据：backend pytest 651 passed；frontend npm test 30 passed；npm run build 通过；浏览器确认 v1.12.0 分工 A/B 未变、业务表页无管理入口、审计 origin=human-request 且无明文。

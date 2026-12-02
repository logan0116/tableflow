# 任务清单：发布链可复现

- **需求**：061-AR
- **规格**：`specs/061-release-provenance/spec.md`
- **计划**：`specs/061-release-provenance/plan.md`
- **生成时间**：2026-12-02
- **生成者**：lead

- [x] T001 提交 US1 分组修复到主干（覆盖场景：061-US1-AS1、061-US1-AS2）｜证据：git commit 4d3b309；git status --porcelain --untracked-files=no 输出为空
- [x] T002 分组逻辑按定义长度解析，不再固定列数解构（覆盖场景：061-US1-AS2）｜证据：git show v1.5.2:frontend/src/version-grouping.ts 第 126 行 definition.fields.map；对照 v1.5.1 同位置仍是三列硬解构
- [x] T003 引入前端测试并新增分组单测，覆盖两列组与三列组（覆盖场景：061-US1-AS3）｜证据：npm test 输出 tests 5 pass 0 fail；frontend/tests/version-grouping.test.ts
- [x] T004 三处版本号同步到 1.5.2（覆盖场景：061-US3-AS1）｜证据：backend/pyproject.toml、frontend/package.json、backend/src/tableflow/__init__.py 均为 1.5.2
- [x] T005 部署脚本增加 git 工作树干净检查（覆盖场景：061-US2-AS1）｜证据：bash deploy/deploy.sh --env test 输出「工作树有未提交改动，拒绝部署」并列出未提交文件
- [x] T006 构建注入提交号，健康接口返回提交号与版本号（覆盖场景：061-US2-AS2、061-US3-AS2）｜证据：curl /api/health 返回 {"status":"ok","version":"1.5.2","commit":"4d3b309c1ff5615457221715aec3625784118d7c"}
- [x] T007 部署后校验健康接口提交号与 tag 指向一致（覆盖场景：061-US2-AS3）｜证据：git rev-parse v1.5.2 = 4d3b309c1ff5615457221715aec3625784118d7c，与健康接口 commit 相同
- [x] T008 后端全量测试与前端测试，打 tag 并部署 155（覆盖场景：061-US1-AS3）｜证据：pytest 515 passed；npm test 5 passed；tag v1.5.2；155 上镜像 tableflow:1.5.2，页面版本表两列正常

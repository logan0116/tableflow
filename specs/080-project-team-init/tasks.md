# 任务清单：项目层团队初始化

- **需求**：080-AR
- **规格**：`specs/080-project-team-init/spec.md`
- **计划**：`specs/080-project-team-init/plan.md`
- **生成时间**：2026-12-16
- **生成者**：tf-dev-implement

- [x] T001 实现 US1 项目层设备与Agent名册（覆盖场景：080-US1-AS1、080-US1-AS2、080-US1-AS3、080-US1-AS4）｜证据：`tf-init onboard`支持默认一设备两Agent和名册多设备多Agent、Agent设备归属校验、至少一个开发和一个测试Agent、项目就绪去掉默认对依赖；`test_init_070.py`、`test_skill_tf_init_070.py`覆盖
- [x] T002 实现 US2 新项目创建即启用受管试点且不依赖项目默认对和联测（覆盖场景：080-US2-AS1、080-US2-AS2、080-US2-AS3、080-US2-AS4）｜证据：`onboard`写入`managed_pilot=true`且不写默认对、不执行联测；服务端移除开启前置的默认对/联测检查；旧项目数据未改写
- [x] T003 补齐单元测试（覆盖上述全部实现项）｜证据：新增受管试点无默认对无联测、Agent缺设备拒绝、多设备多Agent的onboard测试；`test_init_070.py`和`test_skill_tf_init_070.py`通过
- [x] T004 更新文档、规则清单与兼容说明（如涉及）｜证据：新增`080`规格；规则清单新增P1/P2/P3/P4并生成`rules.md`；`070`、`025`规格标注v1.20.0调整；`tf-init`说明更新
- [x] T005 跑通全量测试并记录结果（覆盖上述全部实现项）｜证据：`cd backend && .venv/bin/python -m pytest -q`通过683条；`cd frontend && npm test && npm run build`通过33条且构建成功

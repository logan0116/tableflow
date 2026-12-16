# 任务清单：Agent连通性校验

- **需求**：081-AR
- **规格**：`specs/081-agent-connectivity/spec.md`
- **计划**：`specs/081-agent-connectivity/plan.md`
- **生成时间**：2026-12-16
- **生成者**：tf-dev-implement

- [x] T001 实现 US1 Agent用自己的项目Key发起连通性校验并记录（覆盖场景：081-US1-AS1、081-US1-AS2、081-US1-AS3、081-US1-AS4、081-US1-AS5）｜证据：新增`init_connectivity_checks`表、`POST /api/agent/projects/{p}/init/connectivity`、`tf-init connect`；记录项目/Agent/Key/入口/设备/时间；`test_connectivity_check_requires_agent_key_and_single_active_entry`、`test_connectivity_record_invalidated_by_key_revoke`、`test_tf_init_connect_records_agent_platform_check`覆盖
- [x] T002 实现 US2 未联测Agent不得创建版本且不设项目全员门槛（覆盖场景：081-US2-AS1、081-US2-AS2、081-US2-AS3、081-US2-AS4、081-US2-AS5）｜证据：`validate_version_write`增加P5门禁；`test_connectivity_record_allows_version_creation_without_blocking_others`覆盖未联测拒绝、已联测创建、其他Agent不阻塞；旧070测试全部通过
- [x] T003 补齐单元测试（覆盖上述全部实现项）｜证据：`test_init_070.py`新增连通性测试，`test_skill_tf_init_070.py`新增connect端到端测试
- [x] T004 更新文档、规则清单与界面提示（如涉及）｜证据：新增081规格/计划/任务；规则清单新增P5/P6；`tf-init`和管理页提示改为`connect`，不再要求Agent之间A→B→A
- [x] T005 跑通全量测试并记录结果（覆盖上述全部实现项）｜证据：`cd backend && .venv/bin/python -m pytest -q`通过690条；`cd frontend && npm test && npm run build`通过33条且构建成功

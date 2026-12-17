# 任务清单：项目配置写入仅管理口令与Agent Key显式scope（A4）

- **需求**：099-AR
- **规格**：`specs/099-init-admin-auth/spec.md`
- **计划**：`specs/099-init-admin-auth/plan.md`
- **生成时间**：2026-12-18
- **生成者**：手工设计（v1.20.21）

- [x] T001 先写A4失败回归：Agent Key（含scope init/None）写`/init/project`应403且零写入；管理口令200；onboard用管理口令成功（覆盖场景：099-US1-AS1、099-US1-AS2、099-US1-AS3）｜证据：`test_audit_p0_099.py`5项先红（Agent Key越权/管理口令失败/scope=None）；实现后通过
- [x] T002 实现`/init/project`管理口令路由、`init_flow`仅admin身份、`management_flow._admin_caller`管理身份、`tf-init onboard`改用管理口令（覆盖场景：099-US1-AS1、099-US1-AS2、099-US1-AS3、099-US2-AS2、099-US2-AS3）｜证据：`app.py` X-Admin-Token校验+run_write审计；`init_flow._require_key`仅admin；`management_flow._admin_caller` auth_mode=admin；`tf_init.py` onboard用admin_token
- [x] T003 `create_agent`签发显式scope并更新/新增测试；适配调用`/init/project`的旧测试夹具（覆盖场景：099-US2-AS1、099-US2-AS2、099-US2-AS3）｜证据：`management_flow.AGENT_KEY_SCOPES=[init,work,delivery]`；`test_audit_p0_099`显式scope通过；`test_init_070`/`test_skill_tf_init_070`/`test_version_create_083`/`test_skill_tf_dev_plan_083`/`test_version_scope_append_084`/`test_version_test_select_090`适配管理口令，定向44 passed
- [x] T004 更新`AGENTS.md`/`docs/RULES.md`（P34）/规则计数与技能说明；不修改`docs/RULES_v2.md`（覆盖场景：099-US1-AS1、099-US2-AS1）｜证据：P34规则（规则总数48）；`docs/RULES.md`/`rules.md`同步；`AGENTS.md`已明确配置由管理口令；未改`docs/RULES_v2.md`
- [x] T005 跑后端全量并推进`v1.20.21`前四灯、更新报告（覆盖场景：099-US1-AS1、099-US2-AS1）｜证据：后端全量`808 passed`；第三灯`tf-dev-implement`通过、099-AR accepted；第四灯`tf-dev-check`通过、测试版本`v1.20.21test`；8090已部署`tableflow:1.20.21`（commit `6e52c22`，healthy），线上Agent Key写`/init/project`返回403

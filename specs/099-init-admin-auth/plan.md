# 实现计划：项目配置写入仅管理口令与Agent Key显式scope（A4）

- **需求**：099-AR
- **规格**：`specs/099-init-admin-auth/spec.md`
- **生成时间**：2026-12-18
- **基线修订**：首次
- **生成者**：手工设计（v1.20.21）

## 实现项

### US1 项目配置仅管理口令（P1）

- 覆盖场景：099-US1-AS1、099-US1-AS2、099-US1-AS3
- 实现要点：`app.py`的`/init/project`改用`X-Admin-Token`校验（`admin.verify_admin`），通过管理身份`management_flow._admin_caller`调用`save_project_init`并`write_service.run_write`留审计；`init_flow._require_key`改仅接受`auth_mode=admin`；`management_flow._admin_caller`改管理身份；`tf-init onboard`改用`admin_token=admin_token`保存配置。
- 验证：先红后绿：Agent Key（scope init/None）403；管理口令200；无/错口令401/503；onboard端到端成功。

### US2 Agent Key显式scope与兼容（P1）

- 覆盖场景：099-US2-AS1、099-US2-AS2、099-US2-AS3
- 实现要点：`management_flow.create_agent`签发Key显式`scope=["init","work","delivery"]`；兼容既有connectivity/业务写；管理路由内部调用以admin身份成功。
- 验证：`test_admin_078` scope断言；onboard生成的Agent Key显式scope；管理路由测试与全量回归。

## 验证

- 后端全量：`808 passed`（`tf-dev-implement`执行）。
- 文档/规则：`docs/RULES.md` P34（规则数48）；`AGENTS.md`/`tf-init`说明同步；不改`docs/RULES_v2.md`。
- 版本：`v1.20.21` / 099-AR 前四灯。

# 任务清单：版本创建与开发责任

- **需求**：083-AR
- **规格**：`specs/083-version-creation/spec.md`
- **计划**：`specs/083-version-creation/plan.md`
- **生成时间**：2026-12-17
- **生成者**：手工设计（v1.20.4 场景3）

- [x] T001 实现受管版本创建命令：单事务创建版本行、开发责任、入口；校验开发Agent、唯一有效入口、联测、受管项目；六灯全`todo`、`planned`、无测试责任（覆盖场景：083-US1-AS1、083-US1-AS4、083-US1-AS5）｜证据：`version_create.py`、`POST /api/agent/projects/{p}/versions`、`test_dev_agent_creates_empty_version_with_dev_responsibility`、`test_only_connected_dev_agent_with_single_entry_can_create`
- [x] T002 实现版本号交互：缺失`--version`时返回向用户确认提示，不自动编号；版本已存在不重复创建；已有版本带列表按场景4拒绝（覆盖场景：083-US1-AS2、083-US1-AS3、083-US1-AS4）｜证据：`tf_dev_plan.py`版本号检查与`--requirement/--bug/--new-requirement`参数；`test_version_number_is_required_and_no_auto_number`、`test_dev_plan_creates_empty_version_and_prompts_for_missing_version`、`test_dev_plan_existing_version_rejects_list`
- [x] T003 调整受管版本职责门禁：第1至4灯只要求开发责任有效，第5、6灯因无测试责任拒绝；清理旧成对委派和旧默认分工路径（覆盖场景：083-US1-AS6、083-US4-AS5）｜证据：`init_flow.py`允许`source=creator`仅开发责任并支持1-4灯；新版本创建不写测试责任；旧`save_version_init`删除；项目默认开发/验收对在保存时拒绝
- [x] T004 实现带已登记需求与历史bug创建：校验需求存在且未被他版持有、bug存在且发现版本不等于目标版本；版本/责任/关系单事务，失败零写入（覆盖场景：083-US2-AS1、083-US2-AS4）｜证据：`version_create.py`存在性与发现版本校验；`test_create_version_attaches_registered_requirement_and_bug`、`test_create_version_rejects_unknown_requirement_or_bug`
- [x] T005 实现带列表创建后的第一灯推进与失败语义：校验通过置`done`；失败保留版本与挂接、灯保持`todo`并返回原因；空版本只创建不推灯（覆盖场景：083-US2-AS2、083-US2-AS3、083-US2-AS5）｜证据：`tf_dev_plan.py`空版本提前返回、创建成功后进入原第一灯流程；`test_dev_plan_new_requirement_uses_register_and_advances_light1`
- [x] T006 `tf-dev-plan`接入新需求：调用`tf-register`的登记接口；展示/确认/确认号/写入由`tf-register`负责，`tf-dev-plan`不生成第二套确认；登记成功取ID后建版挂接，登记失败不建版，版本失败保留已登记需求（覆盖场景：083-US3-AS1、083-US3-AS2、083-US3-AS3、083-US3-AS4、083-US3-AS5）｜证据：`_register_new_requirements`调用`tf_register.build_plan/apply_plan`，确认号原样透传；`test_dev_plan_new_requirement_uses_register_and_advances_light1`
- [x] T007 清理旧接口与旧认证：删除`tf-init project/version/drill`、`/init/version`、`/init/drills`、`X-Agent-Id`/legacy回退、`managed_pilot=false`放行、旧默认对、旧演练兼容、旧成对版本委派（覆盖场景：083-US4-AS1、083-US4-AS2、083-US4-AS3）｜证据：`tf_init.py`只保留`onboard/connect`；`app.py`删除旧路由；`auth.py`只认API Key；`init_flow.py`删除旧写入函数、强制受管、拒绝默认对；`test_legacy_interfaces_removed_083.py`、`test_auth_enforce_090.py`覆盖
- [x] T008 禁止通用行写创建版本，并同步协议/契约/技能说明与前端受影响的旧拓扑展示（覆盖场景：083-US4-AS4）｜证据：`write_service.create_row`拒绝带Key/受管项目的版本创建；`tf-init`/`tf-dev-plan`技能说明更新；前端拓扑空态改为`onboard`/`tf-dev-plan`指引并通过测试构建
- [x] T009 更新/替换旧兼容测试，新增版本创建、权限、挂接、新需求委托、旧接口清退回归；跑后端全量、前端测试与构建（覆盖全部实现项）｜证据：新增`test_version_create_083.py`、`test_skill_tf_dev_plan_083.py`、`test_legacy_interfaces_removed_083.py`；旧初始化/认证测试迁移或移除；后端全量通过；前端`npm test`与`npm run build`通过｜进展：新增`test_version_create_083.py`、`test_skill_tf_dev_plan_083.py`；全量`710 passed`；旧接口清退回归待T007/T008
- [x] T010 规则与文档回写：更新`docs/RULES.md`/规则注册表、`docs/v1.20.x`台账与旧文档引用；确认旧项目和迁移事项的记录（覆盖全部实现项）｜证据：`rules.py` P5更新并重生成`specs/019-test-contract/rules.md`；`docs/RULES.md`、`docs/v1.20.x/README.md`、`14-scenarios.md`、`open-issues.md`同步；旧项目迁移明确另行讨论

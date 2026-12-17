# 任务清单：向已有版本追加范围（需求与历史bug）

- **需求**：084-AR
- **规格**：`specs/084-version-scope-append/spec.md`
- **计划**：`specs/084-version-scope-append/plan.md`
- **生成时间**：2026-12-17
- **生成者**：手工设计（v1.20.5 场景4）

- [x] T001 实现受管版本追加命令：事务内校验版本状态、追加需求/bug关系、重置第一至四灯并保留用例/run；返回新增项、退灯结果（覆盖场景：084-US1-AS1、084-US1-AS2、084-US1-AS6、084-US5-AS1、084-US5-AS3）｜证据：`version_scope.py`与`POST /api/agent/projects/{p}/versions/{v}/scope`；`test_append_resets_dev_lights_and_preserves_test_scope`
- [x] T002 实现追加窗口门禁：planned、开发验收!=done、测试/测试验收均todo、未封版；允许开发验收todo/doing/failed；拒绝done/released/dropped/测试灯非todo（覆盖场景：084-US1-AS3、084-US3-AS1、084-US3-AS2、084-US3-AS3、084-US3-AS4、084-US3-AS5）｜证据：`version_scope._validate_state`；`test_append_state_gates`
- [x] T003 实现历史bug与需求校验：发现版本存在且严格早于目标、bug状态open/fixing、bug字段不变；需求存在/不被他版持有/不重复；失败零写入（覆盖场景：084-US4-AS1、084-US4-AS2、084-US4-AS3、084-US4-AS4、084-US4-AS5）｜证据：`version_scope.append_scope`历史bug/需求校验；`test_history_bug_and_requirement_validation`
- [x] T004 实现幂等与第一灯失败语义：全部已挂接不重复退灯；第一灯失败保留关系与退灯、第一灯todo；重试不二次退灯（覆盖场景：084-US1-AS4、084-US1-AS5、084-US2-AS5、084-US5-AS2）｜证据：幂等返回`changed=false`且不重置；第一灯失败保留；`test_append_idempotent_does_not_reset_again`、`test_append_keeps_scope_and_reset_when_light1_fails`
- [x] T005 `tf-dev-plan`接入已有版本追加：支持`--requirement`/`--bug`/`--new-requirement`；追加后同一次调用重推第一灯；不带列表保持原行为（覆盖场景：084-US1-AS1、084-US1-AS2、084-US1-AS6、084-US3-AS5）｜证据：`tf_dev_plan.py`已有版本追加分支、同次重推第一灯；`test_dev_plan_appends_historical_bug_and_repushes_light1`
- [x] T006 新需求登记接入：复用`tf-register.build_plan/apply_plan`；预览未确认不追加；登记失败不写版本；追加失败保留已登记需求（覆盖场景：084-US2-AS1、084-US2-AS2、084-US2-AS3、084-US2-AS4）｜证据：`_register_new_requirements`复用`tf_register.build_plan/apply_plan`；`test_dev_plan_appends_new_requirement_with_register_confirmation`
- [x] T007 禁止通用行写直接追加版本需求/bug关系；同步受管契约绑定与报告（覆盖场景：全部实现项）｜证据：`write_service.update_row`拦截通用写新增版本需求/bug关系（仅允许追加命令）；`test_append_requires_dev_key_and_generic_scope_write_blocked`
- [x] T008 新增加固/失败恢复/用例保留回归；跑后端全量、前端测试与构建（覆盖全部实现项）｜证据：新增后端/技能回归；后端全量`718 passed`；前端`npm test`33 passed、`npm run build`通过
- [x] T009 更新`rules.py`/规则文档、`docs/RULES.md`、`docs/v1.20.x`台账与任务状态（覆盖全部实现项）｜证据：`rules.py`新增P11-P13并重生成`rules.md`；`docs/RULES.md`、`docs/v1.20.x`台账同步
- [x] T010 在`tableflow2`登记`084-AR`并准备版本验证；记录未验证/未部署边界（覆盖全部实现项）｜证据：`084-AR`已在`tableflow2`登记（确认号`a9495c7b5673`）；`v1.20.5`已建版、前四灯`done`、`084-AR`验收`accepted`、`测试版本号=v1.20.5test`；未部署v1.20.5新代码（8090仍为1.20.4），避免影响后续测试

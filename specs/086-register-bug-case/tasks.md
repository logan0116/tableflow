# 任务清单：tf-register bug登记内部调用用例能力

- **需求**：086-AR
- **规格**：`specs/086-register-bug-case/spec.md`
- **计划**：`specs/086-register-bug-case/plan.md`
- **生成时间**：2026-12-17
- **生成者**：手工设计（v1.20.7）

- [x] T001 修改`tf-register` bug计划：不直接写`bug.关联用例`；确认单去掉`cases`；预检已有用例/字段/内部skill存在（覆盖场景：086-US1-AS1、086-US1-AS2、086-US1-AS3、086-US1-AS4、086-US1-AS5）｜证据：`_bug_plan`去掉直接关联用例写入/确认单去掉cases；`test_register_bug_internal_links_existing_case_and_hides_cases`
- [x] T002 在`apply_plan`内部调用独立skill `tf-bug-link-case`（不import）；处理bug写入后关联/追加补链/失败报告/幂等（覆盖场景：086-US1-AS1、086-US1-AS2、086-US1-AS3、086-US1-AS4、086-US1-AS5）｜证据：`_invoke_bug_link_case`内部子进程调用、追加补链与幂等；`test_append_existing_bug_cases_via_internal_link`
- [x] T003 更新`tf-register`技能说明：内部调用/包含`tf-create-case`与`tf-bug-link-case`；manual bug建`来源bug`用例再关联；无`new_cases`字段、确认单不展示用例（覆盖场景：086-US2-AS1、086-US2-AS2、086-US2-AS3、086-US2-AS4）｜证据：`skills/tf-register/SKILL.md`内部调用段；无`new_cases`字段、确认单不展示用例
- [x] T004 test来源bug只复用已有用例、不创建、不改来源；测试阶段允许；不写版本/run/不要求目标版本（覆盖场景：086-US3-AS1、086-US3-AS2、086-US3-AS3、086-US3-AS4、086-US3-AS5）｜证据：`test_register_bug_without_cases_does_not_create_case`、`test_register_bug_does_not_write_version_and_test_stage_allowed`
- [x] T005 新增`test_skill_tf_register_086.py`回归；覆盖确认单无cases、内部关联、预检失败、重复幂等、多bug复用、manual/test差异（覆盖场景：086-US1-AS1、086-US1-AS2、086-US1-AS3、086-US1-AS4、086-US1-AS5、086-US2-AS1、086-US2-AS2、086-US2-AS3、086-US2-AS4、086-US3-AS1、086-US3-AS2、086-US3-AS3、086-US3-AS4、086-US3-AS5）｜证据：`backend/tests/test_skill_tf_register_086.py`6项通过
- [x] T006 修正`tf-create-case`与085规格/规则/测试：用例资产与版本解耦，去掉来源版本/第四灯门禁（覆盖场景：085-US1-AS1～AS8；086全部场景）｜证据：`skills/tf-create-case/`去掉版本门禁；085规格/P14/测试同步；`test_skill_tf_case_085.py`4项通过
- [x] T007 更新规则（P14与P17）、规则文档、台账与任务证据；跑后端全量、前端测试与构建（覆盖全部实现项）｜证据：`rules.py`新增P17并重生成`rules.md`；`docs/RULES.md`、台账同步；后端全量/前端测试构建通过
- [x] T008 记录1.20.7未部署/未登记版本边界；待统一测试与1.20.8版本用例关联（覆盖全部实现项）｜证据：`086-AR`已登记`tableflow2`（确认号`9dafe0b0e95f`）；`v1.20.7`已建版、挂`086-AR`，前四灯`done`、`测试版本号=v1.20.7test`；未封版、未部署；`tableflow2`用例字段待迁移；1.20.8版本用例关联与四灯冻结留后续

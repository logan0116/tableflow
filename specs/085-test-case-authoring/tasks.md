# 任务清单：用例创建与bug用例关联能力

- **需求**：085-AR
- **规格**：`specs/085-test-case-authoring/spec.md`
- **计划**：`specs/085-test-case-authoring/plan.md`
- **生成时间**：2026-12-17
- **生成者**：手工设计（v1.20.6 场景5）

- [x] T001 拆分用例来源字段：`来源规格`改`来源独立需求`，新增`来源依赖需求`/`来源bug`；保留`bug.关联用例`；同步模板、契约、关系规则和归属校验（覆盖场景：085-US4-AS1、085-US4-AS2、085-US4-AS5）｜证据：`data/template_board5.py`/`board@5.yaml`三来源字段；`test_template_dep05`、`test_contract_drift_062`、`test_skill_tf_case_085`
- [x] T002 新增独立skill `tf-create-case`：SKILL.md指导Agent分析spec设计场景用例；脚本校验唯一来源存在、编号、字段、批量原子、回读（用例资产与版本解耦）；不写spec/版本/run/bug关联；版本清单冻结留1.20.8（覆盖场景：085-US1-AS1、085-US1-AS2、085-US1-AS3、085-US1-AS4、085-US1-AS5、085-US1-AS6、085-US1-AS7、085-US1-AS8）｜证据：`skills/tf-create-case/`；来源校验/不写spec；`test_create_case_sources_decoupled_from_version`
- [x] T003 实现`tf-create-case`编号/字段/幂等/失败语义：自动`<来源号>-Cnn`、显式同源更新异源拒绝、优先级默认P1、无确认单/dry-run、批内失败零写入（覆盖场景：085-US2-AS1、085-US2-AS2、085-US2-AS3、085-US2-AS4、085-US2-AS5、085-US2-AS6）｜证据：自动/显式编号、同源幂等/异源拒绝、批量原子、dry-run；`test_create_case_auto_ids_idempotent_and_batch_atomic`
- [x] T004 新增独立skill `tf-bug-link-case`：支持多个已有case、幂等、一case多bug；只写`bug.关联用例`，不改case来源/其他bug字段；测试阶段允许（覆盖场景：085-US3-AS1、085-US3-AS2、085-US3-AS3、085-US3-AS4、085-US3-AS5、085-US3-AS6、085-US3-AS7）｜证据：`skills/tf-bug-link-case/`；多case/幂等/一case多bug/只写bug侧；`test_bug_link_case_multiple_idempotent_and_reuse_source_preserved`
- [x] T005 验证用户自建bug双向关系与test-check复用只写bug侧：`create-case`写`case.来源bug`，`bug-link-case`写`bug.关联用例`；复用case原来源不变（覆盖场景：085-US4-AS3、085-US4-AS4）｜证据：用户自建bug双向与复用来源保留已覆盖（同测试文件）
- [x] T006 更新模板/契约/旧字段拒绝与测试夹具；确认`tf-test-plan`现有路径最小兼容且不改调用方（覆盖场景：085-US4-AS1、085-US4-AS2、085-US4-AS5）｜证据：模板/契约/归属校验/旧字段拒绝；`test_create_case_rejects_old_source_field_project`、`test_template_dep05`、`test_contract_drift_062`；`tf-test-plan`最小字段兼容
- [x] T007 新增两个skill端到端与字段/门禁/幂等回归；跑后端全量、前端测试与构建（覆盖全部实现项）｜证据：新增两个skill端到端回归；后端全量通过；前端测试与构建通过
- [x] T008 更新`rules.py`/规则文档、`docs/RULES.md`、`docs/v1.20.x`台账与任务状态（覆盖全部实现项）｜证据：`rules.py`新增P14-P16并重生成`rules.md`；`docs/RULES.md`、`docs/v1.20.x`台账同步
- [x] T009 在`tableflow2`登记`085-AR`并记录未接入调用方/未部署边界（覆盖全部实现项）｜证据：`085-AR`已在`tableflow2`登记（确认号`f497c33d4b06`）；`v1.20.6`已建版、挂`085-AR`，前四灯`done`、`测试版本号=v1.20.6test`；第二灯用`tf-test-plan`旧字段回退跑通；未封版、未部署，`tableflow2`三来源字段迁移待统一测试前处理；1.20.7/1.20.8后续接入

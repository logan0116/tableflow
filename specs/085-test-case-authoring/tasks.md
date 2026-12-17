# 任务清单：用例创建与bug用例关联能力

- **需求**：085-AR
- **规格**：`specs/085-test-case-authoring/spec.md`
- **计划**：`specs/085-test-case-authoring/plan.md`
- **生成时间**：2026-12-17
- **生成者**：手工设计（v1.20.6 场景5）

- [ ] T001 拆分用例来源字段：`来源规格`改`来源独立需求`，新增`来源依赖需求`/`来源bug`；保留`bug.关联用例`；同步模板、契约、关系规则和归属校验（覆盖场景：085-US4-AS1、085-US4-AS2、085-US4-AS5）
- [ ] T002 新增独立skill `tf-create-case`：SKILL.md指导Agent分析spec设计场景用例；脚本校验唯一来源与版本门禁、编号、字段、批量原子、回读；不写spec/版本/run/bug关联（覆盖场景：085-US1-AS1、085-US1-AS2、085-US1-AS3、085-US1-AS4、085-US1-AS5、085-US1-AS6、085-US1-AS7、085-US1-AS8）
- [ ] T003 实现`tf-create-case`编号/字段/幂等/失败语义：自动`<来源号>-Cnn`、显式同源更新异源拒绝、优先级默认P1、无确认单/dry-run、批内失败零写入（覆盖场景：085-US2-AS1、085-US2-AS2、085-US2-AS3、085-US2-AS4、085-US2-AS5、085-US2-AS6）
- [ ] T004 新增独立skill `tf-bug-link-case`：支持多个已有case、幂等、一case多bug；只写`bug.关联用例`，不改case来源/其他bug字段；测试阶段允许（覆盖场景：085-US3-AS1、085-US3-AS2、085-US3-AS3、085-US3-AS4、085-US3-AS5、085-US3-AS6、085-US3-AS7）
- [ ] T005 验证用户自建bug双向关系与test-check复用只写bug侧：`create-case`写`case.来源bug`，`bug-link-case`写`bug.关联用例`；复用case原来源不变（覆盖场景：085-US4-AS3、085-US4-AS4）
- [ ] T006 更新模板/契约/旧字段拒绝与测试夹具；确认`tf-test-plan`现有路径最小兼容且不改调用方（覆盖场景：085-US4-AS1、085-US4-AS2、085-US4-AS5）
- [ ] T007 新增两个skill端到端与字段/门禁/幂等回归；跑后端全量、前端测试与构建（覆盖全部实现项）
- [ ] T008 更新`rules.py`/规则文档、`docs/RULES.md`、`docs/v1.20.x`台账与任务状态（覆盖全部实现项）
- [ ] T009 在`tableflow2`登记`085-AR`并记录未接入调用方/未部署边界（覆盖全部实现项）

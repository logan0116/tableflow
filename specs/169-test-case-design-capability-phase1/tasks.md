# 任务清单：测试用例设计能力专项第一阶段（提升 tf-create-case）

- **需求**：169-AR
- **规格**：`specs/169-test-case-design-capability-phase1/spec.md`
- **计划**：`specs/169-test-case-design-capability-phase1/plan.md`
- **生成时间**：2026-12-22
- **生成者**：tf-dev-implement

- [x] T001 实现 US1 标准用例设计流程与方法覆盖（覆盖场景：169-US1-AS1、169-US1-AS2、169-US1-AS3、169-US1-AS4）｜证据：`skills/tf-create-case/SKILL.md`、`references/test-case-design-method.md`、`references/test-agent-design-prompt.md` 及 `docs/product/` 同步九步流程/八类方法/预期八要素/高风险反向清单/四类验收案例；`backend/tests/test_case_design_169.py` 文档测试通过。
- [x] T002 实现 US2 空泛预期结果硬拒绝与分级警告（覆盖场景：169-US2-AS1、169-US2-AS2、169-US2-AS3、169-US2-AS4）｜证据：`skills/tf-create-case/scripts/tf_create_case.py` 实现空泛预期硬拒绝零写入、批量原子定位、具体预期不误拒、历史不回溯局部更新、缺失前置条件/完全重复/近似重复分级警告不阻断；`backend/tests/test_case_design_169.py` 与 `test_skill_tf_case_085.py` 通过。
- [x] T003 实现 US3 字段契约兼容与测试夹具同步（覆盖场景：169-US3-AS1、169-US3-AS2、169-US3-AS3）｜证据：未新增业务表/必填字段/契约；`test_skill_tf_case_085.py`、`test_skill_tf_register_086.py` 及用例夹具空泛预期已改为具体可判定断言；旧契约/历史兼容测试通过。
- [x] T004 实现 US4 确定性校验边界、回归与独立设计验收（覆盖场景：169-US4-AS1、169-US4-AS2、169-US4-AS3、169-US4-AS4）｜证据：职责边界/无未确认门禁写入 SKILL 与方法规范；新增 R-CASE-169-001~015 并生成 `docs/RULES.md`；`test_case_design_169.py` 与既有回归、文档标记分别覆盖；开发自动化测试与测试 Agent 独立设计证据在 verify-summary 分列。
- [x] T005 补齐单元测试（覆盖上述全部实现项）｜证据：新增 `backend/tests/test_case_design_169.py` 6 项测试及 17 项关联技能回归通过，覆盖硬拒绝、批量原子、具体预期、历史兼容、分级警告、文档/验收案例；既有技能 e2e 夹具同步。
- [x] T006 更新文档与契约引用（如涉及）｜证据：`docs/rules/current/objects/case.yaml` 新增 R-CASE-169-001~015、`docs/proposals/rules-id-map.yaml` 登记、`docs/RULES.md` 重新生成；`docs/README.md` 增加方法规范/提示词入口；技能两处安装及 MANIFEST 校验同步。
- [x] T007 跑通全量测试并记录结果｜证据：后端全量 pytest、ruff、契约/漂移/规则/技能字段/规则文档检查、前端 tsc/test/build 结果记录于 `release/_ops-8090-tableflow2-v12326/verify-summary.md`（区分开发自动化测试与测试 Agent 独立设计样例）。

# 实现计划：测试用例设计能力专项第一阶段（提升 tf-create-case）

- **需求**：169-AR
- **规格**：`specs/169-test-case-design-capability-phase1/spec.md`
- **生成时间**：2026-12-22
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 标准用例设计流程与方法覆盖（P0）

- 覆盖场景：169-US1-AS1、169-US1-AS2、169-US1-AS3、169-US1-AS4
- 实现要点：更新 `skills/tf-create-case/SKILL.md` 并新增 `skills/tf-create-case/references/test-case-design-method.md`、`test-agent-design-prompt.md`（同步 `docs/product/` 与 `docs/README.md` 入口）：完整给出九步标准流程及每步输入/判断/产出；逐项说明等价类划分、边界值分析、决策表、状态迁移、业务场景串联、异常恢复、数据一致性、探索性测试八类方法的适用条件、选择问题与示例；给出应变化/必须保持不变/关联对象/计算结果/历史事实/下游业务/失败原子性/幂等八类预期结果细则、标准用例模板与正反例；提供越权/非法输入、边界异常、失败原子性与回滚、幂等重复、历史与下游影响的高风险反向思考清单；提供清单调整、缺陷处置决策表、跨版本进度、界面实际可用性四类验收案例（方法、具体预期、正反例、复用/缺口复核）。
- 影响面：`skills/tf-create-case/SKILL.md`、`skills/tf-create-case/references/*`、`docs/product/test-case-design-method.md`、`docs/product/test-agent-design-prompt.md`、`docs/README.md`。
- 验证方式：`backend/tests/test_case_design_169.py::test_169_docs_cover_nine_steps_eight_methods_expected_dimensions_risk_and_cases` 校验关键流程/方法/预期/风险/案例/正反例/文档入口与副本一致；C01~C04、C13、C17 文档核对。

### US2 空泛预期结果硬拒绝与分级警告（P0）

- 覆盖场景：169-US2-AS1、169-US2-AS2、169-US2-AS3、169-US2-AS4
- 实现要点：`skills/tf-create-case/scripts/tf_create_case.py` 新增确定性校验：`is_vague_expect` 识别空/空白/纯标点/已确认空泛短语及组合，写入前硬拒绝并给出预期结果不具体/可观察对象与判定依据原因，批量任一项空泛整批零写入并定位条目；具体可观察预期、长文本/业务术语及“具体+轻微泛化措辞”不误拒；历史存量空泛预期读取与未提交预期结果的局部更新（标题/步骤/前置条件/优先级，可省略来源沿用旧来源）不回溯、不改写旧预期，显式提交新空泛拒绝、改为具体允许；前置条件缺失输出中等级警告、完全重复高等级警告、近似重复低等级警告（含 `warnings` 的 code/level/severity/message/index/case_id/字段或重复目标），同批内重复/近似同样警告，所有警告不阻断、不入 errors；既有来源唯一且存在、优先级、编号/必需字段校验保持。
- 影响面：`skills/tf-create-case/scripts/tf_create_case.py`、`skills/tf-create-case/SKILL.md`。
- 验证方式：`backend/tests/test_case_design_169.py` 的 vague/具体/历史/警告/边界单元用例与 `backend/tests/test_skill_tf_case_085.py`、`test_skill_tf_register_086.py` 回归通过。

### US3 字段契约兼容与测试夹具同步（P1）

- 覆盖场景：169-US3-AS1、169-US3-AS2、169-US3-AS3
- 实现要点：仅沿用现有用例字段，不新增业务表/必填字段/契约，旧契约/历史项目兼容且不回溯、不静默迁移或补写；更新既有测试夹具中的空泛预期（`结果正确/回归通过/不再复现/预期/预期结果/e` 等）为具体可观察、可判定断言，保留原测试断言与来源/优先级语义；保留历史空泛预期读取/局部更新兼容说明。
- 影响面：`skills/tf-create-case/SKILL.md`、`backend/tests/test_skill_tf_case_085.py`、`backend/tests/test_skill_tf_register_086.py` 及其他用例夹具测试文件。
- 验证方式：夹具扫描无空泛预期残留；`test_skill_tf_case_085.py`、`test_skill_tf_register_086.py`、`test_case_design_169.py` 与全量后端回归通过。

### US4 确定性校验边界、回归与独立设计验收（P1）

- 覆盖场景：169-US4-AS1、169-US4-AS2、169-US4-AS3、169-US4-AS4
- 实现要点：文档与 SKILL 明确 Agent 负责业务理解/实体角色状态/规则提取/方法选择/高风险判断/具体断言，脚本仅执行已确认确定性校验，不新增其他硬拒绝或门禁；规则源新增 `R-CASE-169-001~015` 并登记 ID 映射、重新生成 `docs/RULES.md`；新增 `backend/tests/test_case_design_169.py` 覆盖硬拒绝零写入/批量原子、具体预期通过、历史不回溯/无关更新/改具体、三种分级警告与同批警告、文档/案例/职责边界；同步已安装技能与 `MANIFEST.sha256`；证据区分开发自动化测试结果与测试 Agent 独立设计样例。
- 影响面：`docs/rules/current/objects/case.yaml`、`docs/proposals/rules-id-map.yaml`、`docs/RULES.md`、`backend/tests/test_case_design_169.py`、`skills/` 与已安装 `.dsh/skills`/`~/.dsh/skills`。
- 验证方式：专项与全量后端 pytest、ruff、契约/漂移/规则/技能字段/规则文档静态检查、前端 tsc/test/build；结果记录于 `release/_ops-8090-tableflow2-v12326/verify-summary.md`。

## 验证

- 单测范围：`backend/tests/test_case_design_169.py`、`test_skill_tf_case_085.py`、`test_skill_tf_register_086.py` 及既有 148/146/152/118/142 等回归。
- 验证命令：`backend/.venv/bin/python -m pytest -q`、ruff、`check_contracts.py`、`check_contract_drift.py`、`check_skill_fields.py --strict`、`check_rules.py`、`build_rules_doc.py --check` 与前端 `npx tsc --noEmit && npm test && npm run build`。
- 结论：实现与专项回归通过；全量后端、静态检查及前端测试构建结果记录于 `release/_ops-8090-tableflow2-v12326/verify-summary.md`（开发自动化测试结果与测试 Agent 独立设计样例分别标注）。

# 实现计划：用例创建与bug用例关联能力

- **需求**：085-AR
- **规格**：`specs/085-test-case-authoring/spec.md`
- **生成时间**：2026-12-17
- **基线修订**：首次
- **生成者**：手工设计（v1.20.6 场景5）

## 实现项

### US1 Agent按技能说明创建场景用例（P1）

- 覆盖场景：085-US1-AS1、085-US1-AS2、085-US1-AS3、085-US1-AS4、085-US1-AS5、085-US1-AS6、085-US1-AS7、085-US1-AS8（085 US1场景已按用例与版本解耦更新）
- 实现要点：
  - 新增独立skill `tf-create-case`（`SKILL.md` + 脚本）；说明要求Agent分析spec/用户故事/场景并设计用例；
  - 脚本校验唯一来源、来源存在、编号、批量原子、回读；不写spec/版本/run/bug关联；
  - 用例资产与版本解耦：只校验来源唯一且存在；不检查来源关联版本/第四灯；
  - 自动编号`<来源号>-Cnn`、显式用例号幂等更新、同号异源拒绝。
- 影响面：`skills/tf-create-case/SKILL.md`、`skills/tf-create-case/scripts/tf_create_case.py`、`backend/src/tableflow/write_service.py`（case归属校验）
- 验证方式：独立skill端到端测试；来源/门禁/编号/字段/批量原子/不写spec验证。

### US2 用例编号与字段记录（P1）

- 覆盖场景：085-US2-AS1、085-US2-AS2、085-US2-AS3、085-US2-AS4、085-US2-AS5、085-US2-AS6
- 实现要点：
  - 字段：用例号、用例名、来源三选一、前置条件、操作步骤、预期结果、优先级（默认P1）；
  - 同号同源更新、异源拒绝；批内任一失败零写入；dry-run预览；无确认单。
- 影响面：`tf_create_case.py`、`skills/tf-create-case/SKILL.md`
- 验证方式：字段回读、自动/显式编号、幂等、批量失败零写入。

### US3 bug关联已有用例（P1）

- 覆盖场景：085-US3-AS1、085-US3-AS2、085-US3-AS3、085-US3-AS4、085-US3-AS5、085-US3-AS6、085-US3-AS7
- 实现要点：
  - 新增独立skill `tf-bug-link-case`；输入bug与一个或多个已有case；
  - 只追加`bug.关联用例`，多case支持、重复幂等、一case多bug允许；不写case来源字段/不改其他bug字段；
  - 测试阶段可用；不建run/版本关系；版本清单冻结留1.20.8。
- 影响面：`skills/tf-bug-link-case/SKILL.md`、`skills/tf-bug-link-case/scripts/tf_bug_link_case.py`
- 验证方式：独立skill端到端测试；多case/多bug/幂等/仅bug侧写入/测试阶段调用。

### US4 用例来源字段拆分与旧字段处置（P1）

- 覆盖场景：085-US4-AS1、085-US4-AS2、085-US4-AS3、085-US4-AS4、085-US4-AS5
- 实现要点：
  - 用例表`来源规格`改为`来源独立需求`，新增`来源依赖需求`（dep）与`来源bug`（bug）；`bug.关联用例`保留；
  - 更新模板、契约、关系方向规则与`_check_case_ownership`等校验；旧字段项目明确拒绝并提示升级；
  - 测试夹具同步；`tf-test-plan`现有派生路径的最小字段兼容（版本关联仍在1.20.8）。
- 影响面：`data/template_board5.py`、`specs/019-test-contract/board@5.yaml`、`board@6.yaml`、`backend/src/tableflow/write_service.py`、`board_rules.py`、`backend/scripts/check_board.py`、相关测试夹具
- 验证方式：字段/契约校验、旧字段拒绝提示、双字段场景测试。

## 验证

- 单测范围：两个skill独立端到端；用例来源/门禁/编号/批量/幂等；bug关联多case/多bug/测试阶段；模板/契约/归属校验；既有全量回归。
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`；`cd frontend && npm test && npm run build`。
- 新增测试（建议）：`test_skill_tf_create_case_085.py`、`test_skill_tf_bug_link_case_085.py`、`test_case_source_fields_085.py`。
- 说明：1.20.6不接`tf-register`/`tf-test-plan`，不做版本用例关联、run；1.20.7/1.20.8分别接入。

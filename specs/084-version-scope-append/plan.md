# 实现计划：向已有版本追加范围（需求与历史bug）

- **需求**：084-AR
- **规格**：`specs/084-version-scope-append/spec.md`
- **生成时间**：2026-12-17
- **基线修订**：首次
- **生成者**：手工设计（v1.20.5 场景4）

## 实现项

### US1 已有版本追加范围并退回第一灯（P1）

- 覆盖场景：084-US1-AS1、084-US1-AS2、084-US1-AS3、084-US1-AS4、084-US1-AS5、084-US1-AS6
- 实现要点：
  - 新增受管追加后端命令：校验版本状态、需求/bug、开发责任与连通性；把新增关系与退灯放在同一事务；
  - 有新增项时把`版本需求设计`、`测试设计`、`开发`、`开发验收`重置为`todo`；保留`测试用例`和run行；
  - `tf-dev-plan`对已有版本+列表改为追加，追加后同一次调用重推第一灯；不带列表保持原逻辑；
  - 全部项已存在时不重复退灯，仍重推第一灯。
- 影响面：`backend/src/tableflow/version_scope.py`（新）、`app.py`、`init_flow.py`、`write_service.py`、`contract_binding.py`、`skills/tf-dev-plan/scripts/tf_dev_plan.py`、`skills/tf-dev-plan/SKILL.md`
- 验证方式：新增版本追加、退灯重置、第一灯成功/失败、已有用例保留、幂等重试测试。

### US2 新需求经tf-register登记（P1）

- 覆盖场景：084-US2-AS1、084-US2-AS2、084-US2-AS3、084-US2-AS4、084-US2-AS5
- 实现要点：
  - 复用`tf_register.build_plan/apply_plan`；预览未确认不追加、不退灯；
  - 登记成功后用返回ID追加；登记失败不写版本；追加失败保留已登记需求；第一灯失败保留关系与退灯。
- 影响面：`skills/tf-dev-plan/scripts/tf_dev_plan.py`
- 验证方式：新需求预览/确认、混合追加、登记失败、追加失败、第一灯失败重试。

### US3 追加窗口与状态门禁（P1）

- 覆盖场景：084-US3-AS1、084-US3-AS2、084-US3-AS3、084-US3-AS4、084-US3-AS5
- 实现要点：
  - 版本必须`planned`；`测试`/`测试验收`必须为`todo`；`开发验收!=done`；存在交付/已封版拒绝；
  - 允许`开发验收`为`todo`/`doing`/`failed`；`released`/`dropped`拒绝。
- 影响面：`backend/src/tableflow/version_scope.py`、`skills/tf-dev-plan/scripts/tf_dev_plan.py`
- 验证方式：各状态门禁测试，含`开发验收=failed`允许、`done`/测试灯非todo/封版拒绝。

### US4 历史bug与需求校验（P1）

- 覆盖场景：084-US4-AS1、084-US4-AS2、084-US4-AS3、084-US4-AS4、084-US4-AS5
- 实现要点：
  - bug存在、状态只允许`open`/`fixing`；发现版本非空、存在且语义版本严格早于目标版本；不改bug字段；
  - 需求存在、不被他版持有、输入不重复；C1/C2由引擎复核；
  - 任何校验失败零写入。
- 影响面：`backend/src/tableflow/version_scope.py`、`board_rules.py`（复用/补充历史版本判定）
- 验证方式：发现版本=目标/未来/缺失/不可解析、bug状态、未知需求/他版需求/重复输入、回读bug未改。

### US5 已有用例与run记录保留（P1）

- 覆盖场景：084-US5-AS1、084-US5-AS2、084-US5-AS3
- 实现要点：
  - 追加事务只改版本关系与开发侧节点，不动`测试用例`关系、run行、测试灯；
  - 追加后重跑`tf-test-plan`保持幂等。
- 影响面：`backend/src/tableflow/version_scope.py`
- 验证方式：第二灯完成后追加，断言case/run数量与内容不变、测试/测试验收仍todo。

## 验证

- 单测范围：后端追加命令/状态门禁/事务/历史bug校验；`tf-dev-plan`追加、新需求、幂等与失败路径；旧全量回归。
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`；`cd frontend && npm test && npm run build`。
- 新增测试（建议）：`test_version_scope_append_084.py`、`test_skill_tf_dev_plan_append_084.py`。
- 说明：本版不实现测试Agent选择、测试阶段后回退/封版后回退、旧数据迁移。

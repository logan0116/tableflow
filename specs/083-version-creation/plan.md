# 实现计划：版本创建与开发责任

- **需求**：083-AR
- **规格**：`specs/083-version-creation/spec.md`
- **生成时间**：2026-12-17
- **基线修订**：首次
- **生成者**：手工设计（v1.20.4 场景3）

## 实现项

### US1 开发Agent创建版本与开发责任（P1）

- 覆盖场景：083-US1-AS1、083-US1-AS2、083-US1-AS3、083-US1-AS4、083-US1-AS5、083-US1-AS6
- 实现要点：
  - 新增受管后端版本创建命令，在单事务内写版本行、开发责任和入口；创建者为当前开发Agent；
  - 校验项目为受管项目、执行主体为开发Agent、已完成联测、拥有唯一有效入口；
  - 创建时六灯全`todo`、发布状态`planned`，不写测试责任；
  - 版本号必须显式给出，缺失返回“请向用户确认版本号”，不自动生成；版本已存在时不重复创建；
  - 修改受管阶段的职责判定：第1至4灯只要求开发责任有效；第5、6灯要求测试责任，未选择时明确拒绝；
  - 旧`version_delegations`成对委派不再参与新版本创建；新版本只有创建者开发责任。
- 影响面：`backend/src/tableflow/app.py`、`write_service.py`、`init_flow.py`、`version_stage.py`、`skills/tf-dev-plan/scripts/tf_dev_plan.py`、`skills/tf-dev-plan/SKILL.md`
- 验证方式：新建受管项目端到端测试；非开发/未联测/多入口/非受管拒绝；版本已存在不重复；第5、6灯拒绝。

### US2 带已登记需求和历史bug创建版本（P1）

- 覆盖场景：083-US2-AS1、083-US2-AS2、083-US2-AS3、083-US2-AS4、083-US2-AS5
- 实现要点：
  - `tf-dev-plan`支持挂接已登记独立需求、依赖需求、历史bug；版本创建命令校验ID存在、需求未被他版持有、bug发现版本不等于目标版本；
  - 版本行、开发责任、需求/bug关联在同一后端事务内完成；任一项失败零写入；
  - 带列表创建后按现有规则校验第一灯；通过则`版本需求设计=done`，失败保留版本和挂接、第一灯保持`todo`并返回原因；
  - 空版本只创建，不推第一灯；已有版本带列表拒绝。
- 影响面：`backend/src/tableflow/write_service.py`、`init_flow.py`、`board_rules.py`、`skills/tf-dev-plan/scripts/tf_dev_plan.py`
- 验证方式：空版本/带列表/已有版本带列表；需求归属校验、bug发现版本校验；第一灯成功与失败路径；事务回滚测试。

### US3 新需求经tf-register登记后挂入版本（P1）

- 覆盖场景：083-US3-AS1、083-US3-AS2、083-US3-AS3、083-US3-AS4、083-US3-AS5
- 实现要点：
  - `tf-dev-plan`接收新需求项时调用`tf-register`的登记接口；展示、确认、确认号、写入和失败语义全部由`tf-register`负责；
  - `tf-dev-plan`不生成第二张确认单或自己的确认号，登记成功后使用返回的新需求ID继续建版挂接；
  - 新需求登记失败不创建版本；登记成功而版本创建失败时，新需求保留为已登记未挂版本并报告；
  - 支持与已登记需求、历史bug混合输入；不产生新需求行的`in_place`/`out_of_board`不伪造挂接ID。
- 影响面：`skills/tf-dev-plan/scripts/tf_dev_plan.py`、`skills/tf-register/scripts/tf_register.py`（复用现有`build_plan`/`apply_plan`）、`skills/tf-dev-plan/SKILL.md`
- 验证方式：新需求登记+版本创建；登记失败不建版；版本创建失败不丢登记；混合输入；新需求确认仍属于`tf-register`。

### US4 旧接口清退（P1）

- 覆盖场景：083-US4-AS1、083-US4-AS2、083-US4-AS3、083-US4-AS4、083-US4-AS5
- 实现要点：
  - 删除`tf-init project`/`version`/`drill`；保留`onboard`/`connect`，`connect`仅受管项目；
  - 删除旧`/init/version`、`/init/drills`接口和旧成对委派/演练写入；
  - 删除`X-Agent-Id`回退、`TABLEFLOW_AUTH_MODE=legacy`；所有Agent写要求有效API Key；
  - 删除`managed_pilot=false`放行分支、旧默认开发/验收对、旧演练兼容和旧版本成对委派兼容；
  - 通用行写不得创建版本；旧兼容测试、技能说明和文档同步清理；
  - 旧项目/旧数据不兼容，迁移另行讨论；测试使用受管项目。
- 影响面：`skills/tf-init/scripts/tf_init.py`、`skills/tf-init/SKILL.md`、`backend/src/tableflow/auth.py`、`app.py`、`init_flow.py`、`write_service.py`、旧测试与前端拓扑视图
- 验证方式：旧CLI/旧路由不存在或拒绝；无Key/仅`X-Agent-Id`写拒绝；旧项目不进入新流程；通用版本行写入拒绝；旧测试替换/删除。

## 验证

- 单测范围：版本创建、权限与责任、需求/bug挂接、新需求委托登记、旧接口清退、旧测试迁移。
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`；`cd frontend && npm test && npm run build`。
- 新增测试（建议）：`test_version_create_083.py`、`test_skill_tf_dev_plan_083.py`、`test_legacy_interfaces_removed_083.py`。
- 说明：本版不实现测试Agent选择，新版本只能推进前四灯；第5、6灯验收和B测试入口由后续场景补齐。

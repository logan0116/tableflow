# 实现计划：后继承接与零传话复验

- **需求**：076-AR
- **规格**：`specs/076-successor/spec.md`
- **配套变更单**：DEP-18-BR（影响 055/033/057/063/068）
- **基线修订**：首次（v1.11.0）
- **实现者**：agent-a-dev

## 实现项

### US1 保留失败并指定后继（P1）

- 覆盖场景：076-US1-AS1、076-US1-AS2、076-US1-AS3
- 实现要点：
  - 新增 `successor_flow.py` 与 `successor_links`：075 确认缺陷同事务调用 `ensure_successor`，按同线首个 planned 且无交付的可编辑版本选择后继；无则自动建立六灯全 todo 的修复草案（带承接缺陷与变更说明）并绑定唯一派修任务；重放复用同一链接，不重复建版。
  - 修复待办 materials 增加 `successor` 块（后继版本、链接、继承范围摘要），A 从 `tf-work next` 可取；不修改原版否决、原交付清单与失败历史；其他实测仍可继续追加。
  - 环境阻塞入口不建后继版本。下一编号已封版/已发布时跳过，选择首个可编辑后继；已封受影响版本只记录影响核查，不修改其交付。
  - 若后继已有计划范围，保留派修并记录范围冲突（不覆盖原计划）；同一后继可承接多个缺陷，各自独立链接与原反例。
- 影响面：`backend/src/tableflow/successor_flow.py`、`journey_flow.py`、`db.py`、`app.py`、`skills/tf-test-implement/scripts/tf_journey.py`、`backend/tests/test_successor_076.py`。
- 验证方式：`test_successor_076.py` 覆盖自动建草案/绑定/原版保持、阻塞不建版、已封下一编号跳过并保留其交付；全量 pytest。

### US2 在新版本证明修复（P1）

- 覆盖场景：076-US2-AS1、076-US2-AS2、076-US2-AS3
- 实现要点：
  - `inheritance` 记录来源交付/版本/摘要、未发需求、原最低清单与用例快照、原反例（失败与独立尝试）、适用回归、排除项与已封受影响版本；后继封版清单与唯一验收待办携带继承信息；不把原需求重复挂入后继首次需求。
  - 后继 B 实测通过并绑定原反例（`verifies_attempt_id` 或原用例）后，链接记录 `verified`；后继发布前检查承接链接均已复验；发布成功后链接 `released` 并关闭缺陷、写解决版本。已验证待发布与发布后关闭分开；后继开发验收允许承接缺陷 `verifying`（版本闸门补丁）。
  - 已发布版本的新故障仅追加风险、后继责任与部署/回滚/后续回执（`deployments` 接口与 `deployment_receipts`），原发布事件、清单与成品不变；实际回滚独立回执。
  - `tf_journey.py` 扩展后继复验标记、继承/后继/部署读取与部署回执追加；文档同步。
- 影响面：`successor_flow.py`、`delivery_flow.py`（封版继承、发布门禁与关闭）、`version_stage.py`（承接缺陷待验）、`journey_flow.py`（发布后风险追加与复验标记）、`app.py`、`skills/tf-test-implement`、`specs/*` DEP-18 增补。
- 验证方式：`test_successor_076.py` 覆盖继承 X/Y 与原对照、后继复验→发布关闭、发布后风险/回滚回执；全量 pytest。

## 验证

- 单测范围：`backend/tests/test_successor_076.py`（6 条）以及全量 pytest。
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：后端全量 638 passed（`release/_a-v190/tests_076_full.out`）；076 专项 6 条通过。

# 实现计划：测试Agent选版与测试实施run生成

- **需求**：090-AR
- **规格**：`specs/090-test-implement/spec.md`
- **生成时间**：2026-12-17
- **基线修订**：首次
- **生成者**：手工设计（v1.20.11）

## 实现项

### US1 测试Agent选版（P1）

- 覆盖场景：090-US1-AS1、090-US1-AS2、090-US1-AS3、090-US1-AS4
- 实现要点：后端`version_test.select_test_agent`+路由`POST /api/agent/projects/{p}/versions/{v}/test-agent`；校验角色/入口/联测/前四灯/planned/未封存/未选/非贡献者；写`version_delegations`修订`source=test_select`；同一Agent幂等、换人拒绝；不写节点/不封版/不改测试版本号。
- 技能：`tf-test-implement --select`（dry-run本地预检；apply调用领域命令）。
- 验证：`test_version_test_select_090.py::test_test_agent_selects_version_only_after_four_lights_and_idempotent`。

### US2 从闭合用例清单生成run（P1）

- 覆盖场景：090-US2-AS1、090-US2-AS2、090-US2-AS3、090-US2-AS4
- 实现要点：后端`version_test.materialize_test_runs`+路由`POST .../test-runs`；校验当前测试Agent/前四灯/planned/未完成测试验收；从`版本.用例清单`补齐run并追加`版本.测试用例`；幂等；extra run报告不删；缺用例拒绝。
- 技能：执行模式受管时先校验已选测试Agent并调用`test-runs`；未受管项目保持旧行为。
- 验证：`test_materialize_runs_from_closed_manifest_idempotent_and_no_seal`。

### US3 测试实施执行与第五灯（P1）

- 覆盖场景：090-US3-AS1、090-US3-AS2、090-US3-AS3、090-US3-AS4
- 实现要点：沿用现有run写入/证据/第5灯；受管未选测试Agent拒绝；不封版/不建交付/不改测试验收；073/075/076不变。
- 验证：既有`test_skill_e2e_083.py`、`test_skill_e2e_090.py`、`test_version_test_select_090.py`及后端全量。

## 验证

- 后端全量：后端全量758 passed。
- 新增测试：`backend/tests/test_version_test_select_090.py`（2项）。
- 前端无改动。
- 规则：P23/P24，规则总数38；`rules.md`重生成。

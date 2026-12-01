# 实现计划：版本与用例的归属约束

- **需求**：055-AR
- **规格**：`specs/055-scope-ownership/spec.md`
- **生成时间**：2026-12-01
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 空版本不能推进（P1）

- 覆盖场景：055-US1-AS1、055-US1-AS2、055-US1-AS3
- 实现要点：`tf-dev-plan` 的范围判定从「需求、变更单、缺陷、执行记录四项任一」收紧为「需求、变更单、缺陷三项任一」；执行记录只出现在报告描述里，并注明「不作为范围依据」。失败信息改为「未关联任何需求（独立需求或变更单）或缺陷」。
- 影响面：`skills/tableflow/scripts/tf_dev_plan.py`。
- 验证方式：e2e `test_s4_regression_only_version_requires_work` 断言只挂执行记录的版本被拒。

### US2 只为测试的版本也要有需求（P1）

- 覆盖场景：055-US2-AS1、055-US2-AS2、055-US2-AS3
- 实现要点：`tf-dev-implement` 的修复/回归分支同样去掉执行记录：「已关联缺陷或变更单」才放行，执行记录只在描述里出现。口径与第1节点一致，避免前一节点拦、后一节点放。
- 影响面：`skills/tableflow/scripts/tf_dev_implement.py`。
- 验证方式：e2e `test_regression_only_version_rejected_at_dev_node` 断言第三节点拒绝纯执行记录版本。

### US3 用例必须关联需求或缺陷（P1）

- 覆盖场景：055-US3-AS1、055-US3-AS2、055-US3-AS3
- 实现要点：用例表「来源规格」去掉 `required` 约束（保留 `relation_must_exist`），允许先建用例后补归属；契约新增 `case_ownership`：归属为「关联独立需求」或「被缺陷验证用例引用」，二者至少其一，用例进入版本执行清单时必须满足。既有派生路径天然满足：从规格派生的用例有关联，缺陷纳入的用例被缺陷引用。
- 影响面：用例表字段约束、`specs/019-test-contract/board@5.yaml`。
- 验证方式：字段 `options.constraints` 回读不含 `required`；契约 yaml 解析后含 `case_ownership`。

## 验证

- 单测范围：两条 e2e 改写（083 S4、090 第三节点），全量 490 通过。
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：490 通过

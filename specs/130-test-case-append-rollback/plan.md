# 实现计划：测试 Agent ④前追加用例自动退灯

- **需求**：130-AR
- **规格**：`specs/130-test-case-append-rollback/spec.md`
- **基线修订**：首次

## 实现项

### US1 测试 Agent ④前追加用例由服务端事务内自动退灯（P1）

- 覆盖场景：130-US1-AS1、130-US1-AS2、130-US1-AS3、130-US1-AS4
- 实现要点：`write_service._manifest_rollback_plan` 对 board@8 版本表检测测试 Agent 对 `用例清单` 的实际集合变化：在 `planned`、未封版、④开发验收未 done 时由服务端派生把「开发」「开发验收」置回 `todo`，②「测试设计」不变；重复/无集合变化（含顺序变化）不退灯；④ done 或封版沿用清单冻结拒绝；原清单、run 与证据不删除，派生字段随同一次写入记录业务变更与审计。`identity.validate_row_write` 增加服务端派生退灯白名单，仍拒绝测试 Agent 直接提交开发灯字段。
- 影响面：`backend/src/tableflow/write_service.py`、`backend/src/tableflow/identity.py`、`skills/tf-test-plan/scripts/tf_test_plan.py`、`skills/tf-test-plan/SKILL.md`。
- 验证方式：`backend/tests/test_case_append_rollback_130.py`、评审 `design.py`、`backend/tests/test_skill_test_plan_087.py`、全量测试。

### US2 角色边界、审计与兼容不变（P1）

- 覆盖场景：130-US2-AS1、130-US2-AS2、130-US2-AS3、130-US2-AS4
- 实现要点：测试 Agent 直接 PATCH 开发/开发验收灯位或清单请求夹带灯位字段一律 403 零写入；开发 Key 修改清单 403 零写入；非当前测试责任主体由既有 identity 委派校验拒绝；清单变化、派生退灯、计算重算、业务变更与审计同事务回滚/提交；`tf-test-plan` 在身份项目只提交清单/②灯位，不发送开发灯字段，旧契约保持原提交兼容路径并同步说明。
- 影响面：`backend/src/tableflow/write_service.py`、`backend/src/tableflow/identity.py`、`skills/tf-test-plan/scripts/tf_test_plan.py`、`docs/rules/current/process/stages.yaml`、`docs/RULES.md`。
- 验证方式：`backend/tests/test_case_append_rollback_130.py`、`backend/tests/test_orchestration_manifest_115_116.py`、评审 `design.py`、契约/规则/技能字段检查与全量测试。

## 验证

- 单测范围：`backend/tests/test_case_append_rollback_130.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

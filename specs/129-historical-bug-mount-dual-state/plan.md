# 实现计划：历史 Bug 挂修复版服务端双状态适配

- **需求**：129-AR
- **规格**：`specs/129-historical-bug-mount-dual-state/spec.md`
- **基线修订**：首次

## 实现项

### US1 board@8 双状态历史缺陷可挂修复版（P1）

- 覆盖场景：129-US1-AS1、129-US1-AS2、129-US1-AS3、129-US1-AS4
- 实现要点：`version_numbering.historical_bug_problems` 按缺陷表实际字段自适应：存在开发状态/测试状态时按 board@8 双状态判定，测试 `passed`/有效 `na` 视为测试已关闭，开发 `rejected`/`dropped` 视为不修复/放弃，开发 `done` 仅表示开发已解决、测试未关闭仍可挂；无效 `na` 拒绝并提示缺少裁决字段；缺字段或旧契约项目继续走旧「状态」`open/fixing` 判定。`version_scope` 不再要求旧「状态」字段，创建版本与范围追加共用同一校验，保留发现版本存在且严格早于目标版本与版本号规则。
- 影响面：`backend/src/tableflow/version_numbering.py`、`backend/src/tableflow/version_scope.py`、`docs/rules/current/process/plan.yaml`、`docs/rules/current/process/stages.yaml`、`docs/RULES.md`、`skills/tf-dev-plan/SKILL.md`。
- 验证方式：`backend/tests/test_historical_bug_dual_state_129.py`、`backend/tests/test_audit_p1_104.py`、`backend/tests/test_version_scope_append_084.py`、评审 `scope.py` 历史缺陷建版场景、全量测试。

### US2 纯缺陷/混合版本支持与兼容（P1）

- 覆盖场景：129-US2-AS1、129-US2-AS2、129-US2-AS3、129-US2-AS4
- 实现要点：纯缺陷版本与混合版本均经 `version_create`/`append_scope` 同一校验；挂载只写版本关系、不改缺陷字段与首次发现版本；重复追加幂等；旧契约项目缺陷表仅有旧字段时保持原 `open/fixing` 行为与错误语义；同步规则与技能说明。
- 影响面：`backend/src/tableflow/version_numbering.py`、`backend/src/tableflow/version_scope.py`、规则与技能文档。
- 验证方式：`backend/tests/test_historical_bug_dual_state_129.py`、旧契约 `backend/tests/test_audit_p1_104.py`、全量测试。

## 验证

- 单测范围：`backend/tests/test_historical_bug_dual_state_129.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

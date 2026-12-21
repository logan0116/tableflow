# 实现计划：身份项目去除旧拓扑/联测依赖

- **需求**：128-AR
- **规格**：`specs/128-identity-scope-without-legacy/spec.md`
- **基线修订**：首次

## 实现项

### US1 新身份与迁移项目建版/范围追加不再依赖旧拓扑（P1）

- 覆盖场景：128-US1-AS1、128-US1-AS2、128-US1-AS3、128-US1-AS4
- 实现要点：`version_scope._require_dev_owner` 对 `board@8/protocol@5` 身份项目使用 `identity.resolve_agent` 的角色/项目校验，不再读取 `project_inits`/`managed_pilot`/旧入口/联测；`append_scope` 跳过旧 `dev_entry` 有效入口检查并避免无 bug 追加时被旧「状态」字段提前阻断；`init_flow.validate_version_write/validate_run_write` 与测试域身份路径对身份项目跳过旧委派校验，旧契约项目保持原 P5/受管/联测校验。
- 影响面：`backend/src/tableflow/version_scope.py`、`backend/src/tableflow/init_flow.py`、`backend/src/tableflow/version_create.py`、`backend/src/tableflow/version_test.py`。
- 验证方式：`backend/tests/test_identity_scope_128.py`、`backend/tests/test_migrated_identity_validation.py`、全量测试。

### US2 身份鉴权、版本责任与兼容边界一致（P1）

- 覆盖场景：128-US2-AS1、128-US2-AS2、128-US2-AS3、128-US2-AS4
- 实现要点：身份项目建版/范围追加/测试域命令保持 Key 项目+active Agent 角色 fail-closed（缺失/无效/跨项目 401/403、测试 Key 越权 403、零写入）；全新与迁移项目委派规则一致；`lifecycle_flow._caller_identity` 对身份项目使用统一开发主体校验；旧契约项目仍受 `managed_pilot`/旧拓扑约束；同步 tf-dev-plan/tf-test-implement 技能文档。
- 影响面：`backend/src/tableflow/version_scope.py`、`backend/src/tableflow/lifecycle_flow.py`、`skills/tf-dev-plan/SKILL.md`、`skills/tf-test-implement/SKILL.md`。
- 验证方式：`backend/tests/test_identity_scope_128.py`、规则/契约/技能字段检查与全量测试。

## 验证

- 单测范围：`backend/tests/test_identity_scope_128.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

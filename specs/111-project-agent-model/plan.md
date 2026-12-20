# 实现计划：去拓扑后的项目双 Agent 与 API Key 目标模型

- **需求**：111-AR
- **规格**：`specs/111-project-agent-model/spec.md`
- **基线修订**：首次

## 实现项

### US1 新项目以双 Agent 和 API Key 组织身份（P1）

- 覆盖场景：111-US1-AS1、111-US1-AS2、111-US1-AS3
- 实现要点：新增 `project_agents` 表与目标契约 `board@8/protocol@5`；提供受控项目身份初始化与身份视图，创建开发/测试 Agent 及独立 Key，不创建设备/入口/联测记录；业务身份从 API Key 解析 project+agent+role。
- 影响面：`db.py`、`contract_binding.py`、新增 `identity.py`、`app.py` 身份接口。
- 验证方式：`backend/tests/test_identity_111_113.py`。

### US2 版本责任与旧项目兼容迁移（P1）

- 覆盖场景：111-US2-AS1、111-US2-AS2、111-US2-AS3、111-US2-AS4
- 实现要点：身份契约建版记录 `dev_agent`/`test_agent`，`dev_entry/test_entry` 为空；旧 `board@5/6/7` 数据只读不变；扩展 `project_migration` 支持迁移目标 `board@8/protocol@5`、账本与应用/回退限制，迁移时从旧 Agent 名册映射角色，歧义预检拒绝。
- 影响面：`version_create.py`、`project_migration.py`、`app.py` 管理迁移接口。
- 验证方式：身份/迁移测试与已有 `test_board7_compat_migration_107.py` 回归。

## 验证

- 单测范围：`backend/tests/test_identity_111_113.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

# 实现计划：开发/测试 Agent 动作权限矩阵与服务端校验

- **需求**：113-AR
- **规格**：`specs/113-role-permission-boundary/spec.md`
- **基线修订**：首次

## 实现项

### US1 按角色强制动作边界（P1）

- 覆盖场景：113-US1-AS1、113-US1-AS2、113-US1-AS3、113-US1-AS4
- 实现要点：`contract_binding.enforce_write` 对身份契约调用 `identity.enforce_action` 按动作/表角色拒绝越权；`write_service` 在行创建/更新接入字段级角色校验（六灯、用例、需求、缺陷关闭）；新契约拒绝无 Key/旧 X-Agent-Id，跨项目/吊销/无效 Key 返回 401/403 零写入并留失败审计。
- 影响面：`contract_binding.py`、`write_service.py`、`identity.py`、`app.py`。
- 验证方式：`backend/tests/test_identity_111_113.py`。

### US2 首次调用自动连通性记录与凭据审计（P1）

- 覆盖场景：113-US2-AS1、113-US2-AS2、113-US2-AS3、113-US2-AS4
- 实现要点：`agent_connectivity_checks` 在成功写入后按 project/agent/key/action/time 记录首次调用；换发/吊销后旧记录 valid=false、旧 Key 拒绝，新 Key 首次成功重建记录；失败写 write_audit 不写成功证明；审计/记录不落 Key 明文。
- 影响面：`identity.py`、`write_service.run_write`、管理换发 Key 接口。
- 验证方式：`backend/tests/test_identity_111_113.py`。

## 验证

- 单测范围：`backend/tests/test_identity_111_113.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

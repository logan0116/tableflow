# 任务清单：开发/测试 Agent 动作权限矩阵与服务端校验

- **需求**：113-AR
- **规格**：`specs/113-role-permission-boundary/spec.md`
- **计划**：`specs/113-role-permission-boundary/plan.md`

- [x] T001 实现 US1 按角色强制动作边界（覆盖场景：113-US1-AS1、113-US1-AS2、113-US1-AS3、113-US1-AS4）｜证据：backend/src/tableflow/identity.py enforce_action/validate_row_write、backend/tests/test_identity_111_113.py
- [x] T002 实现 US2 首次调用自动连通性记录与凭据审计（覆盖场景：113-US2-AS1、113-US2-AS2、113-US2-AS3、113-US2-AS4）｜证据：backend/src/tableflow/identity.py record_successful_call/identity_view、write_service.py
- [x] T003 补齐角色/连通性/迁移回归测试｜证据：backend/tests/test_identity_111_113.py 6 passed
- [x] T004 更新接口与管理审计实现｜证据：app.py 身份初始化/换发/迁移接口
- [x] T005 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q 全量通过（837 passed）

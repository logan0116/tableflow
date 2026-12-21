# 实现计划：空白项目四步启动就绪

- **需求**：127-AR
- **规格**：`specs/127-fresh-project-bootstrap/spec.md`
- **基线修订**：首次

## 实现项

### US1 从不存在项目初始化即可建第一版（P1）

- 覆盖场景：127-US1-AS1、127-US1-AS2、127-US1-AS3、127-US1-AS4
- 实现要点：`identity.init_identity_project` 对不存在项目创建项目、绑定 `board@8/protocol@5`，在事务内调用 `bootstrap.ensure_business_tables` 按 `template_board8` 创建六张业务表及字段，再创建开发/测试 Agent 与各自独立 Key；`identity.project_readiness` 与 `identity`/初始化响应返回契约、表/字段齐全性、Agent/Key 与缺口列表的 `ready` 就绪检查；旧契约/契约不匹配继续 `contract_mismatch` 拒绝，不静默改绑。
- 影响面：`backend/src/tableflow/bootstrap.py`、`backend/src/tableflow/identity.py`、`skills/tf-init/scripts/tf_init.py`、`skills/tf-init/SKILL.md`。
- 验证方式：`backend/tests/test_fresh_bootstrap_127.py`、P1-06 评审启动脚本、全量测试。

### US2 重复初始化、中断恢复、同名册冲突与凭据复用（P1）

- 覆盖场景：127-US2-AS1、127-US2-AS2、127-US2-AS3、127-US2-AS4
- 实现要点：初始化前置校验项目名/名册与同名角色冲突，失败零残留；同契约重复初始化复用绑定/迁移身份/Agent/有效 Key 且不回显明文；对已绑定身份项目缺表/缺字段执行模板补齐，保留已有表、字段、行数据与自有字段，并补齐新增字段默认值；`tf-init init` 输出 `readiness` 与就绪检查并在不可就绪时失败。
- 影响面：`backend/src/tableflow/identity.py`、`backend/src/tableflow/bootstrap.py`、`skills/tf-init/scripts/tf_init.py`。
- 验证方式：`backend/tests/test_fresh_bootstrap_127.py`、`backend/tests/test_startup_112.py`。

## 验证

- 单测范围：`backend/tests/test_fresh_bootstrap_127.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

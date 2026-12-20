# 实现计划：迁移绑定与写入代次保护

- **需求**：122-AR
- **规格**：`specs/122-migration-binding-epoch-guard/spec.md`
- **基线修订**：首次

## 实现项

### US1 同契约重复初始化不改写迁移身份与代次（P1）

- 覆盖场景：122-US1-AS1、122-US1-AS2、122-US1-AS3、122-US1-AS4
- 实现要点：`contract_binding.bind_identity_project` 同契约只读复用既有绑定，保留 `migration_id`/`write_epoch`；新契约首次绑定保持初始值；旧契约拒绝改绑。
- 影响面：`contract_binding.py`、`identity.py`。
- 验证方式：`backend/tests/test_review_122_123.py`。

### US2 回退校验迁移身份与业务写入历史（P1）

- 覆盖场景：122-US2-AS1、122-US2-AS2、122-US2-AS3、122-US2-AS4
- 实现要点：`project_migration.rollback_migration` 校验当前绑定 `migration_id` 与请求一致；迁移后写入阻止回退且数据完整；连续迁移/回退账本保留来源历史。
- 影响面：`project_migration.py`。
- 验证方式：迁移/回退回归与全量测试。

## 验证

- 单测范围：`backend/tests/test_review_122_123.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

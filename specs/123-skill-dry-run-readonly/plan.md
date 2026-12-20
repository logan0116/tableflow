# 实现计划：技能 dry-run 完全只读

- **需求**：123-AR
- **规格**：`specs/123-skill-dry-run-readonly/spec.md`
- **基线修订**：首次

## 实现项

### US1 测试选版预览不产生任何写入（P1）

- 覆盖场景：123-US1-AS1、123-US1-AS2、123-US1-AS3、123-US1-AS4
- 实现要点：`tf-test-plan --select` 在 POST 前处理 `--dry-run`/`--apply --dry-run`，只做只读校验与报告；正式选版/换人仍生效。
- 影响面：`skills/tf-test-plan/scripts/tf_test_plan.py`。
- 验证方式：`backend/tests/test_review_122_123.py`。

### US2 预览报告与错误语义（P1）

- 覆盖场景：123-US2-AS1、123-US2-AS2、123-US2-AS3、123-US2-AS4
- 实现要点：read-only 能力返回调用方角色用于 dry-run 角色预检（开发 Key 不伪装成功、零写入）；预览报告不产生写入/审计。
- 影响面：`app.py` capabilities 只读字段、测试技能报告。
- 验证方式：dry-run 状态快照与角色错误回归。

## 验证

- 单测范围：`backend/tests/test_review_122_123.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

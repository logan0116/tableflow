# 实现计划：跨版本挂载、显式顺延与生命周期/发布规则

- **需求**：119-AR
- **规格**：`specs/119-cross-version-carry-over/spec.md`
- **基线修订**：首次

## 实现项

### US1 显式顺延与跨版本对象挂载（P1）

- 覆盖场景：119-US1-AS1、119-US1-AS2、119-US1-AS3、119-US1-AS4
- 实现要点：新增 `version_carryovers` 表与 `carry_flow` 模块；顺延记录源/目标/对象/原因/源状态/操作者，目标版本追加对象关系，重复幂等、已闭环/无效目标/环拒绝。
- 影响面：`db.py`、`carry_flow.py`、`app.py`。
- 验证方式：`backend/tests/test_carryover_closure_119_120.py`。

### US2 生命周期/发布/关闭规则与历史追溯（P1）

- 覆盖场景：119-US2-AS1、119-US2-AS2、119-US2-AS3、119-US2-AS4
- 实现要点：发布预检与关闭检查未闭环对象需有效显式顺延；生命周期与历史证据保留；旧契约不套用新顺延门禁。
- 影响面：`dual_state.py`、`identity.py`、`version_release.py`。
- 验证方式：发布/关闭回归与全量测试。

## 验证

- 单测范围：`backend/tests/test_carryover_closure_119_120.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

# 实现计划：缺陷规则测试补齐与 R-BUG-005 流转口径确认

- **需求**：105-AR
- **规格**：`specs/105-bug-rule-tests/spec.md`
- **基线修订**：首次

## 实现项

### US1 补 6 条缺陷规则的最小回归断言（P1）

- 覆盖场景：105-US1-AS1、105-US1-AS2、105-US1-AS3、105-US1-AS4
- 实现要点：新增 `backend/tests/test_bug_rules_105.py`，以模板字段、契约字段和 API 写入覆盖 `R-BUG-003/004/005/008/009/010`；在规则记录中补齐测试引用。
- 影响面：缺陷规则测试、规则 YAML 的 tests 引用、审计矩阵。
- 验证方式：运行缺陷规则测试与规则校验。

### US2 确认 R-BUG-005 是否需要引擎强制流转校验（P1）

- 覆盖场景：105-US2-AS1、105-US2-AS2、105-US2-AS3、105-US2-AS4
- 实现要点：核对模板/写服务/现有技能流程，结论为引擎强制状态枚举与完成判据，不设独立写入期顺序状态机；在 `docs/rules/current/objects/bug.yaml` 明确口径并补测试固定该结论。
- 影响面：`docs/rules/current/objects/bug.yaml`、`docs/RULES.md`、测试。
- 验证方式：测试断言非法枚举被拒、closed 完成判据与规则口径一致。

## 验证

- 单测范围：`backend/tests/test_bug_rules_105.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

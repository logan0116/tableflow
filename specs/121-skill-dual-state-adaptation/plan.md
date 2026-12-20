# 实现计划：技能脚本双状态与新契约自适应更新

- **需求**：121-AR
- **规格**：`specs/121-skill-dual-state-adaptation/spec.md`
- **基线修订**：首次

## 实现项

### US1 技能按契约自适应字段与状态（P1）

- 覆盖场景：121-US1-AS1、121-US1-AS2、121-US1-AS3、121-US1-AS4、121-US1-AS5
- 实现要点：在技能脚本中按表实际字段选择旧契约字段/board@8 `开发状态`/`测试状态`；开发技能只写开发状态不写测试状态；检查技能按开发状态判据；生命周期/登记技能适配 dual 状态并兼容旧契约。
- 影响面：`skills/tf-dev-plan/tf-dev-implement/tf-dev-check/tf-lifecycle/tf-register` 脚本。
- 验证方式：`backend/tests/test_skill_dual_state_121.py`。

### US2 board@8 技能端到端回归与旧契约兼容（P1）

- 覆盖场景：121-US2-AS1、121-US2-AS2、121-US2-AS3、121-US2-AS4
- 实现要点：补 board@8 双状态项目技能 e2e 测试（登记/开发/检查/生命周期）与旧契约技能回归；静态检查与全量测试通过。
- 影响面：技能脚本、测试夹具、验证证据。
- 验证方式：技能端到端测试 + 全量后端测试。

## 验证

- 单测范围：`backend/tests/test_skill_dual_state_121.py` 与既有技能测试
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

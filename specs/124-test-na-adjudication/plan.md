# 实现计划：测试不适用（na）裁决与验收门禁

- **需求**：124-AR
- **规格**：`specs/124-test-na-adjudication/spec.md`
- **基线修订**：首次

## 实现项

### US1 na 必须提供本次理由、裁决人与测试证据（P1）

- 覆盖场景：124-US1-AS1、124-US1-AS2、124-US1-AS3、124-US1-AS4
- 实现要点：`board@8.yaml` 与 `template_board8.py` 为独立需求/依赖需求/缺陷三表增加「测试不适用理由」「测试裁决人」「测试证据」字段；`dual_state.na_missing_fields` 只认本次三字段非空，历史复现证据、开发证据、剩余事项、阶段证据不得充数；`project_migration` 迁移到 board@8 时补字段并为历史 na 写入明确裁决来源，回退时清理新增字段并恢复旧 schema；旧契约项目保持原行为。
- 影响面：`docs/rules/contracts/board@8.yaml`、`data/template_board8.py`、`backend/src/tableflow/dual_state.py`、`backend/src/tableflow/project_migration.py`。
- 验证方式：`backend/tests/test_na_adjudication_124.py`、`backend/tests/test_dual_state_117_118.py`、契约/模板漂移检查与全量测试。

### US2 写入、⑥测试验收、发布预检与正式发布判定一致（P1）

- 覆盖场景：124-US2-AS1、124-US2-AS2、124-US2-AS3、124-US2-AS4
- 实现要点：`dual_state._test_problems` 作为唯一 na 有效性判定，被 `version_stage_problems`（⑥测试验收）、`version_release_problems`（发布预检、正式发布领域命令、版本关闭门禁）复用；无效 na 列出对象与缺失字段，passed 与完整有效 na 统一放行，失败零写入。
- 影响面：`backend/src/tableflow/dual_state.py`、`backend/src/tableflow/version_stage.py`、`backend/src/tableflow/version_release.py`。
- 验证方式：`backend/tests/test_na_adjudication_124.py` 中 ⑥测试验收、发布预检、正式发布一致性与混合对象拒绝回归。

## 验证

- 单测范围：`backend/tests/test_na_adjudication_124.py`、`backend/tests/test_dual_state_117_118.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

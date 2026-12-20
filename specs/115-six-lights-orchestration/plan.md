# 实现计划：六灯技能与测试设计责任编排改造

- **需求**：115-AR
- **规格**：`specs/115-six-lights-orchestration/spec.md`
- **基线修订**：首次

## 实现项

### US1 技能角色归属与分段停止点（P1）

- 覆盖场景：115-US1-AS1、115-US1-AS2、115-US1-AS3、115-US1-AS4
- 实现要点：`tf-dev-plan` 对身份模型项目在①完成后停止，不执行跨角色 `--to 2/4`；`tf-test-plan` 增加测试责任 `--select` 入口并标注测试角色；`tf-dev-implement`/`tf-dev-check`/`tf-test-implement`/`tf-test-check` 沿用/强化角色与②依赖校验。
- 影响面：`skills/tf-dev-plan/scripts/tf_dev_plan.py`、`skills/tf-test-plan/scripts/tf_test_plan.py`、相关 `SKILL.md`。
- 验证方式：`backend/tests/test_orchestration_manifest_115_116.py`。

### US2 技能说明、错误语义与回归覆盖（P1）

- 覆盖场景：115-US2-AS1、115-US2-AS2、115-US2-AS3、115-US2-AS4
- 实现要点：六个六灯技能 SKILL.md 增补角色/编排口径；明确开发 Key 调用测试技能被拒、②未完成拒绝③、测试域 `--to 2` 仅⑤⑥；旧契约兼容路径保留。
- 影响面：技能说明文档与端到端回归。
- 验证方式：技能测试与全量后端测试。

## 验证

- 单测范围：`backend/tests/test_orchestration_manifest_115_116.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

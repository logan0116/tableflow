# 实现计划：三表双状态结构与契约/数据迁移

- **需求**：117-AR
- **规格**：`specs/117-object-dual-state-schema/spec.md`
- **基线修订**：首次

## 实现项

### US1 三表统一开发状态与测试状态结构（P1）

- 覆盖场景：117-US1-AS1、117-US1-AS2、117-US1-AS3、117-US1-AS4
- 实现要点：更新 `board@8.yaml` 与 `protocol@5.md`；`data/template_board8.py` 基于 board@7 模板转换三表字段为 `开发状态`/`测试状态`；同步枚举、默认值与计算/关联引用。
- 影响面：契约、协议、模板与字段引用。
- 验证方式：`backend/tests/test_dual_state_117_118.py` 与契约校验/漂移检查。

### US2 旧项目兼容与显式迁移（P1）

- 覆盖场景：117-US2-AS1、117-US2-AS2、117-US2-AS3、117-US2-AS4
- 实现要点：`project_migration` 迁移到 `board@8/protocol@5` 时识别旧三表状态字段，按确定性映射转换并补充历史理由；未知旧状态预检 409 拒绝；迁移账本/回退门槛沿用。
- 影响面：`project_migration.py`、旧项目只读兼容。
- 验证方式：迁移映射/未知状态拒绝回归与全量测试。

## 验证

- 单测范围：`backend/tests/test_dual_state_117_118.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

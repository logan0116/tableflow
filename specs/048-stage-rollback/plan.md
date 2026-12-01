# 实现计划：六节点回退状态机

- **需求**：048-AR
- **规格**：`specs/048-stage-rollback/spec.md`
- **生成时间**：2026-12-01
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 开发验收不通过时可回退到开发（P1）

- 覆盖场景：048-US1-AS1、048-US1-AS2、048-US1-AS3
- 实现要点：新增 `version_stage.apply_rollback(fields, values, previous)`，在 `write_service.update_row` 计算 `merged` 之前就地改写提交值。规则一：本次提交把「开发验收」置 `failed`，且未显式提交「开发」，且写前「开发」为 `done` 时，向 `values` 注入「开发=`doing`」。联动结果随正常写入路径落库、进 `business_changes` 与审计。
- 影响面：`backend/src/tableflow/version_stage.py`（新增函数）、`backend/src/tableflow/write_service.py`（`update_row` 调用点）。
- 验证方式：单测构造「3=done、4 置 failed」的写入，断言回读 3=doing、4=failed，且业务变更记录含两条字段变化。

### US2 回退后可以重新推进开发验收（P1）

- 覆盖场景：048-US2-AS1、048-US2-AS2、048-US2-AS3
- 实现要点：规则二——本次提交把「开发」置 `done`，且写前「开发验收」为 `failed` 时，向 `values` 注入「开发验收=`todo`」，实现「执行 dev implement 后 3=done、4=todo」。串行校验沿用现有 `_check_serial`：反向移动（`failed→todo`、`done→doing`）本就不拦，回退组合天然合法，用单测固化该行为。
- 影响面：同 US1 的两个文件；`_check_serial` 无需改逻辑，只补测试。
- 验证方式：单测跑两轮「推进失败→回退→重新推进→再失败」，断言不抛 `WriteError`；再断言「4=done 后改 failed」仍被拒（已完成节点不回退）。

## 验证

- 单测范围：`backend/tests/test_version_stage_025.py` 新增回退用例；覆盖联动写入、回退态并存、重复回退、已发布版本不回改。
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：待跑

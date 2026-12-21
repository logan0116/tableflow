# 实现计划：测试状态 na 当轮裁决有效性与角色归属

- **需求**：142-AR
- **规格**：`specs/142-na-adjudication-round-role/spec.md`
- **基线修订**：首次

## 实现项

### US1 每次进入 na 必须具有当轮有效裁决（P0）

- 覆盖场景：142-US1-AS1、142-US1-AS2、142-US1-AS3
- 实现要点：`db.py` 增加内部表 `na_adjudications` 记录对象 `round_valid`/`staged_mask`/`ever_na`；`dual_state.py` 校验写入时，进入 `na` 必须提供当轮完整非空三字段（首次可在当前非 na 轮次内由测试 Agent 逐步提交后进入；离开 na 后再进入必须在同次写入重新提交当轮三字段），离开 na 即令上一轮裁决失效并保留三字段与历史留痕；`write_service.py` 在写入成功后维护轮次状态；`_test_problems` 对 `na` 增加当轮有效性判定，缺失/失效轮次统一按未闭环处理；迁移/历史已有完整三字段 na 且无轮次记录保持兼容有效，离开后重入需新裁决。
- 影响面：`backend/src/tableflow/db.py`、`backend/src/tableflow/dual_state.py`、`backend/src/tableflow/write_service.py`、`backend/src/tableflow/identity.py`。
- 验证方式：`backend/tests/test_na_adjudication_round_role_142.py`、124 回归、126/133 回归。

### US2 裁决字段归属测试角色且门禁一致（P0）

- 覆盖场景：142-US2-AS1、142-US2-AS2、142-US2-AS3
- 实现要点：`dual_state.validate_row_write` 校验 `测试不适用理由/测试裁决人/测试证据` 仅测试角色可提交，开发 Agent 任意改写（含测试状态不变）一律 403 零写入；测试 Agent 写测试状态/裁决字段校验其是否为对象所在当前版本的测试责任主体（无责任记录的历史/迁移项目保持兼容）；⑥测试验收、发布预检、正式发布、普通关闭统一使用当轮有效 na 口径；三类对象（独立需求/依赖需求/缺陷）一致，保留迁移旧 accepted→na 映射、正常 passed/failed 流转与历史裁决证据。
- 影响面：`backend/src/tableflow/dual_state.py`、`backend/src/tableflow/identity.py`、`backend/tests/test_na_adjudication_round_role_142.py`、`backend/tests/test_na_adjudication_124.py`。
- 验证方式：`backend/.venv/bin/python -m pytest -q`（全量 936 passed）、ruff、契约/漂移/规则/技能字段检查。

## 验证

- 单测范围：`backend/tests/test_na_adjudication_round_role_142.py`
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`
- 结论：通过

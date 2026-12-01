# 实现计划：测试版本发布

- **需求**：050-AR
- **规格**：`specs/050-test-version/spec.md`
- **生成时间**：2026-12-01
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 节点4通过后记录测试版本号（P1）

- 覆盖场景：050-US1-AS1、050-US1-AS2、050-US1-AS3
- 实现要点：版本表新增「测试版本号」文本字段；`tf-dev-check` 在推进第4节点前调用 `record_test_version`，值为 `<版本号>test`。字段不存在时跳过（未迁移项目不阻断），已有值不覆盖（幂等），dry-run 只报计划。
- 影响面：版本表字段、`skills/tf-dev-check/scripts/tf_dev_check.py`、`data/load_tableflow.py` 的重建定义。
- 验证方式：单测覆盖字段缺失跳过、已有值不覆盖、空值写入一次、dry-run 不写。

### US2 测试版本不单独建版本行（P1）

- 覆盖场景：050-US2-AS1、050-US2-AS2、050-US2-AS3
- 实现要点：测试版本只作为版本行的一个字段，不创建新行，因此「同一独立需求只出现一次」不受影响；已有版本行读到该字段为空而不是报错。
- 影响面：无新表、无新行；迁移只加字段。
- 验证方式：字段创建后读版本行不报错；版本行总数不变（线上核对）。

### US3 版本号校验接受 test 后缀（P1）

- 覆盖场景：050-US3-AS1、050-US3-AS2、050-US3-AS3
- 实现要点：九份技能公共模块里的 `RUN_VERSION_RE` 统一放宽为 `^v\d+\.\d+\.\d+(?:test)?$`，原 `vX.Y.Z` 行为不变，缺 `v` 与其他后缀仍拒绝。
- 影响面：`skills/*/scripts/_tf_common.py` 九份（同一份代码的副本）。
- 验证方式：参数化单测覆盖四种形态。

## 验证

- 单测范围：`backend/tests/test_env_isolation_051.py` 中的版本号正则与 `record_test_version` 四例。
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：485 通过

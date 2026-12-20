# 实现计划：缺陷解决版本号

- **需求**：046-AR
- **规格**：`specs/046-bug-fixed-version/spec.md`
- **基线修订**：首次

## 实现项

### US1 在缺陷行记录解决版本号（P1）

- 覆盖场景：046-US1-AS1、046-US1-AS2、046-US1-AS3
- 实现要点：`backend/tests/fixtures/legacy_contracts/board@4.yaml` 与 `board@5.yaml` 的 `bug` 段在 `bug.found_version` 之后增加 `bug.fixed_version`（text，不设 required）；迁移脚本 `backend/scripts/migrate_bug_fixed_version.py` 按「发现版本号」的 order +1 插入，并把其后的字段统一 +1；不填时允许空。
- 影响面：契约两版、store 无 schema 变更（字段表通用）。
- 验证方式：`test_contract_046.py` 断言两版契约都声明该键；实际写入后回读。

### US2 存量项目与新建项目一致（P1）

- 覆盖场景：046-US2-AS1、046-US2-AS2、046-US2-AS3
- 实现要点：`data/template_board5.py` 的 bug 字段列表加 `(fid("b-fixed-ver"), "解决版本号", "text", None)`；8 个存量项目通过 Agent 字段接口逐个补齐（已执行并回读）；同一脚本对已存在字段跳过，保证幂等。
- 影响面：8 个项目缺陷表各 +1 字段；不影响既有行数据。
- 验证方式：逐项目读 `/api/tables/<tid>-bug/table` 断言字段存在与 order；迁移脚本连跑两次断言第二次 0 新增。

## 边界与取舍

- 历史已关闭缺陷留空，不回填——没有任何权威来源能确定当时修在哪版。
- 不校验版本号格式：cnc_nexus 用 `4.0.0_001` 这类编号，硬校验 semver 会误伤。
- 该字段不参与闸门：缺陷是否清零只看 `status`，解决版本号只用于追溯。

## 验证方式

```bash
cd backend && .venv/bin/python -m pytest -q tests/test_contract_046.py
python backend/scripts/migrate_bug_fixed_version.py            # 预览，应为 0 步
```

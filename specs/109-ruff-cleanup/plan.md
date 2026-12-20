# 实现计划：清理后端全仓库 ruff 存量告警

- **需求**：109-AR
- **规格**：`specs/109-ruff-cleanup/spec.md`
- **基线修订**：首次

## 实现项

### US1 后端 ruff 告警清零（P1）

- 覆盖场景：109-US1-AS1、109-US1-AS2、109-US1-AS3、109-US1-AS4
- 实现要点：先记录 `ruff check .` 80 条基线，使用安全等价修复清理未使用导入、f-string、重复导入与未使用变量/夹具引用；不新增全局 ignore 或批量 noqa。
- 影响面：`backend/src`、`backend/scripts`、`backend/tests` 的相关 lint 修复。
- 验证方式：`cd backend && .venv/bin/ruff check .` 返回 0。

### US2 清理不改变业务行为并保持质量门禁通过（P1）

- 覆盖场景：109-US2-AS1、109-US2-AS2、109-US2-AS3
- 实现要点：复核自动修复 diff，修复 F811 夹具导入与 F841 局部变量时保留业务语义和测试断言；运行全量 pytest 及五类规则/契约检查。
- 影响面：后端测试与校验结果。
- 验证方式：全量 pytest、`check_rules.py`、`build_rules_doc.py --check`、`check_contracts.py`、`check_contract_drift.py`、`check_skill_fields.py --strict`。

## 验证

- 单测范围：后端全量 pytest
- 验证命令：`cd backend && .venv/bin/ruff check .`、`cd backend && .venv/bin/python -m pytest -q`
- 结论：通过

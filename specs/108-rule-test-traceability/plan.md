# 实现计划：高风险规则编号到测试节点的可追溯映射

- **需求**：108-AR
- **规格**：`specs/108-rule-test-traceability/spec.md`
- **基线修订**：首次

## 实现项

### US1 高风险规则生成可校验的测试节点映射（P1）

- 覆盖场景：108-US1-AS1、108-US1-AS2、108-US1-AS3、108-US1-AS4
- 实现要点：新增 `backend/scripts/rule_traceability.py`，按 7 个高风险域从规则源生成 `docs/proposals/rule-test-traceability.yaml`；解析测试函数节点、证据等级与 gap，支持 `--write`/`--check`。
- 影响面：`docs/proposals/rule-test-traceability.yaml`、规则审计脚本目录、新增测试。
- 验证方式：生成映射、执行校验脚本、运行 108 专项测试。

### US2 映射保持与规则/测试同步（P1）

- 覆盖场景：108-US2-AS1、108-US2-AS2、108-US2-AS3
- 实现要点：校验映射与 `docs/proposals/rule-compliance-matrix.yaml` 规则清单/证据等级一致；校验测试路径和节点存在；重跑幂等，手工无效路径/缺口误标 covered 失败。
- 影响面：映射生成/校验逻辑与测试。
- 验证方式：108 专项测试与映射校验命令。

## 验证

- 单测范围：`backend/tests/test_rule_traceability_108.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

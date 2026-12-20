# 实现计划：②灯归测试 Agent 的测试设计责任设计定稿

- **需求**：114-AR
- **规格**：`specs/114-test-design-ownership-design/spec.md`
- **基线修订**：首次

## 实现项

### US1 ②责任归属与版本测试责任规则（P1）

- 覆盖场景：114-US1-AS1、114-US1-AS2、114-US1-AS3
- 实现要点：在 `docs/product/next/2026-12-20-test-design-ownership-design.md` 定稿六灯责任、默认绑定/多测试 Agent 显式选版、②⑤⑥同主体与换人重审窗口。
- 影响面：产品/规则设计，后续 115/116 需求依据。
- 验证方式：`backend/tests/test_test_design_ownership_114.py`。

### US2 ②输入输出、清单生命周期与技能命令口径（P1）

- 覆盖场景：114-US2-AS1、114-US2-AS2、114-US2-AS3、114-US2-AS4
- 实现要点：定稿②输入/必需产物（用例库+版本清单、不强制 test-plan.md）、测试维护/开发只读/④冻结/⑤漏测/退回规则、命令角色边界与跨角色 `--to` 移除、规则影响清单与 115/116 拆分。
- 影响面：六灯技能、清单权限、RULES 影响清单。
- 验证方式：文档校验测试。

## 验证

- 单测范围：`backend/tests/test_test_design_ownership_114.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

# 任务清单：②灯归测试 Agent 的测试设计责任设计定稿

- **需求**：114-AR
- **规格**：`specs/114-test-design-ownership-design/spec.md`
- **计划**：`specs/114-test-design-ownership-design/plan.md`

- [x] T001 实现 US1 ②责任归属与版本测试责任规则（覆盖场景：114-US1-AS1、114-US1-AS2、114-US1-AS3）｜证据：docs/product/next/2026-12-20-test-design-ownership-design.md 第 2、3 节
- [x] T002 实现 US2 ②输入输出、清单生命周期与技能命令口径（覆盖场景：114-US2-AS1、114-US2-AS2、114-US2-AS3、114-US2-AS4）｜证据：docs/product/next/2026-12-20-test-design-ownership-design.md 第 4-11 节
- [x] T003 补齐设计交付物文档校验测试｜证据：backend/tests/test_test_design_ownership_114.py 4 passed
- [x] T004 输出规则影响与 115/116 拆分清单｜证据：docs/product/next/2026-12-20-test-design-ownership-design.md 第 9、10 节
- [x] T005 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q 全量通过（843 passed）

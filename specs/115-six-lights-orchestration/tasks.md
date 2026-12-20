# 任务清单：六灯技能与测试设计责任编排改造

- **需求**：115-AR
- **规格**：`specs/115-six-lights-orchestration/spec.md`
- **计划**：`specs/115-six-lights-orchestration/plan.md`

- [x] T001 实现 US1 技能角色归属与分段停止点（覆盖场景：115-US1-AS1、115-US1-AS2、115-US1-AS3、115-US1-AS4）｜证据：skills/tf-dev-plan/scripts/tf_dev_plan.py、skills/tf-test-plan/scripts/tf_test_plan.py
- [x] T002 实现 US2 技能说明、错误语义与回归覆盖（覆盖场景：115-US2-AS1、115-US2-AS2、115-US2-AS3、115-US2-AS4）｜证据：skills/tf-*/SKILL.md、backend/tests/test_orchestration_manifest_115_116.py
- [x] T003 补齐六灯编排与角色拒绝回归测试｜证据：backend/tests/test_orchestration_manifest_115_116.py 4 passed
- [x] T004 更新技能说明/帮助口径｜证据：tf-dev-plan/tf-test-plan/tf-dev-implement/tf-dev-check/tf-test-implement/tf-test-check SKILL.md
- [x] T005 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q 全量通过（849 passed）

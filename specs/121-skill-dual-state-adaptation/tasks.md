# 任务清单：技能脚本双状态与新契约自适应更新

- **需求**：121-AR
- **规格**：`specs/121-skill-dual-state-adaptation/spec.md`
- **计划**：`specs/121-skill-dual-state-adaptation/plan.md`

- [x] T001 实现 US1 技能按契约自适应字段与状态（覆盖场景：121-US1-AS1、121-US1-AS2、121-US1-AS3、121-US1-AS4、121-US1-AS5）｜证据：skills/tf-dev-plan、tf-dev-implement、tf-dev-check、tf-lifecycle、tf-register 脚本
- [x] T002 实现 US2 board@8 技能端到端回归与旧契约兼容（覆盖场景：121-US2-AS1、121-US2-AS2、121-US2-AS3、121-US2-AS4）｜证据：backend/tests/test_skill_dual_state_121.py 与既有技能测试
- [x] T003 补齐 board@8 登记/开发/检查/生命周期技能 e2e 回归｜证据：backend/tests/test_skill_dual_state_121.py
- [x] T004 保持旧契约技能回归并跑静态检查｜证据：ruff、check_skill_fields、check_contracts/drift、既有技能测试
- [x] T005 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q 全量通过（873 passed）

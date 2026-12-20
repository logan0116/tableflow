# 任务清单：技能 dry-run 完全只读

- **需求**：123-AR
- **规格**：`specs/123-skill-dry-run-readonly/spec.md`
- **计划**：`specs/123-skill-dry-run-readonly/plan.md`

- [x] T001 实现 US1 测试选版预览不产生任何写入（覆盖场景：123-US1-AS1、123-US1-AS2、123-US1-AS3、123-US1-AS4）｜证据：skills/tf-test-plan/scripts/tf_test_plan.py
- [x] T002 实现 US2 预览报告与错误语义（覆盖场景：123-US2-AS1、123-US2-AS2、123-US2-AS3、123-US2-AS4）｜证据：backend/src/tableflow/app.py capabilities caller_role、tf_test_plan.py
- [x] T003 补齐选版 dry-run/apply+dry-run/角色错误/正式换人回归｜证据：backend/tests/test_review_122_123.py 3 passed
- [x] T004 对照其他技能 dry-run 路径与旧契约兼容｜证据：既有技能 dry-run 回归通过；全量命令通过
- [x] T005 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q 全量通过（878 passed）

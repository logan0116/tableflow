# 任务清单：已关闭/已发布版本历史删除保护

- **需求**：126-AR
- **规格**：`specs/126-version-history-delete-guard/spec.md`
- **计划**：`specs/126-version-history-delete-guard/plan.md`

- [x] T001 实现 US1 版本行 dropped/released 删除保护与顺延账本引用保护（覆盖场景：126-US1-AS1、126-US1-AS2、126-US1-AS3、126-US1-AS4）｜证据：backend/src/tableflow/write_service.py、backend/tests/test_version_history_delete_126.py
- [x] T002 实现 US2 通用 PATCH/批量写/生命周期入口统一终态历史只读拒绝、历史保护优先与整批回滚（覆盖场景：126-US2-AS1、126-US2-AS2、126-US2-AS3、126-US2-AS4）｜证据：backend/src/tableflow/write_service.py、backend/tests/test_version_history_delete_126.py
- [x] T003 同步规则与技能文档中版本删除与历史只读口径（覆盖场景：126-US2-AS2）｜证据：docs/rules/current/objects/version.yaml、docs/RULES.md、skills/tf-lifecycle/SKILL.md、skills/tf-release/SKILL.md
- [x] T004 补齐 dropped/released 删除、PATCH、批量、生命周期拒绝、数据保留与旧契约/planned 兼容回归测试（覆盖场景：126-US1-AS1、126-US1-AS2、126-US1-AS3、126-US1-AS4、126-US2-AS1、126-US2-AS2、126-US2-AS3、126-US2-AS4）｜证据：backend/tests/test_version_history_delete_126.py 3 passed
- [x] T005 跑通全量测试与规则/契约漂移检查并记录结果｜证据：backend/.venv/bin/python -m pytest -q 全量通过（890 passed）；check_contracts/check_contract_drift/check_skill_fields/check_rules/build_rules_doc 通过

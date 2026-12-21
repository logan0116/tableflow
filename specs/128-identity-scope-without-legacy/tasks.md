# 任务清单：身份项目去除旧拓扑/联测依赖

- **需求**：128-AR
- **规格**：`specs/128-identity-scope-without-legacy/spec.md`
- **计划**：`specs/128-identity-scope-without-legacy/plan.md`

- [x] T001 实现 US1 全新/迁移身份项目范围追加去除 managed_pilot/入口/联测依赖（覆盖场景：128-US1-AS1、128-US1-AS2、128-US1-AS3、128-US1-AS4）｜证据：backend/src/tableflow/version_scope.py、backend/src/tableflow/init_flow.py
- [x] T002 核对并补齐身份项目建版/测试域/阶段写入跳过旧拓扑委派校验且旧契约不变（覆盖场景：128-US1-AS1、128-US1-AS2、128-US1-AS3、128-US1-AS4）｜证据：backend/src/tableflow/version_create.py、backend/src/tableflow/version_test.py、backend/src/tableflow/init_flow.py
- [x] T003 实现 US2 鉴权 fail-closed、角色/委派一致与迁移历史只读保留（覆盖场景：128-US2-AS1、128-US2-AS2、128-US2-AS3、128-US2-AS4）｜证据：backend/src/tableflow/version_scope.py、backend/src/tableflow/lifecycle_flow.py、backend/tests/test_identity_scope_128.py
- [x] T004 同步 tf-dev-plan/tf-test-implement 身份项目口径并保持旧契约校验（覆盖场景：128-US1-AS4、128-US2-AS4）｜证据：skills/tf-dev-plan/SKILL.md、skills/tf-test-implement/SKILL.md
- [x] T005 补齐全新/迁移/旧契约三类项目回归并跑通全量检查｜证据：backend/tests/test_identity_scope_128.py 3 passed；backend/.venv/bin/python -m pytest -q 全量通过（896 passed）；ruff/契约/规则/技能字段检查通过；P1-06 评审启动脚本通过

# 任务清单：历史 Bug 挂修复版服务端双状态适配

- **需求**：129-AR
- **规格**：`specs/129-historical-bug-mount-dual-state/spec.md`
- **计划**：`specs/129-historical-bug-mount-dual-state/plan.md`

- [x] T001 实现 US1 board@8 双状态历史缺陷判定与旧契约自适应（覆盖场景：129-US1-AS1、129-US1-AS2、129-US1-AS3、129-US1-AS4）｜证据：backend/src/tableflow/version_numbering.py、backend/src/tableflow/version_scope.py
- [x] T002 保留发现版本/版本号校验、错误零写入与重复追加幂等，移除旧「状态」字段前置依赖（覆盖场景：129-US1-AS4、129-US2-AS3、129-US2-AS4）｜证据：backend/src/tableflow/version_numbering.py、backend/src/tableflow/version_scope.py
- [x] T003 支持纯缺陷修复版与需求/缺陷混合版创建及已有版本追加，挂载不改缺陷字段（覆盖场景：129-US2-AS1、129-US2-AS2）｜证据：backend/tests/test_historical_bug_dual_state_129.py
- [x] T004 同步规则与技能文档并重生成规则总集（覆盖场景：129-US1-AS3、129-US2-AS4）｜证据：docs/rules/current/process/plan.yaml、docs/rules/current/process/stages.yaml、docs/RULES.md、skills/tf-dev-plan/SKILL.md
- [x] T005 补齐双状态允许/拒绝组合、纯缺陷/混合、幂等与发现版本回归并跑通全量检查｜证据：backend/tests/test_historical_bug_dual_state_129.py 3 passed；评审 scope.py 历史缺陷建版返回 200；backend/.venv/bin/python -m pytest -q 全量通过（902 passed）；ruff/契约/规则/技能字段检查通过

# 任务清单：去拓扑后的项目双 Agent 与 API Key 目标模型

- **需求**：111-AR
- **规格**：`specs/111-project-agent-model/spec.md`
- **计划**：`specs/111-project-agent-model/plan.md`

- [x] T001 实现 US1 新项目以双 Agent 和 API Key 组织身份（覆盖场景：111-US1-AS1、111-US1-AS2、111-US1-AS3）｜证据：backend/src/tableflow/identity.py、backend/src/tableflow/app.py 身份初始化/视图接口
- [x] T002 实现 US2 版本责任与旧项目兼容迁移（覆盖场景：111-US2-AS1、111-US2-AS2、111-US2-AS3、111-US2-AS4）｜证据：backend/src/tableflow/version_create.py、project_migration.py
- [x] T003 补齐身份模型/迁移回归测试｜证据：backend/tests/test_identity_111_113.py
- [x] T004 更新契约与文档引用｜证据：board@8/protocol@5 支持、身份模型接口说明
- [x] T005 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q 全量通过（837 passed）

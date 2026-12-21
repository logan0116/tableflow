# 任务清单：已有业务数据旧项目身份初始化保护

- **需求**：143-AR
- **规格**：`specs/143-legacy-project-binding-guard/spec.md`
- **计划**：`specs/143-legacy-project-binding-guard/plan.md`

- [x] T001 实现项目类型识别：区分真正空白、空壳、已有历史业务数据/旧拓扑/迁移历史旧项目、显式旧契约项目、已绑定 board@8 中断恢复项目（覆盖场景：143-US1-AS1、143-US1-AS2、143-US1-AS3）｜证据：backend/src/tableflow/identity.py、backend/tests/test_legacy_identity_init_143.py
- [x] T002 旧项目 identity/init 明确拒绝且零破坏：不改绑 board@8、不补写开发/测试状态、不生成迁移账本、不新增表/字段/Agent/Key，仅留脱敏失败审计；管理与 Agent 入口语义一致（覆盖场景：143-US1-AS2、143-US2-AS1）｜证据：backend/src/tableflow/identity.py、backend/src/tableflow/app.py、backend/tests/test_legacy_identity_init_143.py
- [x] T003 合法路径与迁移兼容：真正空白初始化/幂等、空壳安全补齐、board@8 中断恢复保留迁移身份/epoch/账本/业务行；显式迁移后重复初始化保留身份；旧契约未迁移前兼容读取（覆盖场景：143-US1-AS1、143-US1-AS3、143-US2-AS2、143-US2-AS3）｜证据：backend/tests/test_legacy_identity_init_143.py、backend/tests/test_fresh_bootstrap_127.py、backend/tests/test_review_122_123.py、backend/tests/test_identity_111_113.py
- [x] T004 适配既有身份测试夹具为显式 board@8 启用并完成相关回归、后端全量、前端测试构建与静态契约检查（覆盖场景：143-US2-AS3）｜证据：backend/tests/test_legacy_identity_init_143.py（4 passed）；111/117/127/128/133 等回归；backend/.venv/bin/python -m pytest -q（944 passed）；前端 41 passed + build；ruff/契约/漂移/规则/技能字段检查通过

# 任务清单：空白项目四步启动就绪

- **需求**：127-AR
- **规格**：`specs/127-fresh-project-bootstrap/spec.md`
- **计划**：`specs/127-fresh-project-bootstrap/plan.md`

- [x] T001 实现 US1 身份初始化事务内创建 board@8 六张业务表/字段并返回就绪检查（覆盖场景：127-US1-AS1、127-US1-AS2、127-US1-AS3、127-US1-AS4）｜证据：backend/src/tableflow/bootstrap.py、backend/src/tableflow/identity.py
- [x] T002 实现旧契约/契约不匹配拒绝静默改绑与非法名册/角色冲突零写入（覆盖场景：127-US1-AS4、127-US2-AS2）｜证据：backend/src/tableflow/identity.py、backend/tests/test_fresh_bootstrap_127.py
- [x] T003 实现 US2 幂等重跑、凭据复用、缺表/缺字段中断恢复与默认值补齐（覆盖场景：127-US2-AS1、127-US2-AS2、127-US2-AS3、127-US2-AS4）｜证据：backend/src/tableflow/identity.py、backend/src/tableflow/bootstrap.py
- [x] T004 同步 tf-init init 就绪输出/检查与技能文档（覆盖场景：127-US1-AS3、127-US2-AS1）｜证据：skills/tf-init/scripts/tf_init.py、skills/tf-init/SKILL.md
- [x] T005 补齐并跑通启动/幂等/中断恢复/冲突/凭据复用回归测试与全量检查｜证据：backend/tests/test_fresh_bootstrap_127.py 3 passed；backend/.venv/bin/python -m pytest -q 全量通过（896 passed）；契约/规则/技能字段检查通过

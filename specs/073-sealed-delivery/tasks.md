# 任务清单：第四灯一次封版与交付凭证

- **需求**：073-AR
- **规格**：`specs/073-sealed-delivery/spec.md`
- **计划**：`specs/073-sealed-delivery/plan.md`
- **生成者**：tf-dev-implement

- [x] T001 实现封版预检、一次封版事务与唯一验收待办（交付表/操作幂等/制品摘要与取用校验、第四灯与交付同事务、唯一工作项、tf-dev-check --seal 接入）（覆盖场景：073-US1-AS1、073-US1-AS2、073-US1-AS3）｜证据：backend/src/tableflow/delivery_flow.py（preflight/seal/read_artifact）、app.py 路由、skills/tf-dev-check/scripts/tf_dev_check.py；tests/test_delivery_073.py::test_us1_as1/test_us1_as2/test_us1_as3、test_skill_dev_check_seal_073.py 通过
- [x] T002 实现封版冻结与发布同包校验（写入/删除/生命周期/委派/通用发布共同拒绝；只追加事件；release 摘要校验与六节点/发现数门槛）（覆盖场景：073-US2-AS1、073-US2-AS2、073-US2-AS3）｜证据：delivery_flow.py::validate_row_write/validate_delete/release_delivery/append_event、write_service.py/init_flow.py 钩子；tests/test_delivery_073.py::test_us2_as1/test_us2_as2/test_us2_as3 通过
- [x] T003 补齐交付封版单元测试与技能端到端测试（覆盖全部 6 场景与成功/失败路径）（覆盖场景：073-US1-AS1、073-US1-AS2、073-US1-AS3、073-US2-AS1、073-US2-AS2、073-US2-AS3）｜证据：backend/tests/test_delivery_073.py 7 passed、backend/tests/test_skill_dev_check_seal_073.py 1 passed
- [x] T004 更新规格增补与交付文档（019/020/024/025/033/035/041/047/048/049/050/061 DEP-15 增补；tf-dev-check SKILL.md；README/CHANGELOG/版本号）（覆盖场景：全部）｜证据：specs/019/020/024/025/033/035/041/047/048/049/050/061 的「DEP-15-BR 增补（v1.9.0）」段、skills/tf-dev-check/SKILL.md、CHANGELOG.md
- [x] T005 跑通全量后端测试并记录结果（覆盖场景：全部）｜证据：backend/.venv/bin/python -m pytest -q：625 passed（release/_a-v190/tests_full_pre.out）

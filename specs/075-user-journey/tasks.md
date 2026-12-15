# 任务清单：同机独立用户实测与反例

- **需求**：075-AR
- **规格**：`specs/075-user-journey/spec.md`
- **计划**：`specs/075-user-journey/plan.md`
- **生成者**：tf-dev-implement

- [x] T001 实现真实用户实测尝试与第六灯门槛（只追加尝试、环境与摘要核验、内部检查拒绝、每项必验用户实测门槛、tf_journey.py 与技能说明）（覆盖场景：075-US1-AS1、075-US1-AS2、075-US1-AS3）｜证据：backend/src/tableflow/journey_flow.py、app.py 路由、skills/tf-test-implement/scripts/tf_journey.py；tests/test_journey_075.py::test_us1_as1/test_us1_as2/test_us1_as3 通过
- [x] T002 实现独立反例、环境阻塞与确认缺陷否决/派修（目标先于清单、独立尝试不改原清单、阻塞不记缺陷、失败同事务永久否决+缺陷+修复待办、重放去重与后续成功不改判）（覆盖场景：075-US2-AS1、075-US2-AS2、075-US2-AS3）｜证据：journey_flow.py::record_attempt/report_block/resolve_block/get_target/get_checklist/get_journey、write_service.py 与 delivery_flow.py 闸门；tests/test_journey_075.py::test_us2_as1/test_us2_as2/test_us2_as3 通过
- [x] T003 补齐 075 单元测试（覆盖 6 个验收场景与成功/失败/阻塞/重放路径）（覆盖场景：全部）｜证据：backend/tests/test_journey_075.py 6 passed
- [x] T004 更新规格增补、README/CHANGELOG/技能说明（019/020/024/035/036/044/051/057/059/064/067 DEP-17 增补；tf-test-implement/tf-test-check SKILL.md）（覆盖场景：全部）｜证据：各规格「DEP-17-BR 增补（v1.10.0）」段、README.md、CHANGELOG.md、skills/tf-test-implement/SKILL.md
- [x] T005 跑通全量后端测试并记录结果（覆盖场景：全部）｜证据：backend/.venv/bin/python -m pytest -q：632 passed（release/_a-v190/tests_075_pre.out）

# 任务清单：DEP-26-BR

- **需求**：DEP-26-BR
- **规格**：`specs/DEP-26-BR-progress-rate-definition/spec.md`
- **计划**：`specs/DEP-26-BR-progress-rate-definition/plan.md`
- **生成时间**：2026-12-22
- **生成者**：tf-dev-implement

- [x] T001 实现/验证 US1 四类指标口径分离与计算实现（覆盖场景：DEP-US1-AS1、DEP-US1-AS2、DEP-US1-AS3、DEP-US1-AS4）｜证据：calculation.py、`backend/tests/test_progress_rates_dep26.py` 通过；calculation._progress_completed 仅真实 test passed 计入、取消开发 done 兜底，来源版本取首次重挂快照；prog。
- [x] T002 实现/验证 US2 有效 na、测试未开始/混合状态与空计划/已知缺陷（覆盖场景：DEP-US2-AS1、DEP-US2-AS2、DEP-US2-AS3、DEP-US2-AS4）｜证据：calculation.py、`backend/tests/test_progress_rates_dep26.py` 通过；progress._build_scope_metrics 单列有效/无效/历史映射 na 且不计通过/完成；按测试阶段/真实结论判断未开始并显示未开始/0；f。
- [x] T003 实现/验证 US3 跨版本首次快照、旧契约兼容、规则/规格/技能/测试统一（覆盖场景：DEP-US3-AS1、DEP-US3-AS2、DEP-US3-AS3、DEP-US3-AS4）｜证据：calculation.py、`backend/tests/test_progress_rates_dep26.py` 通过；calculation._active_carry_progress_snapshot 取首次快照；旧契约只读兼容；修订 R-SCHEMA-004、board@。
- [x] T004 补齐全量/静态/前端回归与证据（覆盖场景：DEP-US1-AS1、DEP-US1-AS2、DEP-US1-AS3、DEP-US1-AS4、DEP-US2-AS1、DEP-US2-AS2、DEP-US2-AS3、DEP-US2-AS4、DEP-US3-AS1、DEP-US3-AS2、DEP-US3-AS3、DEP-US3-AS4）｜证据：`release/_ops-8090-tableflow2-v12329/verify-summary.md`、`backend/tests/test_progress_rates_dep26.py`、后端全量 pytest 与静态/前端检查结果；不修改 v1.23.29 用例/第二灯清单及 v1.23.31 spec/用例/灯位。

# Tasks: ⑤/⑥测试门禁口径统一与 R-ACCEPT-007 对齐 145-AR

- **规格**：`specs/DEP-27-BR-acceptance-gate-alignment/spec.md`
- **计划**：`specs/DEP-27-BR-acceptance-gate-alignment/plan.md`

- [x] T001 ⑤开始/完成门禁口径：不要求对象测试状态全部 passed/⑥done；闭合清单 run 全 done（含 fail/blocked/skip）可完成⑤，未执行/缺 run/缺关联拒绝并列缺项（覆盖场景：DEP-27-BR-US1-AS1、DEP-27-BR-US1-AS2、DEP-27-BR-US1-AS3）｜证据：`backend/src/tableflow/version_stage.py`；`backend/tests/test_acceptance_gates_dep27.py`
- [x] T002 ⑥测试验收/发布按当前清单 run pass 或有效放行、放行三字段与结果变化重核、必测旅程/本版发现既有门禁；失败 run 可完成⑤但阻断⑥，不自动改写 run/对象状态（覆盖场景：DEP-27-BR-US2-AS1、DEP-27-BR-US2-AS2、DEP-27-BR-US2-AS3、DEP-27-BR-US2-AS4）｜证据：`backend/src/tableflow/version_stage.py`、`backend/src/tableflow/version_release.py`；`backend/tests/test_acceptance_gates_dep27.py`
- [x] T003 对象测试状态与 run 结果分离、na 三字段/轮次与当前测试责任权限；旧契约兼容不误套 board@8 双状态/na/放行门禁（覆盖场景：DEP-27-BR-US3-AS1、DEP-27-BR-US3-AS2、DEP-27-BR-US3-AS3）｜证据：`backend/src/tableflow/dual_state.py`、`backend/tests/test_acceptance_gates_dep27.py`；既有 118/142/145/DEP-25-BR 回归
- [x] T004 修订 R-ACCEPT-007 对齐 145-AR FR-003，生成 docs/RULES.md、追加 145-AR Dep-27 增补，同步 tf-test-implement/tf-test-check SKILL.md 与脚本帮助及已安装技能/MANIFEST（覆盖场景：DEP-27-BR-US3-AS3）｜证据：`docs/rules/current/platform/dual-state.yaml`、`docs/RULES.md`、`specs/145-effective-scope-stage-gates/spec.md`、`skills/tf-test-implement/`、`skills/tf-test-check/`
- [x] T005 新增 DEP-27 专项回归并跑全量后端/静态/前端测试构建，核对未删弱既有断言与证据脱敏，无发布/部署（覆盖场景：DEP-27-BR-US2-AS4、DEP-27-BR-US3-AS3）｜证据：`backend/tests/test_acceptance_gates_dep27.py`、`release/_ops-8090-tableflow2-v12323/verify-summary.md`

# Tasks: 版本清单修订生命周期、测试验收结论与发布判定一致性

- **规格**：`specs/152-version-manifest-lifecycle-gates/spec.md`
- **计划**：`specs/152-version-manifest-lifecycle-gates/plan.md`

- [x] T001 后端清单永久冻结：④闭合/历史闭合/封版/已发布判定与普通退回④后继续拒绝；普通 null/空数组/缺失字段/非法成员零写入（覆盖场景：152-US1-AS3、152-US1-AS4、152-US2-AS1）｜证据：`backend/src/tableflow/write_service.py`；`backend/tests/test_manifest_lifecycle_152.py`
- [x] T002 受管 `manifest/adjust` 窗口与封版/发布拒绝、预期修订/原因校验，以及⑤/⑥和原⑥验收结论失效、历史保留（覆盖场景：152-US1-AS1、152-US1-AS2、152-US1-AS4、152-US3-AS4）｜证据：`backend/src/tableflow/lifecycle_flow.py`、`backend/src/tableflow/write_service.py`；`backend/tests/test_manifest_lifecycle_152.py`
- [x] T003 普通单写与批写字段语义一致、混合非法整批回滚、旧快照合并保留顺序、实际新增仅退③④一次且②保持 done（覆盖场景：152-US2-AS1、152-US2-AS2、152-US2-AS3）｜证据：`backend/src/tableflow/write_service.py`、`backend/src/tableflow/app.py`；`backend/tests/test_manifest_lifecycle_152.py`
- [x] T004 发布预检与正式发布逐成员核对当前清单执行覆盖，拒绝缺覆盖/成员不一致/未执行/未通过无放行，历史多余 run 保留不补缺，合法重测重验后可放行（覆盖场景：152-US3-AS1、152-US3-AS2、152-US3-AS3、152-US3-AS4）｜证据：`backend/src/tableflow/version_stage.py`、`backend/src/tableflow/version_release.py`；`backend/tests/test_manifest_lifecycle_152.py`
- [x] T005 专项与兼容回归：新增 152 专项测试，核对旧契约无清单兼容与 139/145/146/130-134/144/147 回归不退化（覆盖场景：152-US1-AS3、152-US2-AS1、152-US3-AS3）｜证据：`backend/tests/test_manifest_lifecycle_152.py`、`backend/tests/test_case_manifest_append_146.py`、`backend/tests/test_effective_scope_stage_gates_145.py`
- [x] T006 全量静态与端到端验证并记录证据，无发布/无部署（覆盖场景：152-US3-AS4）｜证据：`release/_ops-8090-tableflow2-v12323/verify-summary.md`（后端全量、ruff、契约/漂移/规则/技能字段、前端测试与构建）

# 任务清单：复评P1批次A（R11/R14）

- **需求**：104-AR
- **规格**：`specs/104-p1-version-gates/spec.md`
- **计划**：`specs/104-p1-version-gates/plan.md`
- **生成时间**：2026-12-19
- **生成者**：手工设计（v1.20.26）

- [x] T001 先写R11/R14失败回归（覆盖场景：104-US1-AS1、104-US1-AS2、104-US1-AS3、104-US1-AS4、104-US2-AS1、104-US2-AS2、104-US2-AS3、104-US2-AS4）｜证据：`test_audit_p1_104.py`先红（创建未来缺陷200/技能四段键None/空版本①200/退灯后②200/缺来源用例②200/缺缺陷关联用例②200）；实现后8项通过
- [x] T002 实现R11共享版本键/历史缺陷校验及创建、追加、默认发现版、关闭排序统一（覆盖场景：104-US1-AS1、104-US1-AS2、104-US1-AS3、104-US1-AS4）｜证据：新增`version_numbering.py`；`version_create`/`version_scope`共用历史缺陷校验与版本格式；`board_rules`/`successor_flow`/`overview`统一版本键；`tf-register`/`tf-release`同步；R11回归4项通过
- [x] T003 实现R14服务端①②范围与覆盖门禁、兼容旧契约与tf-test-plan空范围拒绝（覆盖场景：104-US2-AS1、104-US2-AS2、104-US2-AS3、104-US2-AS4）｜证据：`version_stage`补①②门禁（API Key/受管路径启用，旧X-Agent-Id兼容）；`tf-test-plan`空范围拒绝；`test_version_create_083`等现代夹具适配；R14回归4项通过
- [x] T004 更新规则/文档、跑后端全量并推进`v1.20.26`前四灯与部署（覆盖场景：104-US1-AS2、104-US2-AS4）｜证据：P38规则（总数52）；后端全量`847 passed`；第三/四灯通过、测试版本`v1.20.26test`；8090已部署`tableflow:1.20.26`（commit `88c4b4d`，healthy）

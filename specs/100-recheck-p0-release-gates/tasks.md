# 任务清单：复评P0第一批（R01/R02/R03/R06）

- **需求**：100-AR
- **规格**：`specs/100-recheck-p0-release-gates/spec.md`
- **计划**：`specs/100-recheck-p0-release-gates/plan.md`
- **生成时间**：2026-12-18
- **生成者**：手工设计（v1.20.22）

- [x] T001 先写T01–T04、T10与R06正式失败回归（覆盖场景：100-US1-AS1、100-US1-AS2、100-US2-AS1、100-US2-AS2、100-US3-AS1、100-US4-AS1）｜证据：`test_audit_p0_100.py`先红（7失败）；实现后扩展至12项并全部通过
- [x] T002 实现R01统一交付资格校验与两发布入口同判（覆盖场景：100-US1-AS1、100-US1-AS2、100-US1-AS3）｜证据：`journey_flow.delivery_eligibility_problems`；`_require_gate`/`delivery_flow.release_delivery`/`version_release.release_version`共用；封版版本发布同时写version+delivery；正常双发布测试通过
- [x] T003 实现R02发现数fail-closed、发布预检接口、tf-release预检与回读（覆盖场景：100-US2-AS1、100-US2-AS2、100-US2-AS3）｜证据：`version_stage.found_bug_problem`严格校验；`version_release.preflight_version_release`+路由；`tf-release`预检后tag/Release、回读不一致不清理；T04/preflight/readback回归通过
- [x] T004 实现R03设计清单覆盖校验（覆盖场景：100-US3-AS1、100-US3-AS2、100-US3-AS3）｜证据：`version_stage._design_coverage_problems`；⑤⑥共用；缺例/错链回归；旧项目无清单/空清单兼容
- [x] T005 实现R06④闭合/清单冻结/封版取设计清单与端到端（覆盖场景：100-US4-AS1、100-US4-AS2、100-US4-AS3）｜证据：`_dev_accept_manifest_problems`、`FROZEN_SCOPE_FIELDS`+`write_service`冻结、`delivery_flow._snapshot_related`优先设计清单；重复/缺失④拒绝、④后改清单拒绝、④无run封版清单含设计用例回归通过
- [x] T006 更新规则/文档、跑后端全量并推进`v1.20.22`前四灯与部署（覆盖场景：100-US1-AS1、100-US4-AS3）｜证据：后端全量`821 passed`；P35规则（总数49）；第三/四灯通过、测试版本`v1.20.22test`；复评T01–T04/T10两绑定10项转绿；8090已部署`tableflow:1.20.22`（commit `596296b`，healthy）

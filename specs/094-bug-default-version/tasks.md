# 任务清单：bug默认发现版本与版本转红/废弃

- **需求**：094-AR
- **规格**：`specs/094-bug-default-version/spec.md`
- **计划**：`specs/094-bug-default-version/plan.md`
- **生成时间**：2026-12-17
- **生成者**：手工设计（v1.20.15）

- [x] T001 `tf-register`默认发现版本解析与确认单来源/版本影响展示（覆盖场景：094-US1-AS1、094-US1-AS2、094-US1-AS3、094-US1-AS4、094-US3-AS1、094-US3-AS3）｜证据：`_default_found_version`、`_version_bug_effect`、`_bug_plan`；`test_skill_register_bug_default_094.py`
- [x] T002 后端`bug-found`版本影响动作：测试验收failed、发布状态dropped、关闭理由/时间，允许planned/sealed/released，保留其他字段（覆盖场景：094-US2-AS1、094-US2-AS2、094-US2-AS3、094-US2-AS4）｜证据：`backend/src/tableflow/version_bug_flow.py`+app路由；`test_bug_found_effect_094.py`3项
- [x] T003 `tf-register.apply_plan`写bug后内部调用`tf-release --drop-for-bug`；`tf-release`新增drop-for-bug预览/apply与互斥（覆盖场景：094-US3-AS2、094-US3-AS4）｜证据：`_invoke_release_drop_for_bug`；`tf_release.py --drop-for-bug`；e2e默认/released测试
- [x] T004 新增P30规则、tf-register/tf-release说明、规则文档与台账（覆盖场景：094-US1-AS1、094-US2-AS1、094-US3-AS1）｜证据：`rules.py`P30（44条）；`rules.md`；SKILL.md；README/14-scenarios/open-issues
- [x] T005 跑后端全量回归（覆盖全部场景）｜证据：后端全量787 passed；新增6项通过
- [x] T006 在8090登记`094-AR`与`v1.20.15`第一灯；不部署（覆盖场景：094-US1-AS1）｜证据：`094-AR`已登记`tableflow2`（确认号`8becb968d279`），`v1.20.15`前四灯`done`、`测试版本号=v1.20.15test`、`用例清单=12`、run=0；8090已部署`tableflow:1.20.15`（commit `c923eb3`）；见`release/_ops-8090-v1215/report.md`

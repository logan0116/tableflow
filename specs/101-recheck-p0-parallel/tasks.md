# 任务清单：复评P0并行批（R04/R05/R07）

- **需求**：101-AR
- **规格**：`specs/101-recheck-p0-parallel/spec.md`
- **计划**：`specs/101-recheck-p0-parallel/plan.md`
- **生成时间**：2026-12-18
- **生成者**：手工设计（v1.20.23）

- [x] T001 先写T06–T09正式失败回归（覆盖场景：101-US1-AS1、101-US1-AS2、101-US2-AS1、101-US2-AS2、101-US3-AS1、101-US3-AS2）｜证据：`test_audit_p0_101.py`5项先红（预览越过确认/bug入口/旧确认覆盖/同批丢A/混合版覆盖单项失败）；实现后6项通过
- [x] T002 实现R04等待确认即停、--new-requirement需求类型限定（覆盖场景：101-US1-AS1、101-US1-AS2、101-US1-AS3）｜证据：`_register_new_requirements`写`awaiting_confirmation`；`main`等待/失败即停不进入`--to`；`_new_requirement_items`限定需求类型拒绝bug；T06与bug输入回归通过
- [x] T003 实现R05确认基线/批写前核对/同批同目标预检拒绝（覆盖场景：101-US2-AS1、101-US2-AS2、101-US2-AS3）｜证据：`_row_baseline`写入in_place需求/追加bug确认单与precondition；`apply_plan`批写前refresh核对；`build_plan`同批同目标重复预检拒绝零写入；T07/T08回归通过
- [x] T004 实现R07混合版逐项缺陷证据/单测/变更预检与④旧约限定（覆盖场景：101-US3-AS1、101-US3-AS2、101-US3-AS3）｜证据：tf-dev-plan所有含缺陷版本逐条查复现证据；tf-dev-implement `_development_status_problems`先收集缺项零写失败，有依据na保留理由；旧约verifying例外限旧契约；T09+缺证据混合回归通过
- [x] T005 更新规则/文档、跑后端全量并推进`v1.20.23`前四灯与部署（覆盖场景：101-US1-AS1、101-US3-AS3）｜证据：P36规则（总数50）；后端全量`828 passed`；第三/四灯通过、测试版本`v1.20.23test`；复评T06–T09两绑定8项转绿；8090已部署`tableflow:1.20.23`（commit `0e2f9b1`，healthy）

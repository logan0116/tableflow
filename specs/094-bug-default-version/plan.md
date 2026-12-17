# 实现计划：bug默认发现版本与版本转红/废弃

- **需求**：094-AR
- **规格**：`specs/094-bug-default-version/spec.md`
- **生成时间**：2026-12-17
- **基线修订**：首次
- **生成者**：手工设计（v1.20.15）

## 实现项

### US1 默认发现版本（P1）

- 覆盖场景：094-US1-AS1、094-US1-AS2、094-US1-AS3、094-US1-AS4
- 实现要点：`tf-register`新增`_default_found_version`（前五灯done+最后一灯done/failed，不按发布状态过滤，semver max）；`_bug_plan`缺省解析、显式优先、无候选拒绝；确认单加入`found_version_source`。
- 验证：`test_default_found_version_turns_last_light_red_and_drops_version`、`test_default_found_version_can_target_released_and_drops_it`、既有register测试。

### US2 转红/废弃版本（P1）

- 覆盖场景：094-US2-AS1、094-US2-AS2、094-US2-AS3、094-US2-AS4
- 实现要点：后端`version_bug_flow.bug_found_effect`+路由`POST /api/agent/projects/{p}/versions/{v}/bug-found`：last done→failed、status→dropped、关闭理由/时间；允许planned/sealed/released；保留其他字段；last failed只登记；追加bug不触发。
- 验证：`backend/tests/test_bug_found_effect_094.py`3项；`test_explicit_found_version_failed_last_light_only_registers_bug`。

### US3 确认单与tf-release调用（P1）

- 覆盖场景：094-US3-AS1、094-US3-AS2、094-US3-AS3、094-US3-AS4
- 实现要点：确认单`version_effect`；`tf-register.apply_plan`写bug后内部调用`tf-release --drop-for-bug`；`tf-release`新增`--drop-for-bug`预览/apply，调用后端动作；与close/close-drafts/发布互斥。
- 验证：`test_default_found_version_turns_last_light_red_and_drops_version`、`test_default_found_version_can_target_released_and_drops_it`；规则P30。

## 验证

- 后端全量：后端全量787 passed。
- 新增测试：`backend/tests/test_bug_found_effect_094.py`（3项）、`backend/tests/test_skill_register_bug_default_094.py`（3项）。
- 规则：P30，规则总数44；`rules.md`重生成。
- 前端无改动。

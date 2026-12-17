# 实现计划：解除需求关联、拆分确认与退回第2灯

- **需求**：093-AR
- **规格**：`specs/093-lifecycle-rollback/spec.md`
- **生成时间**：2026-12-17
- **基线修订**：首次
- **生成者**：手工设计（v1.20.14）

## 实现项

### US1 unlink（P1）

- 覆盖场景：093-US1-AS1、093-US1-AS2、093-US1-AS3、093-US1-AS4
- 实现要点：后端`lifecycle_flow.unlink_requirement`+路由`POST /api/agent/projects/{p}/versions/{v}/unlink`；摘版本独立需求管理、需求行保留、第2-6灯todo、第1灯done；窗口/封版校验；`tf-lifecycle unlink`预览/写入。
- 验证：`test_unlink_detaches_requirement_and_rolls_back_to_second_light`、`test_unlink_rejects_dev_accept_done_and_test_started`、`test_unlink_detaches_and_rolls_back_via_skill`。

### US2 split确认与原子写入（P1）

- 覆盖场景：093-US2-AS1、093-US2-AS2、093-US2-AS3、093-US2-AS4
- 实现要点：`do_split`用`tf-register.build_plan`校验承接需求并生成含拆分记录的确认单/确认号；`--apply --confirm`校验；后端`split_spec_row`接受`version_id`/`target_values`，一次事务创建承接需求+拆分记录+退灯并回滚失败；`--clause`/`--dir`支持。
- 验证：`test_split_preview_requires_confirm_then_atomically_creates_and_rolls_back`、`test_split_atomically_creates_target_logs_and_rolls_back_version`、`test_split_rejects_target_id_mismatch`。

### US3 退灯边界、保留与drop/cleanup（P1）

- 覆盖场景：093-US3-AS1、093-US3-AS2、093-US3-AS3、093-US3-AS4、093-US3-AS5
- 实现要点：`lifecycle_flow.rollback_version_to_light2`统一重置/窗口/保留；`drop_spec_row`受影响活动版本退灯；`cleanup`保持不退灯；split不改版本关联。
- 验证：`test_drop_detaches_and_rolls_back_active_version`、既有`test_cleanup_033`/`test_spec_lifecycle_034`/`test_write_path_090`。

## 验证

- 后端全量：后端全量780 passed。
- 新增测试：`backend/tests/test_lifecycle_rollback_093.py`（5项）、`backend/tests/test_skill_lifecycle_093.py`（2项）。
- 规则：P28/P29，规则总数43；`rules.md`重生成。
- 前端无改动。

# 任务清单：解除需求关联、拆分确认与退回第2灯

- **需求**：093-AR
- **规格**：`specs/093-lifecycle-rollback/spec.md`
- **计划**：`specs/093-lifecycle-rollback/plan.md`
- **生成时间**：2026-12-17
- **生成者**：手工设计（v1.20.14）

- [x] T001 后端回退通用逻辑`lifecycle_flow`：窗口校验、第2-6灯todo/第1灯done、保留用例/清单/run/测试版本号/缺陷、封版/已发布拒绝（覆盖场景：093-US1-AS1、093-US3-AS1、093-US3-AS2、093-US3-AS5）｜证据：`backend/src/tableflow/lifecycle_flow.py`；`test_lifecycle_rollback_093.py`
- [x] T002 后端unlink领域命令与路由：摘独立需求管理、需求行保留、退第2灯、窗口校验（覆盖场景：093-US1-AS1、093-US1-AS2、093-US1-AS3、093-US1-AS4）｜证据：`unlink_requirement`+`POST /api/agent/projects/{p}/versions/{v}/unlink`；`test_unlink_*`
- [x] T003 后端split支持`version_id`/`target_values`、原子创建承接需求+拆分记录+退灯；drop活动版本退灯；cleanup不退灯（覆盖场景：093-US2-AS2、093-US2-AS3、093-US2-AS4、093-US3-AS3、093-US3-AS4）｜证据：`spec_lifecycle.split_spec`/`write_service.split_spec_row`/`drop_spec_row`；`test_split_*`、`test_drop_*`、既有cleanup/drop/split测试
- [x] T004 `tf-lifecycle`技能：新增unlink；split走tf-register预览/确认+后端原子写入；`--clause`/`--dir`/`--confirm`（覆盖场景：093-US2-AS1、093-US2-AS2、093-US2-AS4、093-US3-AS1）｜证据：`test_skill_lifecycle_093.py`2项
- [x] T005 新增P28/P29规则、tf-lifecycle说明、规则文档与台账（覆盖场景：093-US1-AS1、093-US2-AS1、093-US3-AS3）｜证据：`rules.py`P28/P29（43条）；`rules.md`；`skills/tf-lifecycle/SKILL.md`；README/14-scenarios/open-issues
- [x] T006 跑后端全量回归（覆盖全部场景）｜证据：后端全量780 passed；新增7项通过
- [x] T007 在8090登记`093-AR`与`v1.20.14`第一灯；不部署（覆盖场景：093-US1-AS1）｜证据：`093-AR`已登记`tableflow2`（确认号`2e184741dd06`），`v1.20.14`前四灯`done`、`测试版本号=v1.20.14test`、`用例清单=13`、run=0；未部署；见`release/_ops-8090-v1214/report.md`

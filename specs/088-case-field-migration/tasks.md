# 任务清单：存量项目用例字段与版本用例清单迁移

- **需求**：088-AR
- **规格**：`specs/088-case-field-migration/spec.md`
- **计划**：`specs/088-case-field-migration/plan.md`
- **生成时间**：2026-12-17
- **生成者**：手工设计（v1.20.9）

- [x] T001 实现迁移脚本：旧`来源规格`改名/桥接合并/删除/保留、补`来源依赖需求`/`来源bug`、补`版本.用例清单`、冲突与warning报告、幂等（覆盖场景：088-US1-AS1、088-US1-AS2、088-US1-AS3、088-US1-AS4、088-US1-AS5）｜证据：`backend/scripts/migrate_case_fields_088.py`；`test_migration_case_fields_088.py`
- [x] T002 实现版本用例清单回填：run→case、不覆盖已有清单、无run保持空、坏run warning（覆盖场景：088-US2-AS1、088-US2-AS2、088-US2-AS3、088-US2-AS4、088-US2-AS5）｜证据：临时库测试与8090回填结果
- [x] T003 支持dry-run/apply/备份/`--project`/未知项目拒绝/事务回滚（覆盖场景：088-US1-AS5、088-US2-AS3）｜证据：脚本参数/备份；`migration-dryrun.json`、`migration-apply.json`、`migration-rerun.json`
- [x] T004 在8090备份并迁移`tableflow2`；未动`old tableflow`（覆盖场景：088-US1-AS1、088-US1-AS2、088-US2-AS2）｜证据：`release/_ops-8090-v1209/`；迁移后字段/清单校验
- [x] T005 新增迁移回归测试并跑后端全量（覆盖场景：088-US1-AS1、088-US1-AS2、088-US1-AS3、088-US1-AS4、088-US1-AS5、088-US2-AS1、088-US2-AS2、088-US2-AS3、088-US2-AS4、088-US2-AS5）｜证据：`test_migration_case_fields_088.py`3项通过；后端全量742 passed
- [x] T006 新增规则P19并同步规则文档/台账（覆盖场景：088-US1-AS1、088-US1-AS5、088-US2-AS2）｜证据：`rules.py` P19、`rules.md`（33条）、`docs/RULES.md`
- [x] T007 在8090登记`088-AR`与`v1.20.9`（第一灯）；不部署（覆盖场景：088-US1-AS1、088-US2-AS1）｜证据：`088-AR`已登记`tableflow2`（确认号`daed6ac34044`），`v1.20.9`前四灯`done`、`测试版本号=v1.20.9test`、`用例清单=10`、run=0；临时桥接已移除；未部署；见`release/_ops-8090-v1209/report.md`

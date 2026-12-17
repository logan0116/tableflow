# 实现计划：存量项目用例字段与版本用例清单迁移

- **需求**：088-AR
- **规格**：`specs/088-case-field-migration/spec.md`
- **生成时间**：2026-12-17
- **基线修订**：首次
- **生成者**：手工设计（v1.20.9）

## 实现项

### US1 用例来源字段迁移与桥接清理（P1）

- 覆盖场景：088-US1-AS1、088-US1-AS2、088-US1-AS3、088-US1-AS4、088-US1-AS5
- 实现要点：`migrate_case_fields_088.py`直接SQLite；改名/合并/删除/保留桥接；补来源依赖需求/来源bug；冲突报告；幂等。
- 影响面：`backend/scripts/migrate_case_fields_088.py`
- 验证方式：`test_migration_case_fields_088.py`3项；8090 dry-run/apply/幂等复跑。

### US2 版本用例清单补齐与历史回填（P1）

- 覆盖场景：088-US2-AS1、088-US2-AS2、088-US2-AS3、088-US2-AS4、088-US2-AS5
- 实现要点：补版本用例清单；从run `用例号`/id后缀回填；已有清单不覆盖；坏run warning；备份/事务。
- 影响面：`backend/scripts/migrate_case_fields_088.py`
- 验证方式：临时库回填测试；8090迁移结果v1.20.4-7回填、v1.20.8保留16条；dry-run幂等。

## 迁移执行

- 8090备份：`release/_ops-8090-v1209/coord-before-case-fields-088.db`（27M）。
- 执行：容器内脚本对`/data/tableflow.db` `tableflow2` apply；新增`来源bug`、删除`来源规格`桥接、合并16条case、回填4个旧版本清单；warnings/conflicts=0。
- 未部署；旧后端暂不支持新字段归属校验（旧字段桥接已移除），部署新后端前旧后端写case会失败；读侧和其余写路径正常。

## 验证

- 后端全量：`742 passed`（新增3项迁移测试）。
- 规则：P19；`rules.md`重生成（33条）。
- 前端无改动。

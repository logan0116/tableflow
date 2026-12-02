# 任务清单：缺陷表字段与关联改造

- **需求**：057-AR
- **规格**：`specs/057-bug-fields/spec.md`
- **计划**：`specs/057-bug-fields/plan.md`
- **生成时间**：2026-12-02
- **生成者**：tf-dev-implement

- [x] T001 实现 US1 删除死字段与统一命名（覆盖场景：057-US1-AS1、057-US1-AS2、057-US1-AS3）｜证据：契约与 8 个项目的缺陷表均无 MS用例号；「验证用例」统一改名「关联用例」
- [x] T002 实现 US2 发现与解决版本改为关联（覆盖场景：057-US2-AS1、057-US2-AS2、057-US2-AS3、057-US2-AS4）｜证据：缺陷表两字段为 relation、target 版本表、带 relation_must_exist；数据迁移脚本 backend/scripts/migrate_bug_fields_057.py
- [x] T003 实现 US3 版本表缺陷列拆为两列（覆盖场景：057-US3-AS1、057-US3-AS2、057-US3-AS3、057-US3-AS4、057-US3-AS5）｜证据：版本表新增本版发现与本版发现数，前端 version-grouping.ts 分出 ver-bug-new 组
- [x] T004 补齐单元测试（覆盖上述全部实现项）｜证据：backend/tests/test_bug_fields_057.py 覆盖同步、移入移出、目标不存在与用例归属
- [x] T005 更新文档与契约引用（如涉及）｜证据：062 起 board@5.yaml 已补六字段定义与四条关联边
- [x] T006 跑通全量测试并记录结果（覆盖上述全部实现项）｜证据：全量 pytest 536 passed（2026-12-02 基线）

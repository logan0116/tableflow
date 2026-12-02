# 任务清单：发现版本不可变

- **需求**：067-AR
- **规格**：`specs/067-immutable-found-version/spec.md`
- **计划**：`specs/067-immutable-found-version/plan.md`
- **生成时间**：2026-12-02
- **生成者**：tf-dev-implement

- [x] T001 实现 US1 发现版本创建后不可修改（覆盖场景：067-US1-AS1、067-US1-AS2、067-US1-AS3）｜证据：write_service.py 新增 IMMUTABLE_FIELDS 与 _reject_immutable_edit，update_row 对新旧值不同即拒绝、相同放行，create_row 不套用
- [x] T002 实现 US2 版本归属保持稳定（覆盖场景：067-US2-AS1、067-US2-AS2、067-US2-AS3）｜证据：拒绝不产生数据改动，测试断言两个版本行集合不变；删除缺陷仍从本版发现移出，删除后可重建
- [x] T003 补齐单元测试（覆盖上述全部实现项）｜证据：test_found_version_is_immutable 断言 400 与两侧集合不变，test_same_found_version_is_allowed 断言幂等放行
- [x] T004 更新文档与契约引用（如涉及）｜证据：CHANGELOG 1.5.7 记录该规则与纠正方式
- [x] T005 跑通全量测试并记录结果｜证据：全量 pytest 537 passed

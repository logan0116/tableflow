# 任务清单：发现版本不可变

- **需求**：067-AR
- **规格**：`specs/067-immutable-found-version/spec.md`
- **计划**：`specs/067-immutable-found-version/plan.md`
- **生成时间**：2026-12-02
- **生成者**：lead

- [x] T001 拒绝缺陷的发现版本变更，创建时仍可设定（覆盖场景：067-US1-AS1、067-US1-AS3）｜证据：write_service.py 新增 IMMUTABLE_FIELDS 与 _reject_immutable_edit，update_row 对新旧值不同即 raise，create_row 不套用；测试 test_found_version_is_immutable 断言 400
- [x] T002 相同值提交放行（覆盖场景：067-US1-AS2）｜证据：校验比较新旧值，list 相等即跳过
- [x] T003 拒绝无副作用，删除缺陷仍是移除归属的合法路径（覆盖场景：067-US2-AS1、067-US2-AS2）｜证据：测试同时断言被拒后两个版本行集合不变；test_delete_bug_detaches_from_version 仍通过
- [x] T004 同步受影响用例并跑全量（覆盖场景：067-US2-AS1）｜证据：057 的移入移出用例改为不可修改，064 的单值用例改到创建路径；全量 pytest 536 passed

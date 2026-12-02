# 任务清单：导入重建与用例归属

- **需求**：065-AR
- **规格**：`specs/065-import-ownership/spec.md`
- **计划**：`specs/065-import-ownership/plan.md`
- **生成时间**：2026-12-02
- **生成者**：lead

- [x] T001 播种后按缺陷发现版本重建版本行本版发现（覆盖场景：065-US1-AS1）｜证据：seed.py 新增 _rebuild_found_bugs，在 write_seed 提交前调用；测试 test_seed_rebuilds_found_collection 读回 v-found=['BUG-01']
- [x] T002 重建幂等且未迁移项目跳过（覆盖场景：065-US1-AS2）｜证据：重建按期望集合与当前集合比较，相同即跳过；字段缺失或非关联类型直接跳过
- [x] T003 更新期校验用例归属（覆盖场景：065-US2-AS1、065-US2-AS3）｜证据：update_row 对 case 表调用 _check_case_ownership；测试清空来源规格返回 400 且提示归属
- [x] T004 声明缺陷与来源规格并存时两侧都建立（覆盖场景：065-US2-AS2）｜证据：_check_case_ownership 不再提前返回；测试 test_link_bug_with_spec_links_both 断言缺陷侧包含 C3
- [x] T005 发布条件依赖链上的字段拒绝人工覆盖（覆盖场景：065-US3-AS1）｜证据：calculation._gate_closure 计算依赖闭包，set_override 命中即拒绝；测试返回 400「发布条件的输入」
- [x] T006 悬空引用记录告警（覆盖场景：065-US3-AS2）｜证据：_compute_relation_kind 在 dangling 大于 0 时写 warning；测试用 caplog 断言日志含「悬空」
- [x] T007 新增测试并跑全量（覆盖场景：065-US1-AS1）｜证据：新增 test_gate_integrity_065.py 五条用例，全量 pytest 535 passed

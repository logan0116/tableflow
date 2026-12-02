# 任务清单：闸门输入的写入期保护

- **需求**：064-AR
- **规格**：`specs/064-gate-integrity/spec.md`
- **计划**：`specs/064-gate-integrity/plan.md`
- **生成时间**：2026-12-02
- **生成者**：lead

- [x] T001 系统维护字段写入拒绝，内部同步走 internal 通道（覆盖场景：064-US1-AS1）｜证据：write_service.py 新增 SYSTEM_MAINTAINED_FIELDS 与 _reject_system_maintained，create_row/update_row 加 internal 参数，_sync_found_bugs 传 internal=True
- [x] T002 删除缺陷时从版本行本版发现移出（覆盖场景：064-US1-AS2）｜证据：_detach_bug_from_versions 在 delete_row 中对 bug 表调用；测试 test_delete_bug_detaches_from_version 通过
- [x] T003 删除仍被缺陷引用的版本行拒绝（覆盖场景：064-US1-AS3）｜证据：_reject_delete_of_referenced_version 检查发现版本与解决版本；测试断言错误信息含 BUG-01
- [x] T004 语义字段改名拒绝（覆盖场景：064-US2-AS1）｜证据：update_field 查询原字段名，命中 SEMANTIC_FIELDS 且新名不同即 raise；测试 test_rename_semantic_field_is_rejected 通过
- [x] T005 语义字段删除拒绝（覆盖场景：064-US2-AS2）｜证据：delete_field 在计算字段引用检查前增加 SEMANTIC_FIELDS 判断
- [x] T006 执行结果 pass 时证据必填（覆盖场景：064-US3-AS1、064-US3-AS2）｜证据：evidence_integrity 空证据分支检查 RESULT_NAME；无证据返回 400、带证据 200 两个测试通过
- [x] T007 发现与解决版本单值约束（覆盖场景：064-US3-AS3）｜证据：SINGLE_VALUE_RELATIONS 在 _validate_values 中限制长度；测试 test_single_value_relation_is_enforced 通过
- [x] T008 新增保护测试并跑全量（覆盖场景：064-US1-AS1）｜证据：新增 backend/tests/test_gate_integrity_064.py 七条用例，全量 pytest 529 passed

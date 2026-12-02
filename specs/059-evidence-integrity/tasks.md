# 任务清单：验收证据的真实性

- **需求**：059-AR
- **规格**：`specs/059-evidence-integrity/spec.md`
- **计划**：`specs/059-evidence-integrity/plan.md`
- **生成时间**：2026-12-02
- **生成者**：tf-dev-implement

- [x] T001 实现 US1 每条用例必须有独立证据（覆盖场景：059-US1-AS1、059-US1-AS2、059-US1-AS3）｜证据：backend/tests/test_evidence_integrity_059.py::test_same_evidence_shared_rejected、test_own_evidence_allowed 通过
- [x] T002 实现 US2 界面类用例必须有页面实测证据（覆盖场景：059-US2-AS1、059-US2-AS2、059-US2-AS3）｜证据：backend/tests/test_evidence_integrity_059.py::test_interface_case_rejects_code_evidence 等三例通过
- [x] T003 实现 US3 开发验收核对任务与证据（覆盖场景：059-US3-AS1、059-US3-AS2、059-US3-AS3）｜证据：backend/tests/test_evidence_integrity_059.py::test_checked_tasks_without_evidence_block 等三例通过
- [x] T004 补齐单元测试（覆盖上述全部实现项）｜证据：同文件八例全绿（pytest -q 515 passed）
- [x] T005 更新文档与契约引用（如涉及）｜证据：契约与技能说明同步：执行记录新增验证方式字段，任务行带证据位
- [x] T006 跑通全量测试并记录结果｜证据：backend/.venv/bin/python -m pytest -q -> 515 passed

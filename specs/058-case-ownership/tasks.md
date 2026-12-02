# 任务清单：用例归属的创建期约束

- **需求**：058-AR
- **规格**：`specs/058-case-ownership/spec.md`
- **计划**：`specs/058-case-ownership/plan.md`
- **生成时间**：2026-12-02
- **生成者**：tf-dev-implement

- [x] T001 实现 US1 无归属的用例创建被拒绝（覆盖场景：058-US1-AS1、058-US1-AS2、058-US1-AS3）｜证据：write_service 的 _check_case_ownership 在来源规格与 link_bug 都缺失时返回 400
- [x] T002 实现 US2 缺陷侧归属的写入路径成立（覆盖场景：058-US2-AS1、058-US2-AS2、058-US2-AS3）｜证据：_link_case_to_bug 一次写入两侧引用；065 起更新期也校验归属
- [x] T003 补齐单元测试（覆盖上述全部实现项）｜证据：backend/tests/test_bug_case_link_052.py 与 test_gate_integrity_065.py 覆盖创建期与更新期
- [x] T004 更新文档与契约引用（如涉及）｜证据：062 起契约 case.indep 改为非必填，058 的归属规则写入 rules.case_needs_spec
- [x] T005 跑通全量测试并记录结果（覆盖上述全部实现项）｜证据：全量 pytest 536 passed（2026-12-02 基线）

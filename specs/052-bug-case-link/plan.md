# 实现计划：缺陷与验证用例关联

- **需求**：052-AR
- **规格**：`specs/052-bug-case-link/spec.md`
- **生成时间**：2026-12-01
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 缺陷可以关联验证用例（P1）

- 覆盖场景：052-US1-AS1、052-US1-AS2、052-US1-AS3
- 实现要点：缺陷表新增「验证用例」relation→用例表（可多值，展示用例名）；空值为空数组；关联目标不存在由 `relation_must_exist` 在写入期返回 400。「MS用例号」文本保留不动。
- 影响面：缺陷表字段、`data/load_tableflow.py` 的重建定义。
- 验证方式：字段存在性与关联写入的接口测试。

### US2 测试设计硬性纳入缺陷用例（P1）

- 覆盖场景：052-US2-AS1、052-US2-AS2、052-US2-AS3
- 实现要点：`tf-test-plan` 新增 `_include_bug_cases`：读版本「Bug管理」，逐条取缺陷的「验证用例」，为空则 `SkillFailure` 并指名缺陷；非空则建 `<版本>--<用例号>` 执行行并合并进 `ver.测试用例`。缺陷表无该字段时跳过（未迁移项目）。本版无缺陷时不做额外要求。
- 影响面：`skills/tf-test-plan/scripts/tf_test_plan.py`（ALLOWED 增加 bug）。
- 验证方式：`test_bug_case_link_052.py` 覆盖无缺陷、无字段、缺用例三个分支。

### US3 测试验收以用例通过为主判据（P2）

- 覆盖场景：052-US3-AS1、052-US3-AS2、052-US3-AS3
- 实现要点：服务端 `NODE_REQUIREMENTS["test_accept"]` 去掉缺陷与变更单两项，只留「本版用例全部执行」；`tf-test-check` 把两项降为旁证检查（恒真、只报状态），阻断项仅保留执行结果未通过、用例未执行。
- 影响面：`backend/src/tableflow/version_stage.py`、`skills/tf-test-check/scripts/tf_test_check.py`、契约 `board@5` 的 `test_accept_gate` 与 `version_stage_gate_consistency`。
- 验证方式：原「缺陷未清必须 400」的两条用例改写为「缺陷/变更单未清也放行」。

## 验证

- 单测范围：`backend/tests/test_bug_case_link_052.py` 3 例；`test_version_stage_025.py` 两条闸门用例改写。
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：488 通过

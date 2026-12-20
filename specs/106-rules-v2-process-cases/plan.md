# 实现计划：RULES_v2 新增设计规则专项用例

- **需求**：106-AR
- **规格**：`specs/106-rules-v2-process-cases/spec.md`
- **基线修订**：首次

## 实现项

### US1 版本与六灯设计规则的专项回归（P1）

- 覆盖场景：106-US1-AS1、106-US1-AS2、106-US1-AS3
- 实现要点：以建版、第一灯、第二灯真实技能入口复用既有 e2e 回归；新增 `backend/tests/test_rules_v2_process_cases_106.py` 对结构下限、范围拆分与孤儿检测做专项断言，标注 `R-PLAN-008`、`R-STAGE-017`、`R-STAGE-018`。
- 影响面：建版/六灯技能测试与规则测试索引。
- 验证方式：运行相关技能 tests 与全量 pytest。

### US2 登记与初始化设计规则的专项回归（P1）

- 覆盖场景：106-US2-AS1、106-US2-AS2、106-US2-AS3、106-US2-AS4、106-US2-AS5
- 实现要点：为 `R-REG-008/009/010`、`R-INIT-007/008` 的登记分类、依赖需求、用例预检、onboard 与联测证据补充规则标记，复用并核对既有端到端测试断言。
- 影响面：登记/用例/初始化技能测试索引。
- 验证方式：运行相关技能与 API tests 与全量 pytest。

### US3 发布重放与版本处置失败对账的专项回归（P1）

- 覆盖场景：106-US3-AS1、106-US3-AS2、106-US3-AS3
- 实现要点：新增 `R-REL-009` 发布幂等/同名标签冲突断言；复用 `R-REL-010` 版本处置测试并标注规则编号。
- 影响面：发布技能测试与规则索引。
- 验证方式：运行 `test_release_close_092.py`、`test_skill_register_bug_default_094.py` 及全量 pytest。

## 验证

- 单测范围：相关技能/API 测试 + `backend/tests/test_rules_v2_process_cases_106.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

# 实现计划：版本用例清单与第四灯闭合

- **需求**：087-AR
- **规格**：`specs/087-version-case-manifest/spec.md`
- **生成时间**：2026-12-17
- **基线修订**：首次
- **生成者**：手工设计（v1.20.8）

## 实现项

### US1 版本有显式设计用例清单（P1）

- 覆盖场景：087-US1-AS1、087-US1-AS2、087-US1-AS3、087-US1-AS4
- 实现要点：模板/契约新增`版本.用例清单`（relation→case）并保留`测试用例`（→run）；`tf-test-plan`只写设计清单，不写run/测试用例；旧项目缺字段明确提示。
- 影响面：`data/template_board5.py`、`specs/019-test-contract/board@5.yaml`、`skills/tf-test-plan/scripts/tf_test_plan.py`
- 验证方式：模板/契约测试；`test_skill_test_plan_087.py`。

### US2 tf-test-plan内部调用create-case并选用例（P1）

- 覆盖场景：087-US2-AS1、087-US2-AS2、087-US2-AS3、087-US2-AS4、087-US2-AS5、087-US2-AS6
- 实现要点：删除旧spec派生；内部调用create-case说明；自动规格来源case、`--link-case`、`--reuse-from`/`--case`、全部bug关联用例；无关case不自动纳入。
- 影响面：`skills/tf-test-plan/SKILL.md`、`skills/tf-test-plan/scripts/tf_test_plan.py`、`skills/tf-create-case/SKILL.md`
- 验证方式：`test_test_plan_writes_case_manifest_including_all_bug_cases_without_runs`、`test_test_plan_explicit_link_case_outside_version_specs`、`test_test_plan_requires_cases_for_specs_instead_of_deriving`、复用回归。

### US3 第四灯闭合与追加门禁（P1）

- 覆盖场景：087-US3-AS1、087-US3-AS2、087-US3-AS3、087-US3-AS4、087-US3-AS5、087-US3-AS6
- 实现要点：`tf-test-plan`第四灯门禁、追加保持二灯done并退回三四灯；`tf-dev-check`闭合校验（空清单/规格/已知bug）、发布测试版本、旧项目跳过。
- 影响面：`skills/tf-test-plan/scripts/tf_test_plan.py`、`skills/tf-dev-check/scripts/tf_dev_check.py`、`skills/tf-dev-check/SKILL.md`
- 验证方式：`test_test_plan_append_before_fourth_resets_dev_lights_and_after_fourth_rejects`、闭合纯函数测试。

## 配套/后续

- 测试阶段从闭合`版本.用例清单`生成run（`tf-test-implement`）列为配套项，本版不实现；`tf-test-plan`已停写run。
- 三来源字段迁移与旧版本回填单独做、可插队。
- 端到端测试、前端测试与构建全量回归。

## 验证

- 单测范围：新增087测试、契约/模板测试、旧test-plan测试更新、全量回归。
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`；`cd frontend && npm test && npm run build`。
- 已通过：后端`738 passed`；前端测试/构建通过（本轮仅改skill/契约/模板，前端无改动）。

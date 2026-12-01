# 实现计划：开发验收改为 speckit 流程完备审查

- **需求**：049-AR
- **规格**：`specs/049-dev-check-completeness/spec.md`
- **生成时间**：2026-12-01
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 阶段状态不齐时开发验收不通过（P1）

- 覆盖场景：049-US1-AS1、049-US1-AS2、049-US1-AS3
- 实现要点：`tf_dev_check` 的规格循环增加阶段检查，读取八个中文阶段字段（constitution/specify/clarify/analyze/checklist/plan/task/implement）。判据：除 `implement` 外允许 `na`，其余必须为 `done`；`implement` 必须 `done`。缺项进入 `blockers`，错误信息按「规格编号 + 阶段名 + 当前值」逐条给出。
- 影响面：`skills/tf-dev-check/scripts/tf_dev_check.py`（`main` 规格循环）。
- 验证方式：技能单测把某规格 `speckit-plan状态` 置 `todo`，断言返回 `failed` 且错误含该规格与阶段名。

### US2 产物文件不完整时开发验收不通过（P1）

- 覆盖场景：049-US2-AS1、049-US2-AS2、049-US2-AS3
- 实现要点：新增 `check_artifacts(repo_root, spec_dir)`：`spec.md`/`plan.md`/`tasks.md` 必须存在且文件非空；`tasks.md` 用 `- [ ]` 统计未勾选项，必须为 0；复用 `tf_dev_plan.structure_numbers` 的 039 口径（US≥2、场景≥5、FR≥6、边界≥3）。规格目录取 `indep` 的「规格目录」字段。
- 影响面：`tf_dev_check.py`（新增函数与调用）；与 `tf-dev-plan` 的结构统计口径保持一致，不复制第二套。
- 验证方式：单测清空 `tasks.md`、删除 `plan.md` 各跑一次，断言失败并指出具体文件与条数。

### US3 不做单测复跑（P1）

- 覆盖场景：049-US3-AS1、049-US3-AS2
- 实现要点：全程不调用 subprocess 执行 pytest；`implement=done` 视为开发节点已采集的单测证据，直接采纳。技能文档与报告注明该边界。
- 影响面：`tf_dev_check.py`（保持无测试命令调用），`SKILL.md` 说明补一句。
- 验证方式：单测 monkeypatch `subprocess.run` 断言未被调用；阶段与产物齐备时判定仍通过。

## 验证

- 单测范围：`backend/tests/test_skills_041.py` 增加 `tf-dev-check` 暴露的 pytest 用例，或新建 `backend/tests/test_dev_check_049.py`；覆盖阶段缺失、产物缺失、tasks 未勾选、结构不达标、无 subprocess 调用五类。
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：待跑

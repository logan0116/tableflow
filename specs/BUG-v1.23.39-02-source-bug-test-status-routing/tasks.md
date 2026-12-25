# 缺陷修复任务清单：BUG-v1.23.39-02

- **缺陷**：`BUG-v1.23.39-02`
- **修复版本**：`v1.23.40`
- **计划**：`specs/BUG-v1.23.39-02-source-bug-test-status-routing/plan.md`

- [x] T001 来源缺陷解析与失败登记原缺陷 failed（覆盖：BUG-v1.23.39-02-C02、C03、C06）｜证据：`skills/tf-test-check/scripts/tf_test_check.py` 新增 `_case_source_bugs`/`_write_bug_status_targets` 与 `--operation-id`；`backend/tests/test_bugfix_v12340_requirement_state_and_bug_flow.py::test_1240_source_bug_failure_registers_original_failed_without_new_bug` 真实 uvicorn+CLI dry-run 零写入/apply 登记 `BUG-1` 测试状态 `failed`、不生成候选、不新建缺陷、不触发 dropped，通过。
- [x] T002 来源缺陷通过登记 passed 并允许⑥正常 done（覆盖：BUG-v1.23.39-02-C04）｜证据：`test_1240_source_bug_pass_registers_passed_and_allows_six_done` 通过（bug `passed`、⑥`done`、无新缺陷、不改历史）。
- [x] T003 幂等/重放/混合失败去重与无来源新失败候选（覆盖：BUG-v1.23.39-02-C03、C05、C06）｜证据：`test_1240_mixed_failures_dedupe_and_only_unsourced_candidate`、`test_skill_test_plan_087` 等通过；`tf_test_check.py` 对已是目标状态跳过且不重复审计、来源缺陷失败不混入候选、同用例/缺陷去重；全量 `release/_ops-8090-tableflow2-v12340/pytest-full.log`。
- [x] T004 来源缺陷悬空/异常拒绝零写入与定位（覆盖：BUG-v1.23.39-02-C07）｜证据：`test_1240_dangling_source_bug_rejected_zero_write` 通过（返回失败包含用例与缺失缺陷编号、缺陷/版本/run/审计零写入、不生成候选不改来源）。
- [x] T005 职责边界与规则/技能/文档同步（覆盖：BUG-v1.23.39-02-C08）｜证据：`docs/rules/current/platform/dual-state.yaml`、`process/register.yaml`、`process/test.yaml`、`objects/bug.yaml`、`objects/case.yaml`、`skills/tf-test-check/SKILL.md`、`skills/tf-register/SKILL.md`、`skills/tf-test-implement/SKILL.md`、README/AGENTS；`test_1240_docs_rules_contracts_skills_consistent`；`check_contracts.py`/`check_contract_drift.py`/`check_skill_fields.py --strict`/`check_rules.py`/`build_rules_doc.py --check` 通过。
- [x] T006 全量/静态/前端/业务闭环与浏览器证据（覆盖：BUG-v1.23.39-02-C08）｜证据：`backend` ruff、全量 pytest（`release/_ops-8090-tableflow2-v12340/pytest-full.log` 1113 passed）；`test_business_flow_validation_135.py`、`test_flow_validation_portable_149.py`（110+ steps 成功/失败注入）；`frontend` tsc/test/build、`scripts/contrast_check.py`；真实浏览器 `release/_ops-8090-tableflow2-v12340/browser/ui-verification.json` 与 `v12340-progress-*.png`。
- [x] T007 安装副本同步与看板③④回执（覆盖：BUG-v1.23.39-02-C08）｜证据：`.dsh/skills` 与 `~/.dsh/skills` 均安装并 `sha256sum -c MANIFEST.sha256` 全部通过，与仓库 `skills/` 一致（见 `release/_ops-8090-tableflow2-v12340/install-skills.log`）；③④ `tf-dev-implement`/`tf-dev-check` dry-run/apply 回执与回读详见本版交接与 release 目录。

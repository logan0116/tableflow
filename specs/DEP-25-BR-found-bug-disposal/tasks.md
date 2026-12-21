# Tasks: DEP-25-BR 本版发现非空版本处置

- **规格**：`specs/DEP-25-BR-found-bug-disposal/spec.md`
- **计划**：`specs/DEP-25-BR-found-bug-disposal/plan.md`

- [x] T001 后端 bug-found 处置统一口径与幂等/并发锁（覆盖：DEP-25-BR-C01/C02/C03/C04/C06）｜证据：`backend/src/tableflow/version_bug_flow.py`；`backend/tests/test_found_bug_version_disposal_dep25.py`
- [x] T002 后端⑥门禁/普通关闭/发布预检/发布统一拒绝本版发现非空绕过（覆盖：DEP-25-BR-C02/C05）｜证据：`backend/src/tableflow/version_stage.py`、`write_service.py`、`version_release.py`；新增回归
- [x] T003 旧契约缺本版发现/关闭字段与悬空计算字段兼容（覆盖：DEP-25-BR-C04）｜证据：`version_bug_flow.py`、`calculation.py`、`tf_register.py`；新增回归
- [x] T004 tf-register 确认单 version_effect/版本基线绑定/按版本聚合单次处置/失败恢复（覆盖：DEP-25-BR-C01/C04/C06/C07）｜证据：`skills/tf-register/scripts/tf_register.py`、`SKILL.md`
- [x] T005 tf-release drop-for-bug 新口径与普通关闭/close-drafts/发布拒绝（覆盖：DEP-25-BR-C03/C04/C05/C07）｜证据：`skills/tf-release/scripts/tf_release.py`、`SKILL.md`
- [x] T006 tf-test-check 成功路径本版发现非空拒绝⑥done、失败登记后联动处置（覆盖：DEP-25-BR-C02/C03/C07）｜证据：`skills/tf-test-check/scripts/tf_test_check.py`、`SKILL.md`
- [x] T007 规则/契约/094 增补/RULES.md/技能文档同步（覆盖：DEP-25-BR-C07）｜证据：`docs/rules/current/**`、`docs/rules/contracts/board@8.yaml`、`docs/RULES.md`、`specs/094-bug-default-version/spec.md`
- [x] T008 新增回归并保持既有 094/096/098/100/134 等回归通过；后端全量/ruff/静态/前端测试构建（覆盖：DEP-25-BR-C08）｜证据：`backend/tests/test_found_bug_version_disposal_dep25.py`、完整命令与结果见 `release/_ops-8090-tableflow2-v12321/verify-summary.md`

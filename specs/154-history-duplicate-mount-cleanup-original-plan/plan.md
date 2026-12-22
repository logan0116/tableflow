# 实现计划：历史重复挂载清理保留最早版本原计划与只读边界

- **需求**：154-AR
- **规格**：`specs/154-history-duplicate-mount-cleanup-original-plan/spec.md`
- **生成时间**：2026-12-22
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 最早持有版本保留原计划并保持只读（P0）

- 覆盖场景：154-US1-AS1、154-US1-AS2、154-US1-AS3、154-US1-AS4
- 实现要点：在 `lifecycle_flow.py` 新增统一 cleanup 预检/判定模型：按版本语义序（技能端 `plan_cleanup` 与服务端 `_cleanup_semver` 同口径）确定最早持有/最早版本为保留版本；保留版本、已验收/已闭合原计划（开发验收 done 或测试验收 done/failed）、`sealed`、`released`、`dropped` 版本以及交付记录 sealed/released 目标统一只读拒绝；后续重复版本单条/批量 cleanup 仅移除显式目标的重复挂载，保留最早版本与非目标版本范围、原计划、灯位、账本和历史证据；`version_alive.scope_readonly_reasons` 统一只读边界，`spec_lifecycle.drop_spec` 对只读持有版本拒绝 drop。
- 影响面：`backend/src/tableflow/lifecycle_flow.py`、`version_alive.py`、`spec_lifecycle.py`、`skills/tf-lifecycle/scripts/tf_lifecycle.py`。
- 验证方式：`backend/tests/test_cleanup_original_plan_154.py` 覆盖最早/只读/已完成目标拒绝与后续重复清理；139/153 回归保持。

### US2 清理前预览、备份与变更审计（P0）

- 覆盖场景：154-US2-AS1、154-US2-AS2、154-US2-AS3、154-US2-AS4
- 实现要点：服务端提供 `/versions/{v}/cleanup/preview`（及 body `preview`/`dry_run`）与项目级批量 `/cleanup`、`/cleanup/preview` 入口；预览只读输出保留版本及依据、目标版本、对象清单、影响范围、拒绝项/歧义、确认号与预期基线，全程零业务写入/零备份/零审计/零灯位；应用同事务先固化 `cleanup_backups`（受影响版本行/关系/原计划事实、computed_values、对象行、账本与范围快照）并写 `cleanup_audits`（保留/目标/对象/操作号/操作者/原因/时间/备份关联），再经 `write_service.update_row(allow_version_scope_update=True)` 清理；任一步失败整批回滚、无半清理/孤儿备份，失败审计脱敏；预览后状态/基线/确认号变化按 409 冲突拒绝并要求重新预览；技能端 `--dry-run`/`--apply`/`--reason`/`--operation-id`/`--expected-revision`/`--confirm` 与服务端统一。
- 影响面：`backend/src/tableflow/lifecycle_flow.py`、`app.py`、`db.py`、`contract_binding.py`（预览只读鉴权不递增写代次）、`skills/tf-lifecycle`。
- 验证方式：`backend/tests/test_cleanup_original_plan_154.py` 覆盖预览零副作用、备份/审计字段、故障注入回滚、批量整批零写入、基线冲突与歧义；`test_skill_e2e_083.py`/`test_skill_dual_state_121.py` 兼容。

### US3 受管边界、普通命令隔离与既有行为保留（P1）

- 覆盖场景：154-US3-AS1、154-US3-AS2、154-US3-AS3
- 实现要点：普通 PATCH、批量写、unlink、drop 与旧契约/非受管入口不得摘除已验收/已闭合原计划版本需求；drop 使用统一只读边界拒绝零写入；无重复/目标已无重复按幂等 no-op 不写业务/备份/审计/灯位；旧契约 `board@5/6/7` 走原 cleanup 兼容路径，不误套 board@8 新规则；同步规则源 `R-DUP-154-001~011`、`docs/RULES.md`、ID 映射、技能文档/帮助与测试。
- 影响面：`lifecycle_flow.py`、`spec_lifecycle.py`、`app.py`、`docs/rules/current/process/lifecycle.yaml`、`docs/proposals/rules-id-map.yaml`、`docs/RULES.md`、`skills/tf-lifecycle`。
- 验证方式：`backend/tests/test_cleanup_original_plan_154.py` 覆盖 no-op、drop 旁路拒绝；139/144/145/146/147/152/DEP-25-BR 全量回归与静态/前端检查。

## 验证

- 单测范围：`backend/tests/test_cleanup_original_plan_154.py` 及 139/144/145/146/147/152/DEP-25-BR/旧契约回归。
- 验证命令：`backend/.venv/bin/python -m pytest -q`、ruff、契约/漂移/规则/技能字段检查与前端测试构建。
- 结论：实现与专项回归通过；全量后端、静态检查及前端测试构建结果记录于 `release/_ops-8090-tableflow2-v12325/verify-summary.md`。

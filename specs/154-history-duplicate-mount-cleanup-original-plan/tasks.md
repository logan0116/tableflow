# 任务清单：历史重复挂载清理保留最早版本原计划与只读边界

- **需求**：154-AR
- **规格**：`specs/154-history-duplicate-mount-cleanup-original-plan/spec.md`
- **计划**：`specs/154-history-duplicate-mount-cleanup-original-plan/plan.md`
- **生成时间**：2026-12-22
- **生成者**：tf-dev-implement

- [x] T001 实现 US1 最早持有版本保留原计划并保持只读（覆盖场景：154-US1-AS1、154-US1-AS2、154-US1-AS3、154-US1-AS4）｜证据：`lifecycle_flow.py` 统一保留/只读判定、`version_alive.scope_readonly_reasons`、`spec_lifecycle.drop_spec` 守卫；`backend/tests/test_cleanup_original_plan_154.py` 通过。
- [x] T002 实现 US2 清理前预览、备份与变更审计（覆盖场景：154-US2-AS1、154-US2-AS2、154-US2-AS3、154-US2-AS4）｜证据：`lifecycle_flow.py`/`app.py` 预览零写入、`cleanup_backups`/`cleanup_audits` 同事务写入、基线确认与批量整批回滚、`tf_lifecycle.py` 技能端统一；专项测试预览/审计/故障注入/批量/冲突/歧义用例通过。
- [x] T003 实现 US3 受管边界、普通命令隔离与既有行为保留（覆盖场景：154-US3-AS1、154-US3-AS2、154-US3-AS3）｜证据：只读版本 PATCH/批量/unlink/drop 零写入、no-op 幂等、旧契约兼容路径；`backend/tests/test_cleanup_original_plan_154.py` 与 139/153 等回归通过。
- [x] T004 补齐单元测试（覆盖上述全部实现项）｜证据：新增 `backend/tests/test_cleanup_original_plan_154.py` 5 项专项测试通过，覆盖保留/只读/预览/备份/审计/故障注入/批量/幂等/歧义。
- [x] T005 更新文档与契约引用（如涉及）｜证据：`docs/rules/current/process/lifecycle.yaml` 新增 R-DUP-154-001~011、`docs/proposals/rules-id-map.yaml` 登记、`docs/RULES.md` 重新生成；`skills/tf-lifecycle` 文档/帮助同步并校验两处 MANIFEST。
- [x] T006 跑通全量测试并记录结果｜证据：后端全量 pytest、ruff、契约/漂移/规则/技能字段、前端 tsc/test/build 结果记录于 `release/_ops-8090-tableflow2-v12325/verify-summary.md`。

# 任务清单：跨版本重挂后按当前有效挂载版本确定唯一测试责任

- **需求**：158-AR
- **规格**：`specs/158-remount-test-responsibility/spec.md`
- **计划**：`specs/158-remount-test-responsibility/plan.md`
- **生成时间**：2026-12-22
- **生成者**：tf-dev-implement

- [x] T001 实现 US1 以当前有效挂载版本及委派确定唯一测试责任人（覆盖场景：158-US1-AS1、158-US1-AS2、158-US1-AS3、158-US1-AS4）｜证据：`backend/src/tableflow/dual_state.py` `resolve_current_effective_mount`/`resolve_test_responsibility` 与 `validate_row_write` 接入；`backend/tests/test_remount_test_responsibility_158.py` 目标乙/来源甲/无委派/责任人变更用例通过。
- [x] T002 实现 US2 跨版本全生命周期与三类对象统一约束（覆盖场景：158-US2-AS1、158-US2-AS2、158-US2-AS3、158-US2-AS4）｜证据：三类对象挂载关系与普通/批量/受管入口同一校验、歧义候选拒绝；专项测试三类对象、重挂前后与歧义用例通过。
- [x] T003 实现 US3 规则边界、历史保留与既有行为兼容（覆盖场景：158-US3-AS1、158-US3-AS2、158-US3-AS3）｜证据：142-AR na 轮次保留、开发/非责任人/批量拒绝与脱敏审计、旧契约早退兼容；专项测试 na/旁路用例与既有 142/148/152 等回归通过。
- [x] T004 补齐单元测试（覆盖上述全部实现项）｜证据：新增 `backend/tests/test_remount_test_responsibility_158.py` 7 项专项测试通过，覆盖责任边界、无委派不外退、变更、重挂前后、三类对象、歧义与 na/旁路。
- [x] T005 更新文档与契约引用（如涉及）｜证据：`docs/rules/current/platform/dual-state.yaml` 新增 R-RSP-158-001~011、`docs/proposals/rules-id-map.yaml` 登记、`docs/RULES.md` 重新生成；tf-test-implement/tf-test-check 文档/帮助同步并校验两处 MANIFEST。
- [x] T006 跑通全量测试并记录结果｜证据：后端全量 pytest、ruff、契约/漂移/规则/技能字段、前端 tsc/test/build 结果记录于 `release/_ops-8090-tableflow2-v12325/verify-summary.md`。

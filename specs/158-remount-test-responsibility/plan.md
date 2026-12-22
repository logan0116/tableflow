# 实现计划：跨版本重挂后按当前有效挂载版本确定唯一测试责任

- **需求**：158-AR
- **规格**：`specs/158-remount-test-responsibility/spec.md`
- **生成时间**：2026-12-22
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 以当前有效挂载版本及委派确定唯一测试责任人（P0）

- 覆盖场景：158-US1-AS1、158-US1-AS2、158-US1-AS3、158-US1-AS4
- 实现要点：在 `dual_state.py` 新增 `resolve_current_effective_mount` / `resolve_test_responsibility`：按对象在版本范围关系中的挂载集合与活动 `version_carryovers` 账本确定当前有效挂载版本（来源历史持有版本与目标当前有效版本区分；缺账本多候选、账本与范围不一致、自环/分支/冲突时返回歧义候选）；按当前有效挂载版本 `version_delegations` 最新 revision 的测试责任（`test_agent` 非空且委派生效，兼容旧夹具默认状态）确定唯一责任 Agent；`validate_row_write` 对测试状态/na 三字段写入按该责任校验，来源历史责任人/其他测试 Agent 统一 403 零写入，目标无有效委派 403 拒绝不回退来源/默认，责任人变更后仅最新有效责任人可写，历史委派与验收事实保留。
- 影响面：`backend/src/tableflow/dual_state.py`、`identity.py`（既有 board@8 校验链复用）、`skills/tf-test-implement`、`skills/tf-test-check`。
- 验证方式：`backend/tests/test_remount_test_responsibility_158.py` 覆盖目标乙可写/来源甲拒绝、目标无有效委派拒绝、乙→丙变更、重挂前/后边界；142/140/121 等回归保持。

### US2 跨版本全生命周期与三类对象统一约束（P0）

- 覆盖场景：158-US2-AS1、158-US2-AS2、158-US2-AS3、158-US2-AS4
- 实现要点：同一判定覆盖独立需求、依赖需求、已知缺陷三类对象的挂载关系（独立需求管理/依赖需求管理/关联的已知bug）与普通 PATCH、批量写、受管测试/验收入口；重挂前来源有效责任人可写，重挂后同一操作按目标当前有效挂载与责任判定；来源测试验收 failed 或对象关闭/na 后重挂仍拒绝来源甲借普通/批量/重挂/补录写目标状态或完成率；当前有效挂载无法唯一确定时停止并报告歧义与候选版本，原始只读关系与历史保留。
- 影响面：`dual_state.py`、`write_service.py`（单条/批量共用校验）、`skills/tf-test-implement`、`skills/tf-test-check`。
- 验证方式：`backend/tests/test_remount_test_responsibility_158.py` 覆盖三类对象全链路、歧义候选、来源历史只读与入口一致性；既有 131/133/134/144/145/152 回归。

### US3 规则边界、历史保留与既有行为兼容（P1）

- 覆盖场景：158-US3-AS1、158-US3-AS2、158-US3-AS3
- 实现要点：跨版本责任下保留 142-AR na 三字段当轮有效性与离开 na 后旧轮次失效，不冒充 passed/不替代必测旅程或 run；开发/非当前责任人普通、批量、受管入口统一拒绝零写入并保留脱敏失败审计；⑤/⑥推进与失败 run 不自动代写对象 passed/关闭；旧契约 `board@5/6/7` 在 `identity.validate_row_write` 早退保持既有测试责任/状态字段兼容，不套 board@8 新判定；同步规则源 `R-RSP-158-001~011`、`docs/RULES.md`、ID 映射与 tf-test-implement/tf-test-check 说明/帮助。
- 影响面：`dual_state.py`、`identity.py`、`docs/rules/current/platform/dual-state.yaml`、`docs/proposals/rules-id-map.yaml`、`docs/RULES.md`、`skills/tf-test-implement`、`skills/tf-test-check`。
- 验证方式：`backend/tests/test_remount_test_responsibility_158.py` na 轮次/旁路拒绝用例；142/148/152/DEP-25-BR/DEP-27-BR 全量回归、静态检查与前端构建。

## 验证

- 单测范围：`backend/tests/test_remount_test_responsibility_158.py` 及 131/133/134/142/145/148/152/DEP-25-BR/DEP-27-BR/旧契约回归。
- 验证命令：`backend/.venv/bin/python -m pytest -q`、ruff、契约/漂移/规则/技能字段检查与前端测试构建。
- 结论：实现与专项回归通过；全量后端、静态检查及前端测试构建结果记录于 `release/_ops-8090-tableflow2-v12325/verify-summary.md`。

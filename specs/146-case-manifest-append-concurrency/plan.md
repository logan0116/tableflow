# 实现计划：④前清单追加安全合并与授权调整边界

- **需求**：146-AR
- **规格**：`specs/146-case-manifest-append-concurrency/spec.md`
- **基线修订**：首次

## 实现项

### US1 ④前普通追加安全合并/旧快照保护与历史保留（P0）

- 覆盖场景：146-US1-AS1、146-US1-AS2、146-US1-AS3
- 实现要点：`backend/src/tableflow/write_service.py` 在版本行写用例清单时，对 board@8 当前测试角色普通写入执行 `_merge_manifest_append`：以服务端当前清单为权威基准，提取提交中的新成员（去重、按提交顺序）追加到当前成员末尾，保留原成员/顺序/已加入历史；旧快照 `[C1]` 追加 `[C1,C3]` 合并为当前+新项而不丢 `C2`；顺序/接近并发提交由写事务内合并保证并集/顺序稳定；重复/无实际新增时 `is_manifest_noop` 在行更新路由返回幂等成功，不写 `write_audit`/业务变更/写入代次/退灯；删除/重排/替换现有成员（无新成员且集合变化）拒绝 409 `manifest_append_only` 零写入；含不存在/非法用例整请求拒绝零写入。`skills/tf-test-plan/scripts/tf_test_plan.py` 写入顺序改为保留现有成员顺序+按序追加新增项，不再整单 `sorted(set(...))` 覆盖顺序。
- 影响面：`backend/src/tableflow/write_service.py`、`backend/src/tableflow/app.py`、`backend/src/tableflow/identity.py`、`backend/src/tableflow/lifecycle_flow.py`、`backend/src/tableflow/contract_binding.py`、`skills/tf-test-plan/scripts/tf_test_plan.py`。
- 验证方式：`backend/tests/test_case_manifest_append_146.py`、130/128/旧契约回归。

### US2 ④后冻结、退灯次数与授权清单调整边界（P0）

- 覆盖场景：146-US2-AS1、146-US2-AS2、146-US2-AS3
- 实现要点：
  - ④开发验收 `done` 或封版后，普通入口任何含清单字段的写入（新成员/重复/空新增/旧快照）一律冻结拒绝零写入，保留原清单/顺序/灯位/run/历史（错误含探索性测试/显式变更流程提示）；`tf-test-plan` 普通调用在 ④ done 时一律拒绝（含无新增重放）。
  - 仅普通追加实际新增（服务端合并后清单元集合变化）时由服务端 `_manifest_rollback_plan` 同事务把完成态「开发」「开发验收」退回 `todo` 一次，`测试设计` 保持 `done`；重复/无新增/拒绝/冻结不退灯；保留 run/历史事实。
  - 新增独立授权清单调整受管命令 `adjust_case_manifest` 与路由 `POST /api/agent/projects/{project_id}/versions/{version_id}/manifest/adjust`（别名 `/case-manifest/adjust`，action `version.manifest.adjust`，仅当前测试责任的测试 Agent）：要求非空 `reason`、整数 `expected_revision`（当前用例清单业务变更次数，冲突 409 `revision_conflict`）、完整目标清单 `cases`（支持别名但不放宽校验）；允许增删改序/冻结后显式调整（冻结后调整同事务重新打开③④并记录原因/审计/历史），独立权限/修订/审计与普通追加以 `manifest_append_only` 清晰隔离。
- 影响面：`backend/src/tableflow/write_service.py`、`backend/src/tableflow/lifecycle_flow.py`、`backend/src/tableflow/app.py`、`backend/src/tableflow/identity.py`、`backend/src/tableflow/contract_binding.py`、`skills/tf-test-plan/scripts/tf_test_plan.py`、`skills/tf-test-plan/SKILL.md`。
- 验证方式：`backend/.venv/bin/python -m pytest -q`（全量 960 passed）、130/128/116 回归、ruff/契约/漂移/规则/技能字段检查与前端测试构建。

## 验证

- 单测范围：`backend/tests/test_case_manifest_append_146.py`
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`
- 结论：通过

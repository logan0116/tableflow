# 实现计划：原计划完成率与重挂载解耦及 135 验证修复

- **需求**：144-AR
- **规格**：`specs/144-original-plan-progress-rate/spec.md`
- **基线修订**：首次

## 实现项

### US1 原计划完整项数与真实完成率不依赖重挂载（P0）

- 覆盖场景：144-US1-AS1、144-US1-AS2、144-US1-AS3
- 实现要点：
  - `data/template_board8.py` 为独立需求/依赖需求的「已完成/总数」及「是否完成」计算字段增加 `progress.mode=original_plan` 口径：原计划分母始终为当前版本原计划成员（不排除 active 顺延成员）；测试结论已定（passed/failed/na）时只有 `passed` 计入，`failed/na` 不计入；测试未执行（pending/doing）时按真实开发完成兜底；按对象类型区分开发完成、测试通过、原计划完成率与有效交付范围。
  - `backend/src/tableflow/calculation.py` 新增 `_active_carry_progress_snapshot` / `_progress_completed`，源版本原计划项在存在显式顺延/重挂载记录时使用账本 `source_dev_status/source_test_status` 快照计算（目标完成后源历史仍为 8/10，不被改写为 passed），目标版本按自身当前真实状态计算；比例分母保留完整原计划成员，不随重挂载数量变化（未重挂/部分/全部/目标完成均保持 8/10）。
  - `backend/src/tableflow/project_migration.py` 迁移到 board@8 时同步为独立需求/依赖需求计算字段写入新 `progress` 口径并在迁移事务内重算；`backend/src/tableflow/identity.py` 初始化/恢复补齐业务表后重算计算字段（迁移/中断恢复项目进度可用）；`docs/rules/contracts/board@8.yaml` 同步规则说明。
  - 保留发布预检、正式发布、普通关闭、有效顺延/重挂载账本（active/stale、目标窗口、代次、审计）既有门禁，不因展示/有效范围口径放宽。
- 影响面：`data/template_board8.py`、`backend/src/tableflow/calculation.py`、`backend/src/tableflow/project_migration.py`、`backend/src/tableflow/identity.py`、`docs/rules/contracts/board@8.yaml`、`backend/tests/test_carryover_recompute_audit_132.py`（旧 dev 完成率断言按真实测试结论更新）、`backend/tests/test_original_plan_progress_144.py`。
- 验证方式：`backend/tests/test_original_plan_progress_144.py`、131/132/140 回归。

### US2 135 自动化逐项真实接口写入回读与四阶段断言（P0）

- 覆盖场景：144-US2-AS1、144-US2-AS2、144-US2-AS3
- 实现要点：
  - 修复 `release/_ops-8090-tableflow2-v1239/validate_business_flow_135.py`：在⑤执行后通过真实受管 HTTP 接口逐项写入并回读源版本 10 项真实测试结论（8 passed / 2 failed）；在未重挂、只重挂 1 项、全部重挂 2 项、目标完成四阶段逐项断言源版本 10 项开发/测试结论（含顺延账本快照）、原计划完成率 8/10、开发完成 10/10、测试通过 8/10、有效交付范围 10/9/8/8 及目标版本自身 0/1→0/2→2/2；保留全部既有步骤与失败注入路径（materialize run 失败 48/49、现场保留）。
  - 增加语义错误注入自检参数 `--inject-wrong-status ROW` / `--inject-wrong-ratio`，断言脚本会失败并输出可定位 expected/actual 差异；更新 `backend/tests/test_business_flow_validation_135.py` 适配新步骤数（113）与阶段/逐项断言，并验证状态/完成率注入失败。
- 影响面：`release/_ops-8090-tableflow2-v1239/validate_business_flow_135.py`、`backend/tests/test_business_flow_validation_135.py`、`backend/tests/test_original_plan_progress_144.py`。
- 验证方式：`backend/.venv/bin/python -m pytest -q`（全量 952 passed）、135 成功/失败/注入运行、ruff、契约/漂移/规则/技能字段检查、前端测试构建。

## 验证

- 单测范围：`backend/tests/test_original_plan_progress_144.py`
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`
- 结论：通过

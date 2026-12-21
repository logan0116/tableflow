# 实现计划：版本 alive 状态与单活版本挂载约束

- **需求**：133-AR
- **规格**：`specs/133-multi-active-version-ownership/spec.md`
- **基线修订**：首次

## 实现项

### US1 alive 状态创建、终态联动与历史回填（P1）

- 覆盖场景：133-US1-AS1、133-US1-AS2、133-US1-AS3、133-US1-AS4
- 实现要点：board@8 版本表新增 `alive` 原生布尔字段（模板/契约/seed 同步，默认 true、required），新建版本默认回填 true 且通用写拒绝直接篡改；`write_service.update_row` 在⑥测试验收写入 `done/failed`（以及发布状态 `released/dropped` 的保守一致处理）时，同事务由系统维护置 `alive=false`；新增 `version_alive.py` 提供有效 alive 推导、字段补齐与幂等回填：终态或 released/dropped 回填/保持 false，其余保留已有显式布尔值或补 true，不覆盖历史；`bootstrap.ensure_business_tables` 与 `project_migration.apply_migration` 接入补齐/回填，迁移回退移除新增字段；旧契约不强制。
- 影响面：`data/template_board8.py`、`docs/rules/contracts/board@8.yaml`、`backend/src/tableflow/version_alive.py`、`backend/src/tableflow/write_service.py`、`backend/src/tableflow/seed.py`、`backend/src/tableflow/bootstrap.py`、`backend/src/tableflow/project_migration.py`。
- 验证方式：`backend/tests/test_version_alive_remount_133.py`、`backend/tests/test_dual_state_117_118.py`、迁移/回填回归、全量测试。

### US2 单活版本范围挂载、历史兼容与显式重挂载入口（P1）

- 覆盖场景：133-US2-AS1、133-US2-AS2、133-US2-AS3、133-US2-AS4
- 实现要点：`version_alive.mount_conflicts` 按范围挂载字段（独立需求管理/依赖需求管理/关联的已知bug）与有效 alive 版本检查对象唯一归属，忽略缺陷发现/解决版本等引用；`version_create`、`version_scope.append_scope`、`carry_flow.carry_over`、`carry_flow.remount` 统一校验，冲突/目标非 alive 拒绝零写入；历史重复挂载迁移/初始化只读保留不自动清理；新增 `version.remount` 受管动作与 `POST /api/agent/projects/{project_id}/versions/{target_version}/remount` 入口：仅开发 Agent Key、显式 `object_id`/`reason`/可选 `source_version`，源须 alive=false 且对象未闭环，目标须 planned/alive=true/未封版/普通范围追加窗口，复用 `version_carryovers` 账本与 132-AR 同事务重算/代次/审计，源历史不改写、无自动挂载。缺陷修复（BUG-v1.23.6-01）：`carry_over` 单活冲突检查不再排除源版本，跨 alive 源→alive 目标顺延直接拒绝零写入；仅 alive=false 源版本可顺延/重挂载到 alive 目标。
- 影响面：`backend/src/tableflow/version_alive.py`、`backend/src/tableflow/version_create.py`、`backend/src/tableflow/version_scope.py`、`backend/src/tableflow/carry_flow.py`、`backend/src/tableflow/app.py`、`backend/src/tableflow/identity.py`、`backend/src/tableflow/contract_binding.py`、规则/技能文档。
- 验证方式：`backend/tests/test_version_alive_remount_133.py`（含 BUG-v1.23.6-01-C01～C06 对应本地回归：跨 alive 三类对象拒绝、源 alive=false 合法顺延、目标终态拒绝、历史重复冲突提示、非范围引用与闭环边界）、`backend/tests/test_historical_bug_dual_state_129.py`、`backend/tests/test_dual_state_117_118.py`、全量测试。

## 验证

- 单测范围：`backend/tests/test_version_alive_remount_133.py`
- 验证命令：`backend/.venv/bin/python -m pytest -q`
- 结论：通过

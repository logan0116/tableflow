# 实现计划：建版/范围追加统一历史对象重挂载归属与账本

- **需求**：140-AR
- **规格**：`specs/140-historical-remount-ownership/spec.md`
- **基线修订**：首次

## 实现项

### US1 历史未通过对象必须显式重挂载并入账（P0）

- 覆盖场景：140-US1-AS1、140-US1-AS2、140-US1-AS3
- 实现要点：`backend/src/tableflow/version_alive.py` 新增 `historical_scope_versions`（扫描历史版本范围挂载字段，排除目标版本）与 `guard_ordinary_scope_ownership`：对历史范围成员，若已完成/测试通过则拒绝普通建版/追加（防止重复计入交付）；若未通过/未闭环则拒绝普通建版/追加并要求显式 `version.carry_over`/`version.remount` 写入账本。`version_create.py`、`version_scope.py` 在单活冲突检查后调用该守卫，所有校验先于写入，失败零写入；显式 carry_over/remount 保留既有账本字段、目标退灯、重算、write_epoch、审计与幂等；目标完成后源版本原计划 10 项/8/10 不变。
- 影响面：`backend/src/tableflow/version_alive.py`、`backend/src/tableflow/version_create.py`、`backend/src/tableflow/version_scope.py`。
- 验证方式：`backend/tests/test_historical_remount_ownership_140.py`、`backend/tests/test_version_alive_remount_133.py`、`backend/tests/test_carryover_*`、`backend/tests/test_identity_scope_128.py`。

### US2 合法首次挂载/历史缺陷关联与冲突断言修正（P0）

- 覆盖场景：140-US2-AS1、140-US2-AS2、140-US2-AS3
- 实现要点：全新从未挂载对象普通建版/追加正常成功并保持 alive 单活与目标窗口；历史缺陷首次发现关系不算范围占用，正常修复版建版/追加保留；混合非法请求整批零写入；更新 `test_version_alive_remount_133.py` 中历史对象普通追加旧断言为拒绝普通入口 + 显式 remount 成功并核对账本；同步调整 `test_identity_scope_128.py` 迁移项目历史未通过对象重挂载断言；调整 `test_carryover_target_window_134.py` 允许窗口普通追加使用全新缺陷对象，不改 134 窗口语义。
- 影响面：`backend/tests/test_historical_remount_ownership_140.py`、`backend/tests/test_version_alive_remount_133.py`、`backend/tests/test_identity_scope_128.py`、`backend/tests/test_carryover_target_window_134.py`。
- 验证方式：`backend/.venv/bin/python -m pytest -q`（全量 930 passed）、ruff、契约/漂移/规则/技能字段检查。

## 验证

- 单测范围：`backend/tests/test_historical_remount_ownership_140.py`
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`
- 结论：通过

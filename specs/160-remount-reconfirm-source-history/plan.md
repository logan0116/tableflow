# 实现计划：重挂重新确认不得改写来源版本历史进度

- **需求**：160-AR
- **规格**：`specs/160-remount-reconfirm-source-history/spec.md`
- **基线修订**：首次

## 实现项

### US1 来源版本原计划、首次测试结论快照与历史完成率不可改写（P0）

- 覆盖场景：160-US1-AS1、160-US1-AS2、160-US1-AS3、160-US1-AS4
- 实现要点：
  - `backend/src/tableflow/carry_history.py`：只读首次结论快照（原计划完整成员、逐项首次结论/开发结论、历史完成率、独立 `snapshot_id`、`immutable=true`）与后续业务确认快照（目标关系/有效范围成员/生效状态/确认时间/操作者/账本引用）分离；首次快照在尚未重挂/顺延时由原计划成员与首次测试结论只读派生，重挂后固定取 `version_carryovers` 同源对象最早一条账本，后续重新确认永不覆盖/删除；全部只读派生，不新增表/字段/契约/缓存。
  - `backend/src/tableflow/progress.py`：对象明细输出 `carry_snapshot`（兼容旧形状）、`first_conclusion_snapshot`、`business_confirmation_snapshots`；版本输出 `first_conclusion_snapshot`（含 `original_plan_total/passed/failed/completion_rate/members`）、`original_plan_members`、`snapshots` 分组；来源 `test_status_original`/`dev_status_original` 固定取首次快照，因此目标 doing/passed/完成与反复重挂/重新确认后来源始终 8/10（原始 8 passed/2 failed），不因开发 done 变 10/10。
  - `backend/src/tableflow/carry_flow.py`：重挂/重新确认保留只追加账本（旧活动行 stale、新业务确认行 active），来源原计划仍读最早首次快照；`/carry-overs` 保留原始账本行并附带 `snapshot_type/snapshot_id/is_first_conclusion_snapshot/first_conclusion_snapshot_id/effective_scope_*` 与首次/业务确认分组；目标版本进度按自身当前成员/真实状态独立计算。
  - 影响面：`carry_history.py`、`carry_flow.py`、`progress.py`、新增 `test_remount_reconfirm_source_history_160.py`；保留 `calculation.py` 既有 `_active_carry_progress_snapshot` 取最早来源结论快照与 DEP-26 原计划/有效范围口径，不新增第二套进度真源。
- 验证方式：`backend/tests/test_remount_reconfirm_source_history_160.py`、`test_progress_rates_dep26.py`、`test_original_plan_progress_144.py`、131/132/133/134/158 回归。

### US2 首次结论快照与后续业务确认快照、原计划进度与有效交付范围独立（P0）

- 覆盖场景：160-US2-AS1、160-US2-AS2、160-US2-AS3、160-US2-AS4
- 实现要点：
  - 首次结论快照与业务确认快照使用独立标识（`first-conclusion:<hash>` / `business-confirmation:<ledger_id>`），`/progress` 与 `/carry-overs` 均只读返回并保留账本引用；后续确认更新不影响首次快照标识/内容，来源历史进度只读首次快照。
  - `/progress` 输出 `effective_scope_members`、`effective_scope_excluded_members`、`effective_scope_ledger_ids` 与既有有效交付范围完成率，和原计划完整成员/原计划完成率分列；`/progress` 定义项说明两类快照/两组指标语义独立；目标版本按自身对象状态（failed/doing/passed/未执行）独立计算，未执行/doing 不冒充 passed/来源完成。
  - 目标版本尚未建立有效测试责任时，读侧快照/进度不改变来源首次快照/原计划 8/10；测试责任写入门禁由 158-AR 保持，不借重新确认绕过。
- 验证方式：`test_remount_reconfirm_source_history_160.py`（C05/C06/C07/C08 覆盖）、`test_progress_rates_dep26.py`、`test_remount_test_responsibility_158.py`。

### US3 规则口径、账本历史与既有门禁回归兼容（P1）

- 覆盖场景：160-US3-AS1、160-US3-AS2、160-US3-AS3、160-US3-AS4
- 实现要点：
  - 规则/规格/技能同步：`docs/rules/current/objects/version.yaml` 的 `R-VER-014` 补充首次结论快照与后续业务确认快照分离、原计划只读首次快照、有效范围单独计算、目标状态不回写、旧契约兼容；`R-VER-015` 补充重新确认只追加账本/不改写来源快照与并发原子；重新生成 `docs/RULES.md`；`specs/144-original-plan-progress-rate/spec.md` 追加 160-AR 口径补充；`skills/tf-lifecycle/tf-dev-plan/tf-release/tf-test-check/tf-test-implement` 同步口径并同步 `.dsh/skills` 与 `~/.dsh/skills` MANIFEST。
  - 并发/失败原子：`carry_flow.remount`/`carry_over` 在读取/追加账本前 `BEGIN IMMEDIATE` 串行加锁，重复确认只生效一次、不重复写账本/关系/代次；重算等中途失败整事务回滚零账本/关系/代次，仅保留脱敏失败审计，可重试无残留。
  - 目标窗口/封版/冻结/权限/测试责任/发布关闭/有效范围门禁复用既有校验，不放宽且不自动改灯/自动重挂载；旧契约 `board@5/6/7`、迁移项目与历史缺快照字段数据按既有绑定/字段/历史语义兼容，不静默迁移/补字段/推断通过；既有断言不删弱。
  - 回归：后端全量 pytest、相关定向（131/132/133/134/144/145/147/148/152/158、DEP-25/26/27、快照/有效范围/重挂/发布关闭/旧契约/迁移）、ruff、契约/漂移/技能字段/规则/规则文档检查、前端 tsc/test/build、对比度检查；证据保存 `release/_ops-8090-tableflow2-v12330/`（脱敏，区分开发自动化与测试 Agent 独立验收）。
- 验证方式：全量/定向回归、静态检查、前端测试构建、规则生成检查、并发/失败注入测试。

## 验证

- 单测范围：`backend/tests/test_remount_reconfirm_source_history_160.py` 及既有相关回归
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`
- 结论：通过（后端全量 1093 passed，定向 141 passed，静态/前端/对比度全部通过）

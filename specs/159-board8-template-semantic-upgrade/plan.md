# 实现计划：159-AR

- **需求**：159-AR
- **规格**：`specs/159-board8-template-semantic-upgrade/spec.md`
- **生成时间**：2026-12-22
- **基线修订**：首次
- **生成者**：tf-dev-implement

## 实现项

### US1 识别需升级项目与字段并只读预览差异（P0）

- 覆盖场景：159-US1-AS1、159-US1-AS2、159-US1-AS3、159-US1-AS4、159-US1-AS5
- 实现要点：识别/预览/差异、当前模板与旧模板/旧契约分类、只读可重复：template_upgrade.preview + 受控快照 preview_token；当前模板来自 template_board8，旧模板按缺 progress/开发 done 条件识别；旧契约/迁移分类只读兼容；未知/部分匹配报告 unknown/partial 不自动补齐
- 影响面：template_upgrade.py / app.py / upgrade_board8_template.py / db.py
- 验证方式：`cd backend && .venv/bin/python -m pytest -q tests/test_template_semantic_upgrade_159.py` 与业务读取/管理接口断言；全量/静态/前端检查。

### US2 备份后显式执行升级且不自动修改存量项目（P0）

- 覆盖场景：159-US2-AS1、159-US2-AS2、159-US2-AS3、159-US2-AS4、159-US2-AS5
- 实现要点：备份/显式升级/回退与事务零写入：template_upgrade.prepare_backup/apply_upgrade/rollback_upgrade；受控元数据表 project_template_upgrades 保存备份/摘要；授权、preview_token 过期、备份摘要/契约校验；同事务更新字段 options 并 recompute_for_write；重复执行幂等；失败整事务回滚；新写入/篡改/缺失备份拒绝
- 影响面：template_upgrade.py / app.py / upgrade_board8_template.py / db.py
- 验证方式：`cd backend && .venv/bin/python -m pytest -q tests/test_template_semantic_upgrade_159.py` 与业务读取/管理接口断言；全量/静态/前端检查。

### US3 显式回退与旧契约/历史数据兼容（P1）

- 覆盖场景：159-US3-AS1、159-US3-AS2、159-US3-AS3、159-US3-AS4
- 实现要点：旧契约/迁移兼容、未授权/未现场核实边界与既有回归：旧契约/迁移项目不误套升级；CLI 需显式 --project；证据仅本地临时库/专用夹具，未执行任何真实存量项目升级；保留 107/115/122/143/147/117/144 回归
- 影响面：template_upgrade.py / app.py / upgrade_board8_template.py / db.py
- 验证方式：`cd backend && .venv/bin/python -m pytest -q tests/test_template_semantic_upgrade_159.py` 与业务读取/管理接口断言；全量/静态/前端检查。

## 验证

- 单测范围：`backend/tests/test_template_semantic_upgrade_159.py`、相关既有回归（见 tasks.md）及后端全量 pytest。
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`；`npx tsc --noEmit && npm test -- --run && npm run build`；ruff 与契约/漂移/技能字段/规则/规则文档检查。
- 结论：实现与自动化回归通过；证据区分开发自动化与后续测试 Agent 独立验收。

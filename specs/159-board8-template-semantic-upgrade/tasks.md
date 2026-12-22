# 任务清单：159-AR

- **需求**：159-AR
- **规格**：`specs/159-board8-template-semantic-upgrade/spec.md`
- **计划**：`specs/159-board8-template-semantic-upgrade/plan.md`
- **生成时间**：2026-12-22
- **生成者**：tf-dev-implement

- [x] T001 实现/验证 US1 识别/预览/差异、当前模板与旧模板/旧契约分类、只读可重复（覆盖场景：159-US1-AS1、159-US1-AS2、159-US1-AS3、159-US1-AS4、159-US1-AS5）｜证据：template_upgrade.py、`backend/tests/test_template_semantic_upgrade_159.py` 通过；template_upgrade.preview + 受控快照 preview_token；当前模板来自 template_board8，旧模板按缺 progr。
- [x] T002 实现/验证 US2 备份/显式升级/回退与事务零写入（覆盖场景：159-US2-AS1、159-US2-AS2、159-US2-AS3、159-US2-AS4、159-US2-AS5）｜证据：template_upgrade.py、`backend/tests/test_template_semantic_upgrade_159.py` 通过；template_upgrade.prepare_backup/apply_upgrade/rollback_upgrade；受控元数据表 project_te。
- [x] T003 实现/验证 US3 旧契约/迁移兼容、未授权/未现场核实边界与既有回归（覆盖场景：159-US3-AS1、159-US3-AS2、159-US3-AS3、159-US3-AS4）｜证据：template_upgrade.py、`backend/tests/test_template_semantic_upgrade_159.py` 通过；旧契约/迁移项目不误套升级；CLI 需显式 --project；证据仅本地临时库/专用夹具，未执行任何真实存量项目升级；保留 107/115/122/143/1。
- [x] T004 补齐全量/静态/前端回归与证据（覆盖场景：159-US1-AS1、159-US1-AS2、159-US1-AS3、159-US1-AS4、159-US1-AS5、159-US2-AS1、159-US2-AS2、159-US2-AS3、159-US2-AS4、159-US2-AS5、159-US3-AS1、159-US3-AS2、159-US3-AS3、159-US3-AS4）｜证据：`release/_ops-8090-tableflow2-v12329/verify-summary.md`、`backend/tests/test_template_semantic_upgrade_159.py`、后端全量 pytest 与静态/前端检查结果；不修改 v1.23.29 用例/第二灯清单及 v1.23.31 spec/用例/灯位。

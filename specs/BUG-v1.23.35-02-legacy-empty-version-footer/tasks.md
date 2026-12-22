# 修复任务清单：BUG-v1.23.35-02

- **缺陷**：`BUG-v1.23.35-02`
- **修复版本**：`v1.23.37`
- **计划**：`specs/BUG-v1.23.35-02-legacy-empty-version-footer/plan.md`

- [x] T001 复核 v1.23.35 `168-AR-C12` 失败证据，确认旧契约表尾分支未按 `rows.length > 0` 隐藏；身份模型空版本已隐藏、有版本旧契约兼容文案需保留（覆盖：BUG-v1.23.35-02-C01、C02、C03）｜证据：`release/_tableflow2/evidence/v1.23.35/168-AR-C12/checks.json`、`frontend/src/components/VersionManagement.tsx`。
- [x] T002 表尾责任说明统一为 `rows.length > 0 ? ... : null` 门禁，空版本（身份模型/旧契约）只保留范围说明与真实空态“当前范围内没有版本”；有版本旧契约 board@5/6/7 保留原旧责任兼容文案、身份模型保留新六节点责任；不改其他组件/规则/接口/数据；新增空版本门禁回归测试（覆盖：BUG-v1.23.35-02-C01、C02、C03、C04、C05）｜证据：`frontend/src/components/VersionManagement.tsx`、`frontend/tests/v12337-footer-fixes.test.ts`；`release/_ops-8090-tableflow2-v12337/frontend-test.log`（79 passed）。
- [x] T003 真实 Chrome 四视口复验：空版本 `idempty`/`leg5empty`/`leg6empty`/`leg7empty` 表尾/页面无任何责任分工声称、仅范围说明与空态；有版本 `legacy5/6/7` 保留旧兼容文案、`idproj/idlong` 保留新口径；身份页项目级责任卡仍在；对比度 ≥4.5:1、无溢出/NaN/异常/写请求，保存截图与 DOM 测量（覆盖：BUG-v1.23.35-02-C01、C02、C03、C04）｜证据：`release/_ops-8090-tableflow2-v12337/browser/verify_footer.py`、`browser/browser-verification.json`、`browser/v12337-{idempty,leg5empty,leg6empty,leg7empty,id,idlong}-*.png`。
- [x] T004 运行前端 tsc/test/build/对比度、后端全量/定向与静态 6 项，核对 v1.23.35 历史/28 run/证据未改、模板/契约/规则/技能/后端接口未改、既有 167/168/迁移/阶段栏断言未删弱且未发布部署（覆盖：BUG-v1.23.35-02-C05）｜证据：`release/_ops-8090-tableflow2-v12337/verify-summary.md`、`frontend-tsc.log`、`frontend-test.log`、`frontend-build.log`、`contrast-check.log`、`ruff.log`、`check-contracts.log`、`check-contract-drift.log`、`check-skill-fields.log`、`check-rules.log`、`build-rules-doc.log`、`backend-targeted.log`、`pytest-full.log`。

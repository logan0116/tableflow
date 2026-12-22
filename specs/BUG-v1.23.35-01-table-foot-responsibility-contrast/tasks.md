# 修复任务清单：BUG-v1.23.35-01

- **缺陷**：`BUG-v1.23.35-01`
- **修复版本**：`v1.23.37`
- **计划**：`specs/BUG-v1.23.35-01-table-foot-responsibility-contrast/plan.md`

- [x] T001 复核失败证据与对比度根因，确认 `.table-foot` 使用 `--ink-3`（#858a92）对 `--surface-2`（#faf9f6）仅 3.30:1，身份模型/旧契约/范围副说明共用该样式且无需改后端或业务数据（覆盖：BUG-v1.23.35-01-C01、C02、C03）｜证据：`release/_tableflow2/evidence/v1.23.35/168-AR-C10/checks.json`、`frontend/src/workspace.css`。
- [x] T002 修复 `.table-foot` 正文颜色为 `--ink-2`（#50555d，7.13:1）并加 `overflow-wrap:anywhere`/`span min-width:0` 防长名称与窄屏溢出；不改责任文案/字号/分组/aria/阶段数据；新增 token 对比度与源码门禁回归测试（覆盖：BUG-v1.23.35-01-C01、C02、C03、C04、C05）｜证据：`frontend/src/workspace.css`、`frontend/tests/v12337-footer-fixes.test.ts`；`release/_ops-8090-tableflow2-v12337/frontend-test.log`（79 passed）。
- [x] T003 真实 Chrome 四视口独立测量 `.table-foot` 与两个 span 的 computed color/background 对比度 ≥4.5:1（身份模型/旧契约 board@5/6/7/长名称/空版本范围），核对键盘 Enter 开详情/Escape 关闭与 aria/分组不回归、无溢出/异常/零写入，保存脱敏截图与测量结果（覆盖：BUG-v1.23.35-01-C01、C02、C03、C04）｜证据：`release/_ops-8090-tableflow2-v12337/browser/verify_footer.py`、`browser/browser-verification.json`、`browser/v12337-*.png`。
- [x] T004 运行前端 tsc/test/build/对比度、后端全量/定向与静态 6 项，核对模板/契约/规则/技能/后端接口未改且既有 167/168 断言未删弱（覆盖：BUG-v1.23.35-01-C05）｜证据：`release/_ops-8090-tableflow2-v12337/verify-summary.md`、`frontend-tsc.log`、`frontend-test.log`、`frontend-build.log`、`contrast-check.log`、`ruff.log`、`check-contracts.log`、`check-contract-drift.log`、`check-skill-fields.log`、`check-rules.log`、`build-rules-doc.log`、`backend-targeted.log`、`pytest-full.log`。

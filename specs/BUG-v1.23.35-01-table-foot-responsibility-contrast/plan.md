# 修复实现计划：BUG-v1.23.35-01

- **缺陷**：`BUG-v1.23.35-01`（来源 `168-AR-C10`，发现版本 `v1.23.35`，严重度 `major`）
- **修复版本**：`v1.23.37`
- **规格**：`specs/168-stage-responsibility-display/spec.md`（v1.23.37 修复补充）与本缺陷修复说明
- **根因**：`frontend/src/workspace.css` 的 `.table-foot` 正文颜色 `var(--ink-3)`（`#858a92`）对 `var(--surface-2)`（`#faf9f6`）对比度仅 3.30:1，低于正文 ≥4.5:1；身份模型与旧契约表尾、范围副说明共用该样式。
- **修复**：`.table-foot` 颜色改为 `var(--ink-2)`（`#50555d`，对 `#faf9f6` 7.13:1、对 `#ffffff` 7.50:1），保留字号/布局/责任文案/阶段分组/aria；追加 `overflow-wrap:anywhere` 与 `span { min-width: 0 }` 防止长名称与窄屏溢出。
- **验证**：新增 `frontend/tests/v12337-footer-fixes.test.ts` 验证 token 对比度与源码门禁；真实 Chrome 1440/1280/768/390 对 `idproj/idlong/legacy5/6/7` 独立读取 `.table-foot` 与两个 span 的 computed color/background 计算对比度 ≥4.5:1，检查键盘 Enter 打开详情/Escape 关闭、aria/分组不回归、无溢出/异常/写请求，证据 `release/_ops-8090-tableflow2-v12337/browser/browser-verification.json` 与 `browser/v12337-*.png`；前端 tsc/test/build、`scripts/contrast_check.py`、后端全量/定向与静态 6 项全部通过。

# 修复实现计划：BUG-v1.23.35-02

- **缺陷**：`BUG-v1.23.35-02`（来源 `168-AR-C12`，发现版本 `v1.23.35`，严重度 `major`）
- **修复版本**：`v1.23.37`
- **规格**：`specs/168-stage-responsibility-display/spec.md`（v1.23.37 修复补充）与本缺陷修复说明
- **根因**：`frontend/src/components/VersionManagement.tsx` 表尾责任说明仅身份模型分支用 `rows.length > 0` 隐藏；旧契约分支无条件输出“六节点状态取自版本表：开发 1–4 灯，验收 5–6 灯。”，导致无版本旧契约 `leg5empty` 在无任何版本/阶段时误称角色责任。
- **修复**：表尾责任说明统一用 `rows.length > 0 ? ... : null` 门禁：空版本（身份模型与旧契约）只保留“范围：…”与既有空态“当前范围内没有版本”；有版本时旧契约 board@5/6/7 保留旧兼容文案，身份模型保留新六节点责任口径；不改六节点数据/规则/权限/接口/契约，不迁移/补写。
- **验证**：新增 `frontend/tests/v12337-footer-fixes.test.ts` 覆盖空版本门禁/旧/新文案保留；真实 Chrome 1440/1280/768/390 对 `idempty`/`leg5empty`/`leg6empty`/`leg7empty` 验证无任何角色分工声称、仅范围说明，`idproj`/`idlong`/`legacy5/6/7` 有版本兼容/新口径正确，身份页责任卡保留，键盘/aria/无溢出/零写入，证据 `release/_ops-8090-tableflow2-v12337/browser/browser-verification.json` 与四视口截图。

# 任务清单：已发布版本后续关闭的历史发布事实与当前状态区分

- **需求**：163-AR
- **规格**：`specs/163-released-version-close-history/spec.md`
- **计划**：`specs/163-released-version-close-history/plan.md`

- [x] T001 实现四维状态展示模型（当前发布状态/历史正式发布/交付记录状态/当前部署），准确区分 released→dropped（交付 released）、planned→dropped、已封版未发布、已封版→dropped、无交付、旧契约缺字段兼容，不出现“已封版 · 未发布”掩盖发布历史（覆盖场景：163-US1-AS1、163-US1-AS4、163-US2-AS1、163-US2-AS2、163-US2-AS3、163-US2-AS4、163-US3-AS1、163-US3-AS2）｜证据：`frontend/src/release-history.ts`、`frontend/tests/version-display-162-163.test.ts`。
- [x] T002 版本列表行/现场行/版本详情（版本事实、封版来源、交付记录、现场）统一展示四维事实与可访问分组名称，保留历史关闭理由/时间/交付编号/事件/部署回执展示与既有列/筛选/详情交互（覆盖场景：163-US1-AS1、163-US1-AS2、163-US1-AS3、163-US2-AS1、163-US3-AS3）｜证据：`frontend/src/components/VersionManagement.tsx`、`frontend/src/components/VersionModal.tsx`、`frontend/src/App.tsx`。
- [x] T003 当前部署独立展示：按部署回执区分已部署/已回退/未核实与多目标实际部署版本，不被历史发布/当前 dropped 覆盖也不否定历史；响应式 1440/1280/768/390 无裁切/遮挡/横向溢出、正文对比度与可访问名称可区分四维（覆盖场景：163-US1-AS2、163-US1-AS3、163-US2-AS4、163-US3-AS4）｜证据：`frontend/src/release-history.ts`、`frontend/src/workspace.css`；真实浏览器 `release/_ops-8090-tableflow2-v12332/browser/browser-verification.json`、`version-detail-released-dropped-*.png`、`version-list-*.png`。
- [x] T004 运行前端 `tsc --noEmit`、`npm test -- --run`（60 passed）、`npm run build`、`scripts/contrast_check.py` 及后端相关发布/交付/关闭/缺陷处置/版本列表回归与全量；未修改发布/交付/部署/历史数据与后端逻辑/契约/规则/技能，证据脱敏保存 `release/_ops-8090-tableflow2-v12332/verify-summary.md`，未改动 v1.23.32 用例/清单与 v1.23.35 spec/用例/灯位，未发布部署（覆盖场景：163-US3-AS1、163-US3-AS2、163-US3-AS3、163-US3-AS4）｜证据：`release/_ops-8090-tableflow2-v12332/verify-summary.md`、`frontend-test.log`（60 passed）、`frontend-build.log`、`frontend-tsc.log`、`contrast-check.log`、`browser/browser-verification.json` 与四视口列表/详情截图、`backend-targeted.log`（59 passed）、`pytest-full-final.log`（1093 passed）。

# 实现计划：版本列表用例设计数量与执行进度可见性

- **需求**：162-AR
- **规格**：`specs/162-version-case-progress-visibility/spec.md`
- **基线修订**：首次

## 实现项

### US1 版本列表直接区分已设计数量与执行进度（P0）

- 覆盖场景：162-US1-AS1、162-US1-AS2、162-US1-AS3、162-US1-AS4
- 实现要点：
  - `frontend/src/case-progress.ts` 保留既有 `用例清单` 条数与 run 字段（`用例总数`/`已完成用例数`/`用例是否完成`）口径，扩展独立字段 `designedLabel`（已设计 N 条）、`executionLabel`（已执行 0 条 / M/N / 0/0）、`ariaLabel`；无设计清单不编造设计数量，无 run 显示已执行 0 条，空清单/空 run 显示 0/0，不伪造 run 或完成状态。
  - 新增 `frontend/src/components/CaseProgressView.tsx`：以两行独立文本直接展示设计数量与执行进度，带 `role="group"` 与包含完整设计+执行文案的 `aria-label`，不依赖 title 悬停或颜色；版本列表与版本详情共用同一组件/口径。
  - `frontend/src/components/VersionManagement.tsx` 的“验收”列接入 `CaseProgressView`，移除仅靠 title 的单行截断展示；保留原有业务列顺序/内容、筛选、打开详情、最新标记和现场行。
  - `frontend/src/workspace.css` 为版本列表设置可读列宽/允许换行，并在 ≤860px（含 768/390）切换为带字段标签的堆叠卡片布局，确保关键进度默认完整可见、无需横向滚动/hover、不产生页面级横向溢出；保留既有隐藏宽屏辅助列/响应式规则与对比度。
- 验证方式：新增 `frontend/tests/version-display-162-163.test.ts` 纯函数/接线断言；真实浏览器 1440/1280/768/390 几何/可见文本/无溢出/可访问名称/http夹具零写入断言与截图证据（`release/_ops-8090-tableflow2-v12332/browser/`）。

### US2 特殊清单/run 组合与既有用例口径保持真实（P1）

- 覆盖场景：162-US2-AS1、162-US2-AS2、162-US2-AS3、162-US2-AS4
- 实现要点：
  - 已设计 12 无 run 显示“已设计 12 条 / 已执行 0 条”；run 8/12 显示“已设计 12 条 / 已执行 8/12”；run 12 均未执行显示“已执行 0/12”；无设计有 run 只显示实际执行进度；清单与 run 均空显示 0/0；旧契约缺 run 汇总字段按既有字段只读兼容，不改绑/补字段/伪造。
  - `frontend/src/components/VersionModal.tsx` 测试用例区统一接入 `CaseProgressView`，列表与详情同一既有事实口径，无矛盾或旧截断文案；后端计算/接口/run 字段/用例清单字段不变。
- 验证方式：`version-display-162-163.test.ts` 覆盖六种组合；真实浏览器夹具覆盖 A/B/C/D/E 版本组合并核对页面/详情与零写入。

### US3 文字可见、无遮挡裁切且可访问、多重宽度真实浏览器验证（P1）

- 覆盖场景：162-US3-AS1、162-US3-AS2、162-US3-AS3、162-US3-AS4
- 实现要点：
  - 真实浏览器（Chromium）在 1440×900、1280×800、768×1024、390×844 测量两条对照版本 `.case-progress-line` 包围盒/滚动宽度/ellipsis/overflow、页面 scrollWidth、可访问 group 名称，断言无裁切/遮挡/横向溢出且 A/B 可区分；保存四视口列表截图与明细 JSON。
  - 前端 `npx tsc --noEmit`、`npm test -- --run`（含新增回归）、`npm run build`、`scripts/contrast_check.py` 与既有版本列表/详情/可访问性/响应式回归通过；证据脱敏且不改动其他版本用例/清单/灯位。
- 验证方式：真实浏览器脚本 `release/_ops-8090-tableflow2-v12332/browser/verify_browser.py` + `browser-verification.json` + 截图；前端测试/构建/对比度日志。

## 验证

- 单测范围：`frontend/tests/version-display-162-163.test.ts`、既有前端测试
- 验证命令：`cd frontend && npx tsc --noEmit && npm test -- --run && npm run build`；`python3 scripts/contrast_check.py`
- 结论：通过（详见 `release/_ops-8090-tableflow2-v12332/verify-summary.md`）

# 实现计划：复制操作每次独立管理反馈状态（HTTP 回退与连续操作）

- **需求**：167-AR
- **规格**：`specs/167-copy-feedback-state/spec.md`
- **基线修订**：首次

## 实现项

### US1 每次复制操作只显示本次结果，成功/失败提示不叠加不残留（P0）

- 覆盖场景：167-US1-AS1、167-US1-AS2、167-US1-AS3、167-US1-AS4
- 实现要点：
  - `frontend/src/components/IdentityPage.tsx`：引入 `actionSeq` 操作序号与统一 `beginAction/finishNotice/finishError`；每次复制开始时清空 `notice`、`error` 与按钮 `copiedTarget`，完成后仅写当前结果，成功与失败互斥；`copyPrompt/copyKey` 绕过期旧结果不覆盖新结果；组件卸载时使在途请求失效。保留 Prompt/Key 复制入口、格式、管理口令/换发/吊销/权限与 HTTP 回退策略。
  - `frontend/src/components/TopologyManagement.tsx`：用单一 `copyState {kind,target,text}` + `copySeq` 替换 `copied/promptCopied/copiedKey` 多状态；`beginCopy` 每次清空旧提示与行内“已复制”，成功/失败仅记录当前对象结果；弹窗/页面复制提示通过 `role=status`/`role=alert` + `aria-live` 互斥呈现，失败统一给出“浏览器剪贴板不可用，请手动复制”指引；关闭/重开弹窗/退出管理/卸载清理状态并使在途异步失效。
  - `copyText`（两处）HTTP 非安全上下文 `textarea + execCommand("copy")` 回退：捕获/恢复原焦点与选区、`preventScroll` 避免页面跳动、`finally` 移除临时 textarea；安全上下文优先 Clipboard API，拒绝/不可用时回退；`execCommand` 缺失/抛错/返回 false 均安全失败不抛未处理异常；仅使用模拟文本验证，不读取真实凭据。
- 验证方式：真实 Chrome Playwright/CDP 在 HTTP 非安全上下文（`isSecureContext=false`、`navigator.clipboard` 缺失）与环回安全上下文（受控 Clipboard Promise/execCommand）用模拟文本验证成功→失败→再次成功、throw/missing/false、不同 Agent Prompt/Key、密钥行 A/B、弹窗明文/prompt、reveal 授权失败、快速乱序 Promise、弹窗关闭重开/页面切换、临时 DOM/选区/焦点/滚动清理、键盘焦点可见、1440/1280/390/768 长名称/提示无溢出；证据 `release/_ops-8090-tableflow2-v12335/browser/browser-verification.json` 及 `167-copy-*.png`，零业务写入/无密钥泄露。

### US2 不同复制对象连续操作反馈归属正确且不误标成功（P0）

- 覆盖场景：167-US2-AS1、167-US2-AS2、167-US2-AS3、167-US2-AS4
- 实现要点：
  - 身份页：`copiedTarget` 以 `prompt:${agent.id}`/`key:${key.id}` 精确归属当前 Agent 复制按钮；不同 Agent Prompt/Key 成功或失败时，新操作开始清除上一对象旧成功提示/按钮状态，失败不标记任何按钮为已复制，成功只标记当前按钮并提示归属真实 Agent 名称。
  - 密钥管理：`copyState.target` 以 `key:${record.id}`/`plaintext`/`prompt` 区分对象；密钥列表多行 A/B 复制与弹窗明文 Key/引导 Prompt 连续操作严格归属当前行/按钮，失败仅给当前手动复制提示且清除上一对象已复制状态；弹窗关闭/重开、页面切换/卸载后无残留。
- 验证方式：真实浏览器身份页双 Agent 连续复制 A 成功→B 失败→B 成功、Key 成功→Prompt 失败、reveal 401；旧契约拓扑管理页模拟两行 Key A/B 与创建 Agent 弹窗明文/prompt 成功失败序列、关闭重开初始干净；模拟文本仅断言内存匹配不写入证据；`browser-verification.json` 中 `http_objects`/`legacy_rows_modal`/`legacy_mock` 全部通过，零业务写入。

### US3 回退可用性、可访问性、安全与验证回归（P1）

- 覆盖场景：167-US3-AS1、167-US3-AS2、167-US3-AS3、167-US3-AS4
- 实现要点：
  - 保留 HTTP textarea+execCommand 回退、安全上下文 Clipboard API 优先与拒绝回退、临时 textarea/选区/焦点/滚动清理；错误/成功提示有明确 `role`/`aria-live` 语义、非颜色唯一、键盘 Enter/Space 可触发且 `:focus-visible` 可见；长 Agent 名/长提示换行不遮挡不横向溢出；桌面/窄屏布局与既有身份/密钥管理/拓扑/旧契约页面兼容。
  - 样式 `frontend/src/workspace.css` 增加 `.copy-feedback` 成功/失败互斥样式、长文案 `overflow-wrap:anywhere`、提示/模态内反馈间距；不修改后端接口/权限/审计/契约/规则/业务数据。
- 验证方式：四视口（1440/1280/390/768）真实浏览器模拟文本截图与 DOM/几何/可访问/焦点断言；前端 `tsc --noEmit`、`npm test -- --run`（73 passed，含新增 167/168 回归）、`npm run build`、`scripts/contrast_check.py`；后端全量 pytest、静态 6 项（ruff/check_contracts/check_contract_drift/check_skill_fields --strict/check_rules/build_rules_doc --check）；证据日志见 `release/_ops-8090-tableflow2-v12335/`。

## 验证

- 单测范围：`frontend/tests/copy-feedback-responsibility-167-168.test.ts`、既有 `identity-topology-copy.test.ts`/`topology-redesign-151.test.ts`/工作台测试
- 验证命令：`cd frontend && npx tsc --noEmit && npm test -- --run && npm run build`；`python3 scripts/contrast_check.py`；`cd backend && .venv/bin/python -m pytest -q`
- 结论：通过（详见 `release/_ops-8090-tableflow2-v12335/fix-verify-summary.md`）

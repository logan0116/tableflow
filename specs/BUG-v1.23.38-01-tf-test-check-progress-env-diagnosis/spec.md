# 缺陷修复说明：BUG-v1.23.38-01（tf-test-check 将 progress 不可用误判为对象未闭环并写⑥failed）

- **缺陷编号**：`BUG-v1.23.38-01`
- **发现版本**：`v1.23.38`（171-AR）
- **修复版本**：`v1.23.39`（纯缺陷修复版，不承接已通过测试的 171-AR）
- **来源**：`test`（测试 Agent 独立验收发现）；**严重度**：`major`
- **关联规格**：`171-AR`（本次修复补充）

## 背景与失败事实

- v1.23.38 的 171-AR 独立验收 14/14 用例通过、14 条 run 全部 pass（`release/_tableflow2/evidence/v1.23.38/_verifier/summary.json`）。
- v1.23.38 中 `tf-test-check` 新增的对象测试状态闭环预检调用 `GET /api/projects/tableflow2/versions/v1.23.38/progress` 时，当时运行的协调端仍是旧构建 `1.23.12`（无 `/progress` 只读路由，返回 HTTP 404）。
- 技能把“`/progress` 接口不可用/读取失败”与“有效范围对象测试状态未闭环”混同：`test-check-dryrun.json` 与 `test-check-apply.json`（`release/_ops-8090-tableflow2-v12338/`）均将其列为“有效范围内对象测试状态未闭环：对象测试状态进度读取失败…HTTP 404”，apply 直接写入 `ver.测试验收=failed`，缺少协调端版本不匹配的环境/接口诊断与升级提示。
- 升级记录见 `release/_ops-8090-tableflow2-v12338/board-upgrade-20261222-100423/report.md`；升级后协调端 `progress` 回读 `mode=board8`、`effective_scope_total=1`、171-AR `dev_status=done`/`test_status=passed`、无未闭环项。
- v1.23.38 已因该缺陷按 DEP-25-BR 处置为⑥`failed` + 发布状态 `dropped` + 关闭理由/时间，保留全部历史 run/证据/清单（不回改历史、不把失败版本改回 done，修复走新版本）。

## 预期行为（修复验收口径）

1. **严格区分环境/接口错误与对象未闭环**：`tf-test-check` 调用只读 `progress` 失败（HTTP 404/401/403/5xx、超时/连接失败、非 JSON 或缺少必要字段等）时，必须识别为环境/接口读取失败，不得归类为“对象测试状态未闭环”，也不得把该读取失败当作验收失败结论写入 `ver.测试验收=failed`；`--dry-run` 与 `--apply` 均保持零灯位写入，返回明确的失败/未知语义与可定位错误（按现有三态协议，不静默成功）。
2. **明确环境诊断与升级提示**：错误信息包含被测只读接口路径/HTTP 状态及协调端版本不匹配提示（例如旧协调端无 `/progress` 路由时，提示检查协调端 health/version 与 OpenAPI、升级到含该只读路由的当前构建或切换到兼容协调端）；不输出 API Key/口令等凭据；不自动升级/写入协调端。
3. **对象闭环门禁不放宽**：`progress` 正常返回 `mode=board8` 且有效范围内对象存在 `pending/doing/failed`、缺失/非法/失效 `na` 时，仍按 R-ACCEPT-007/R-TEST-003 在 `--dry-run`/`--apply` 列出未闭环对象并拒绝成功，按既有不通过口径处置且不写⑥`done`；有效 `na`（含历史有效 na）、有效顺延/重挂载豁免、范围外对象不误报；旧契约仍按旧状态兼容不套双状态对象闭环。对象状态仍不得替代 run 通过/有效放行/必测旅程旁证。
4. **升级后正常路径可复验**：协调端升级后 `progress` 正常返回且有效范围对象全部 `passed`/有效 `na`、run/必测旅程/本版发现满足时，`tf-test-check` 按既有规则通过 dry-run 预检并由引擎复算 apply；修复不修改/删除 v1.23.38 历史 run/证据/清单/灯位，回归在 v1.23.39 或临时夹具验证。
5. **历史与边界保护**：只修改技能/文档/回归与必要的进度读取错误语义，不改契约/业务表字段/六节点门禁/权限/对象闭环规则；不写/删 v1.23.38 或更早版本历史；不发布部署、不提交。

## 回归要点

- **错误语义**：构造 `/progress` 返回 404、500、超时/网络异常、畸形 JSON/缺字段，断言 dry-run/apply 均输出环境/接口错误与升级提示、不列为对象未闭环、不写 `ver.测试验收=failed`/`done`、零业务写入、不泄露凭据。
- **正常门禁**：构造 board@8 有效范围对象非 passed/非法 na，断言 dry-run/apply 仍拒绝并列出对象、apply 仍按既有规则写 failed（不放宽）；合法 na（三字段齐备且本轮有效/历史有效）、范围外、有效顺延豁免不误报；旧契约不误套。
- **正常通过**：当前协调端/临时环回服务 `progress` 返回有效范围对象全部 passed 或有效 na，且 run/必测旅程/发现满足时，dry-run 成功预判、apply 由引擎复算通过；v1.23.38 历史保持⑥`failed`/发布状态 `dropped` 不变。
- **静态/文档/全量**：技能 SKILL/帮助/docstring 同步错误语义与升级提示，规则表述与 R-ACCEPT-007/R-TEST-003 一致；技能安装副本与 `MANIFEST.sha256` 校验；相关单测、技能端到端、后端全量/静态与前端回归通过。

# 版本进度只读接口环境/接口错误诊断（R-ACCEPT-007 / R-TEST-003）

`tf-test-check` 的对象测试状态闭环预检只读调用：
`GET /api/projects/{project}/versions/{version}/progress`。

## 何时是环境/接口错误（不是对象未闭环）

以下情况均为**环境/接口读取失败**，不是对象测试状态结论，也不是验收失败结论：

- HTTP 404：路由不存在/协调端版本不匹配（典型：旧协调端 1.23.12 无 `/progress` 路由）；
- HTTP 401/403：鉴权/权限失败或接口不可用；
- HTTP 5xx（含 503）：协调端服务异常/暂不可用；
- 请求超时（timeout）、连接失败/网络不可达、DNS/中断；
- HTTP 200 但响应为非 JSON/畸形 JSON/空响应；
- 响应缺少必要字段或类型异常（如 `mode`、`objects`、`bugs.objects`、对象项 `row_id/id`、`dev_status`、`test_status`、`effective_scope`，或 `mode` 非 `board8/legacy`、`result` 非成功）。

对这些情况，脚本：

1. `--dry-run` 与 `--apply` 均保持零灯位/业务写入（不写 `ver.测试验收=failed`/`done`，即不写⑥failed/⑥done）；
2. 返回失败或未知三态语义（退出码非 0，不静默成功）；
3. 错误含接口路径、HTTP 状态/解析/超时/连接类别、`health`/`version` 与 `OpenAPI`（`/openapi.json`）检查、升级到包含该只读路由的当前构建或切换兼容协调端提示；
4. 不输出 API Key/管理口令等凭据，不自动升级/修改协调端。

## 可执行诊断步骤

1. 检查协调端 `health`/`version` 与 `OpenAPI`（`/openapi.json`）是否包含 `GET /api/projects/{project}/versions/{version}/progress`；
2. 旧协调端（如 1.23.12）无该路由时，升级到包含该路由的当前代码构建，或切换到兼容协调端后重试；
3. 401/403 时核对测试 Agent 的自身项目 API Key/角色/版本委派；5xx/超时/连接异常时检查协调端健康与网络；
4. 修复后重跑 `tf-test-check --version <version> --dry-run`，再按需 `--apply`。

## 不是环境错误：正常 board@8 对象闭环门禁

`progress` 正常返回 `mode=board8` 时，`objects` + `bugs.objects` 中 `effective_scope != false`
的对象仍按 R-ACCEPT-007 检查：`dev_status=done` 且 `test_status=passed`，或 `test_status=na`
满足有效裁决（`na_kind` 为 `valid`/`historical`、`na_missing` 为空、`na_round_valid=true`）；
`pending/doing/failed` 或非法/失效 `na` 必须列出未闭环对象并在 dry-run/apply 拒绝成功，apply
仍按既有不通过口径写⑥failed（绝不写 done）。`effective_scope=false` 的范围外/有效顺延/重挂载
豁免对象不误报；旧契约 `mode=legacy` 不套用 board@8 双状态对象闭环；对象状态不得替代 run
通过/有效放行/必测旅程旁证。

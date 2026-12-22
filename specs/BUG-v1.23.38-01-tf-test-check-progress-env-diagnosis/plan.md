# 缺陷修复计划：BUG-v1.23.38-01

- **缺陷**：`BUG-v1.23.38-01`（发现版本 `v1.23.38`，修复版本 `v1.23.39`，来源 `test`，严重度 `major`）
- **规格**：`specs/BUG-v1.23.38-01-tf-test-check-progress-env-diagnosis/spec.md`
- **修复范围**：`skills/tf-test-check/`（脚本、SKILL、帮助/docstring、参考文档）、相关规则源与生成文档、`backend/tests/test_bugfix_v12339_progress_env.py`；不改契约/业务表字段/六节点/权限/对象闭环门禁，不改历史版本/用例/run/清单。
- **根因**：`tf-test-check` 的对象闭环预检把 `progress` 请求异常捕获后统一塞入对象未闭环 blockers，apply 因而进入既有不通过分支写 `ver.测试验收=failed`；未区分接口/环境读取失败与业务门禁不通过，也缺少协议级错误诊断与升级提示。
- **修复**：新增进度读取错误类型与诊断：`_request`/`.get` 读取失败及响应校验失败按 HTTP 状态、超时、连接、非 JSON、缺必要字段/类型异常分类为环境/接口错误；`main` 在对象预检抛出该错误时直接以失败/未知语义结束，不写任何灯位/业务数据、不生成对象未闭环 blockers；正常 `mode=board8` 对象闭环逻辑、`mode=legacy` 跳过逻辑与既有不通过写 failed 流程保持不变；错误诊断包含接口路径/HTTP 状态、`health`/`version` 与 `OpenAPI` 检查、升级或切换兼容协调端提示，并做凭据脱敏、不自动升级。同步 SKILL/帮助/docstring/参考文档与 R-TEST-003/R-ACCEPT-007 及 `docs/RULES.md`。
- **验证**：`backend/tests/test_bugfix_v12339_progress_env.py` 覆盖 404/401/403/409/5xx/超时/连接异常/非 JSON/缺字段/非法 envelope 环境错误、凭据脱敏、正常 board@8 有效 na/历史 na/范围外/未闭环门禁、legacy 跳过，以及真实临时 uvicorn+代理 CLI 故障注入零灯位写入、正常通过 dry-run/apply 与未闭环 apply 写 failed；运行全量 pytest、定向回归、前端、静态与 CLI 证据；回读 v1.23.38 历史保持 failed/dropped、缺陷与 v1.23.39 灯位/字段。

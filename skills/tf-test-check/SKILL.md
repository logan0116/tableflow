---
name: tf-test-check
description: "推进 tableflow 版本第 6 节点「测试验收」（测试 Agent；board@8/protocol@5 与旧契约兼容）：dry-run 与 apply 同判据——本版当前闭合清单 run 全部 done 且每条 pass/有效放行、必测旅程独立通过、本版发现为空，并按 R-ACCEPT-007 只读检查 board@8 有效范围内对象测试状态全部 passed 或有效 na（范围外/有效顺延豁免不误报，未闭环/非法 na 列出对象、不成功、不写 done），才写 ver.测试验收=done；⑤只要求 run 执行状态 done；有效 na 不冒充 passed 或替代旅程/run；对象状态不作 run 通过/放行旁证，不读依赖/缺陷作为 run 旁证；版本进度只读接口 /progress 读取失败（HTTP 404/401/403/5xx、超时、连接异常、非 JSON、缺必要字段）按环境/接口读取错误处理，不归类为对象未闭环或验收失败结论，dry-run/apply 零灯位写入（不写⑥failed/done）并输出接口/HTTP、协调端 health/version 与 OpenAPI 检查、升级到含该只读路由当前构建或切换兼容协调端的提示，不输出凭据、不自动升级；本版发现非空时⑥不得done（DEP-25-BR）；155 数据异常/空发现口径、失败用例 bug 经 tf-register 确认登记、业务不通过先写 failed。触发词：tf-test-check、测试验收、第6节点、失败用例登记bug、bug确认单、发布闸门、gate、progress、环境/接口错误。"
---

# tf-test-check：这版测试验收能过吗？

第 6 节点「测试验收」只检查测试工作；⑤只要求执行完成，⑥才按通过结论判定：

1. 本版当前闭合`版本.用例清单`每条用例对应 run 全部`执行状态=done`（⑤完成时即只要求到此，pass/fail/blocked/skip 均算已执行）；
2. 每条`执行结果=pass`，或带有效放行标记（`放行标记=waived`且`放行批准人`、`放行理由`非空），结果改变后须重新核对；
3. 必测用户旅程独立实测通过（封版交付/服务端按既有 075 门禁校验，放行不能替代）；
4. board@8 有效范围内（排除有效顺延/重挂载豁免与范围外对象）所有对象测试状态为 `passed`，或为有效 `na`（当轮不适用理由/裁决人/测试证据齐备且本轮有效）；未闭环对象（`pending/doing/failed`、非法或失效 `na`、缺失）逐一列出并拒绝；旧契约按旧状态字段兼容不误套；
5. 本版发现为空；有效 na 仅作对象不适用闭环，不冒充 passed，不替代必测旅程或 run 通过结论。
6. **环境/接口读取错误（不写灯位）**：`GET /api/projects/<project>/versions/<version>/progress` 读取失败（HTTP 404/401/403/5xx、超时、连接异常、非 JSON、缺必要字段/响应格式异常）必须识别为环境/接口读取错误，不得归类为“对象测试状态未闭环”或验收失败结论；`--dry-run` 与 `--apply` 均保持零灯位/业务写入（不写 `ver.测试验收=failed` 或 `done`，即不写⑥failed/⑥done），返回失败/未知三态语义且不静默成功，并输出可定位诊断：接口路径、HTTP 状态、协调端 `health`/`version` 与 `OpenAPI`（`/openapi.json`）检查、升级到包含该只读路由的当前构建或切换兼容协调端；不输出凭据/管理口令、不自动升级协调端。只有 progress 正常返回 board@8 后对象未闭环才进入“判定不通过”的写 failed 流程；旧契约 `mode=legacy` 不套双状态对象闭环。

**不读`依赖需求`/`缺陷`作为 run 通过/有效放行或变更回归的旁证，不自动登记“变更回归未通过”bug；仅按 R-ACCEPT-007 以只读有效范围视图校验对象测试状态闭环。** 变更回归由依赖需求自己管理；缺陷验证由用例承载。dry-run 与 apply 使用同一⑥判据：progress 正常且对象未闭环时列出对象并失败，不返回成功、不写 `测试验收=done`；progress 读取失败时按环境/接口错误零写入。环境/接口错误的诊断映射与升级步骤见 `references/progress-env-diagnostics.md`。

- 角色：软件测试
- 节点：`ver.stage.test_accept`（字段名「测试验收」）
- 表作用域：读 `版本管理`/`用例执行情况`/`测试用例`，并按 R-ACCEPT-007 只读调用版本进度视图检查有效范围对象测试状态（不把对象状态作为 run 旁证）；写 `版本管理`（节点；环境/接口读取失败时零灯位写入）；bug 由 `tf-register` 写
- 口径来源：`docs/RULES.md` 现行规则（R-TEST-001/002/003/005/006、R-BUG-011、R-REL-008）与对应契约

## 判定不通过

1. 仅当业务判定不通过（run 未全部通过/有效放行、对象测试状态未闭环等；环境/接口读取失败不写灯位，见上文）时，先把`ver.测试验收`写`failed`（`todo`表示还没验收，`failed`才是验收没过）；`--dry-run`/`--no-stage`不写；
2. 对“已完成但未通过”的run（`state=done`且结果非`pass`且未有效放行）逐条生成bug候选：
   - 一条失败run对应一条bug；
   - 标题：`[<版本号>] <用例号> <用例名> 测试未通过`；
   - 来源`test`、发现版本=当前版本、关联用例=该run的用例、严重度默认`major`（`--severity`可覆盖）；
   - 证据：`<run编号>｜执行结果=…｜备注=…｜证据=…`；
3. 调用独立skill`tf-register`生成确认单（只预览，不写bug），报告输出`bug_confirmation_id`、`bug_confirmation`、`bug_candidates`；未确认前不写bug；
4. 用户确认后，重跑：
   ```bash
   python3 scripts/tf_test_check.py --version v1.20.12 --apply --confirm <confirmation_id>
   ```
   由`tf-register`按确认单一次写入（内部子进程调用，不跨包import）；确认号不一致或run状态变化后旧确认号失效，不写bug；
5. 待执行run未执行完只导致测试验收`failed`，不生成bug候选。
6. **DEP-25-BR/155**：本版发现关系非空时⑥测试验收不得写 `done`（即使run全部通过，无论⑥此前为 todo/doing/failed/done）；技能与后端门禁均拒绝，版本应保持/转为 `测试验收=failed`、`发布状态=dropped` 并写关闭理由/时间。失败用例确认登记新bug后，`tf-register` 的版本处置同样把发现版转 `dropped`，保留失败run/历史证据。新契约字段存在但关系空/无值/计数 0 视为无发现可正常验收；关系与计数不一致（关系非空计数空/0/负数/非整数，或关系空计数非0/异常）按数据异常拒绝并报告关系缺陷编号与实际计数值，不擅自清空；仅旧契约缺「本版发现」字段按旧兼容处理。

## 命令

```bash
export TF_BASE=http://localhost:8090
export TF_PROJECT=tableflow2
export TF_AGENT=agent-test

# 预览/判定（失败先写failed并输出bug确认单）
python3 scripts/tf_test_check.py --version v1.20.12 --apply
python3 scripts/tf_test_check.py --version v1.20.12 --dry-run

# 用户确认后登记失败用例bug（测试验收仍为failed）
python3 scripts/tf_test_check.py --version v1.20.12 --apply --confirm <confirmation_id>
```

## 报告要点

```jsonc
{
  "skill": "tf-test-check",
  "result": "failed",
  "checks": [
    {"name": "执行结果全部通过", "ok": false, "detail": "未通过 ['v1.20.12--090-US1-AS1']"},
    {"name": "用例全部执行", "ok": true, "detail": "12 条全部 done"},
    {"name": "失败用例bug确认单", "ok": true, "detail": "1 项；确认号 abc123；未确认前不写bug"}
  ],
  "bug_confirmation_id": "abc123",
  "bug_confirmation": [{"type": "bug", "action": "create", "target": "缺陷/BUG-v1.20.12-01", "source": "test", "found_version": "v1.20.12"}],
  "bugs_registered": ["..."],
  "errors": ["测试验收未满足：执行结果未通过且未放行：['...']"]
}
```

## 常见坑

| 坑 | 说明 |
|---|---|
| 失败用例自动写bug | 先只出确认单；`--confirm <id>` 才由`tf-register`写入 |
| `/progress` 404/401/403/5xx/超时/连接异常/非 JSON/缺字段当对象未闭环 | 拒绝；环境/接口读取失败不写⑥failed/done、零灯位/业务写入，输出接口路径+HTTP/诊断+协调端 health/version/OpenAPI/升级或切换兼容协调端提示；对象闭环门禁只在 progress 正常且对象未闭环时拒绝 |
| 环境/接口读取失败仍写⑥failed 或静默成功 | 拒绝；返回失败/未知三态语义且零写入，不自动升级协调端、不输出 API Key/管理口令 |
| 旧契约 progress mode=legacy 误套双状态对象闭环 | 拒绝；mode=legacy 跳过 board@8 对象闭环，仍按旧契约 run/旅程/发现判定 |
| 确认号对不上还写 | 拒绝；用户修改/run变化后必须重新预览确认 |
| 用缺陷/变更旁证阻断验收 | 不读；只看run是否完成、结果是否通过/有效放行 |
| 本版发现非空仍写done | 拒绝；服务端⑥门禁与技能都会阻止，版本应转failed+dropped；关系与计数不一致按数据异常拒绝并报告，不擅自清空 |
| ⑤因对象测试状态未全 passed 或⑥未 done 提前拒绝 | 拒绝；⑤开始不要求对象测试状态全部 passed/⑥ done，⑤完成只要求当前清单 run 全部执行状态 done |
| 有效 na 冒充 passed 或替代必测旅程/run | 拒绝；na 需当轮理由/裁决人/证据三字段齐备，仅作不适用闭环，⑥仍要求 run pass/有效放行、旅程独立通过、本版发现为空 |
| 放行缺批准人/理由或结果改变未重核 | 拒绝；有效放行三字段齐备且结果改变后重核，不得替代必测旅程 |
| 失败run没有用例 | 标题退回run编号，bug候选不带case；不造悬空关联 |
| 待执行run也登记bug | 只有已完成且未通过的run才生成bug候选 |
| 打印凭据 | 严禁打印`TF_API_KEY`/请求头 |

## 不做

- 不写`bug`表（由`tf-register`写）、不写`dep.开发状态`、不写`run.result`。
- 不直接改`发布状态`、不发布；不推进`测试`灯；发现版 `dropped` 由 `tf-register` 内部调用 `tf-release --drop-for-bug` 完成。
- 不直接连数据库；不自动升级协调端、不切换环境、不因 `/progress` 读取失败写⑥failed/done，不输出凭据/管理口令。

## 075 用户实测门槛（封版版本）

未封版版本第六灯按当前闭合清单用例执行记录（run）复算；已封版版本第六灯仍由服务端额外校验必测用户旅程/journey。有效放行不能替代必测旅程独立通过。本技能只做客户端测试工作复算与bug确认流程，不代做实测。


## 115-AR 角色与编排口径

- 仅测试 Agent Key 可执行⑥；失败候选/缺陷登记确认流程保持现行规则。


## 120-AR 收口口径

- 新身份模型项目契约 `board@8/protocol@5`：项目双 Agent 独立 Key、六灯按开发/测试分段；双状态对象使用开发状态/测试状态。
- 未闭环对象跨版本需显式顺延并留目标/原因；旧契约 `board@5/6/7` 保持只读兼容与显式迁移。
- 133-AR：⑥测试验收写入 done/failed 终态时服务端同事务把版本 `alive` 置 false；⑥失败/完成不自动重挂载，未通过对象仅用户显式 `version.remount` 到后续 alive 版本。
- 131-AR：⑥验收门禁只按有效范围排除当前有效显式顺延/重挂载的未通过对象；无有效账本或快照过期保持严格阻断，不伪造 done/passed。
- 160-AR：来源版本首次结论快照与后续业务确认快照独立并存，重新确认只更新目标关系/有效交付范围/账本，不改写来源首次结论与历史完成率（如 8/10）；目标对象 doing/passed/完成不回写来源历史，⑥门禁与有效范围判定保持。


## DEP-27-BR ⑤/⑥门禁口径

- ⑤开始：测试责任有效、①至④就绪、有效范围与顺延/重挂载记录有效；不要求对象测试状态全部 passed、不要求测试结论闭环或⑥已完成。
- ⑤完成：只要求当前闭合清单内每条用例有 run 且全部 `执行状态=done`（失败也算已执行并留证）；不要求全部 pass 或对象测试状态全 passed。
- ⑥对象闭环：dry-run/apply 均检查有效范围对象测试状态全部 `passed` 或有效 `na`；范围外/有效顺延豁免不误报，未闭环对象列出、不写 done；对象状态不得替代 run 通过/放行/必测旅程；`/progress` 读取失败是环境/接口错误，与对象未闭环严格分离，零灯位写入并给出 health/version/OpenAPI/升级诊断（不放宽对象闭环门禁）。

## 158-AR 重挂后测试责任

- 对象测试状态/测试不适用裁决仅当前有效挂载版本的最新有效测试责任人可写；来源版本历史责任人只读拒绝且零写入，目标版本未建立有效测试责任时拒绝全部写入且不回退来源责任。
- ⑥测试验收、灯位推进、失败 run 与缺陷处置不自动代写对象测试状态/passed/关闭；历史裁决与委派历史只读保留；有效 na 不冒充 passed 或替代必测旅程/run 通过结论。
- 独立需求、依赖需求、缺陷三类对象及普通/批量/受管入口统一执行当前有效挂载与唯一责任人判定；旧契约 `board@5/6/7` 按显式绑定保持旧测试责任/状态字段兼容语义。
- ⑥测试验收：当前清单全部 run done 且每条 pass 或有效放行（放行标记/批准人/理由齐备、结果变化后重核）、必测旅程独立实测通过、board@8 有效范围对象测试状态全部 passed 或有效 na（三字段齐备且本轮有效/历史有效）、范围外与有效顺延/重挂载豁免不误报、本版发现为空；dry-run 与 apply 同判据且只读不写，未闭环/非法 na 对象列出；有效 na 不冒充 passed、不替代旅程或 run 通过结论；旧契约 mode=legacy 不误套；progress 读取失败按环境/接口错误零灯位写入并给诊断/升级提示；本版发现非空按 DEP-25-BR 处置为 failed+dropped。
- 旧契约 board@5/6/7 保持既有旧状态字段兼容；规则源见 `docs/rules/current/platform/dual-state.yaml` R-ACCEPT-007。

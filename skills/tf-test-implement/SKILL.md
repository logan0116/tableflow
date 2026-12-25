---
name: tf-test-implement
description: "推进 tableflow 版本第 5 节点「测试」（测试 Agent；board@8/protocol@5 与旧契约兼容）：--select 由测试Agent选择版本建立测试责任；执行时从闭合版本.用例清单补齐run（<版本>--<用例>，todo）并写执行状态/结果/证据；⑤完成只要求当前清单run全部执行状态=done（pass/fail/blocked/skip均算已执行），不要求全部pass或缺陷测试状态全passed、⑥done；全部done后写ver.测试=done；--to 2 仅测试域⑤⑥连续编排，内部调用tf-test-check完成测试验收。不封版；pass必须有证据。触发词：tf-test-implement、测试执行、测试Agent选版、第5节点、跑用例、执行两灯、测试验收、run.state、测试节点。"
---

# tf-test-implement：用例跑完了吗？

第 5 节点「测试」只关心**跑没跑**：当前闭合清单内每条 run 的 `run.state` 全部 `done` 才推进；pass/fail/blocked/skip 都算已执行，通过与否留在 `run.result`，不进入⑤闸门。⑤开始/完成都不要求有效范围内对象测试状态全部 `passed`，也不要求⑥测试验收已完成；全部 pass 或有效放行、必测旅程独立通过、本版发现为空由⑥ `tf-test-check` 判定。有效 na 仅作缺陷对象不适用闭环（需求对象不再设测试状态，历史测试状态只读不参与门禁/进度），不冒充 passed 或替代旅程/run 通过结论。本技能写执行记录，不判断质量；075 封版版本还要求通过 `tf_journey.py` 追加真实用户实测尝试（见下文）。

090 起两件事：
- `--select`：测试Agent选择版本、建立唯一测试责任；只写委派，不写节点、不封版、不改测试版本号。
- 执行模式：受管版本先校验已选测试Agent，并从闭合`版本.用例清单`补齐`run`（`<版本>--<用例>`，state=todo，追加`版本.测试用例`），再写执行记录；整个过程不封版。

- 075 起：封版（073）后的版本，必验用户旅程每项必须有**有效用户实测**通过；内部测试、模拟、跳过、空清单不能点亮第六灯。测试尝试只追加；失败只记录失败尝试并返回缺陷候选/确认信息，不自动登记缺陷、不自动否决、不建派修/继任版本（098 A7-A）；环境故障走阻塞入口，不记缺陷。

- 角色：软件测试
- 节点：`ver.stage.test`（字段名「测试」）
- 表作用域：读 `版本管理`/`用例执行情况`/`测试用例`；写 `用例执行情况`/`版本管理`（`--select` 只写测试责任委派）
- 口径来源：`docs/RULES.md` 现行规则（R-TEST-002/004、R-STAGE-003/004/006 等）与对应契约

## 何时用

- 执行完一条或一批用例，要回写执行状态与结论。
- 想知道「测试节点还差哪几条执行记录」。

## 何时不用

- 派生用例/纳入版本 → `tf-test-plan`。
- 测试验收（缺陷清零/回归通过）→ `tf-test-check`。
- 登记缺陷 → 缺陷流程（直接写 `bug` 表）；技能不写 `bug`。

## 前置条件与检查项

| 检查 | 通过条件 | 不通过 |
|---|---|---|
| 版本 | 存在且 `planned`；行 id 形如 `vX.Y.Z` | `failed`，零写入 |
| 前序节点 | 前 4 个节点均 `done` | `failed`，指出缺哪个 |
| 测试责任与范围 | 当前测试责任有效、有效范围/顺延/重挂载记录有效；不要求缺陷测试状态全部 passed 或⑥ done | `failed`，指出对应前置条件 |
| 执行范围 | `--case` 或 `--all-pending` 二选一；目标必须在 `ver.测试用例` 清单里 | `failed` |
| 用例关系 | `run.用例号` 与 `run.用例` 指向同一条 `case` | `failed` |
| 状态/结果一致 | `done` 必须有 `result`；`todo` 时 `result` 为空 | 客户端先拒绝，服务端 400 也按 `failed` |
| 证据 | `--result pass` 必须给 `--evidence` | `failed` |

## 命令

```bash
export TF_BASE=http://localhost:8090
export TF_PROJECT=tableflow
export TF_AGENT=agent-tf-role

# 0) 测试Agent选版（前四灯done；旧契约还需联测/入口有效，身份项目按 Key+role 校验；不写节点/不封版）
python3 scripts/tf_test_implement.py --version v1.20.10 --select --apply
python3 scripts/tf_test_implement.py --version v1.20.10 --select --dry-run

# 执行前自动从闭合用例清单补齐run（受管项目）；未选测试Agent会拒绝

# 执行一条
python3 scripts/tf_test_implement.py \
  --version v0.7.0 --case 019-US1-AS1 --result pass \
  --evidence .tmp-shots/019/us1-as1.png --executor agent-tf-role --apply

# 执行本版所有待执行用例（证据目录统一给）
python3 scripts/tf_test_implement.py \
  --version v0.7.0 --all-pending --result pass --evidence .tmp-shots/019/

# 只读预览：列出待执行记录，不写
python3 scripts/tf_test_implement.py \
  --version v0.7.0 --all-pending --result pass --evidence .tmp-shots/019/ --dry-run

# 只写执行记录，不推进节点
python3 scripts/tf_test_implement.py \
  --version v0.7.0 --case 019-US1-AS1 --result pass --evidence ... --no-stage
```

`--case` 可传用例号（自动补 `<版本号>--`）或完整执行记录 id，可重复。`--note` 用于 `fail/blocked/skip` 的原因说明。

> 六个技能统一接受 `--apply`（显式确认写入，与默认行为等价）；`--dry-run` 优先于 `--apply`。

## 写与回读

每条目标 `run` 行 PATCH：

```json
{
  "执行状态": "done",
  "执行结果": "pass",
  "证据": ".tmp-shots/019/us1-as1.png",
  "执行时间": "2026-11-22T17:20:00+08:00",
  "执行人": "agent-tf-role"
}
```

写后 GET 单行比对上述字段；全部写完重新 GET `run` 表，逐条确认 `执行状态`。全部 `done` 后写 `ver.测试=done` 并回读六节点。三态按 012：`400`（状态/结果不一致、记录不在清单）不重试；`503`/超时按 `unknown` 回读。

## 报告要点

```jsonc
{
  "skill": "tf-test-implement",
  "result": "success",
  "counts": {"executed": 15, "pending": 0, "runs": 15},
  "checks": [{"name": "全部用例已执行", "ok": true, "detail": "15 条全部 done"}],
  "readback": {
    "run/v0.7.0--019-US1-AS1": {"ok": true, "fields": {"执行状态": {"expect": "done", "actual": "done", "ok": true}}},
    "ver/v0.7.0#nodes": {"测试": "done"}
  }
}
```

仍有待执行记录时：报告 `result=success`（本次指定范围已写成功）、`stage_advanced=false`，并给出 `blocker`；不把「测试」节点置 done。

## 常见坑

| 坑 | 说明 |
|---|---|
| 先写 `result` 再写 `state` | 020 会 400；一次 PATCH 同时写两者 |
| `todo` 却带结果 | 客户端先拒绝；不要试图绕过 |
| 同一版本重复建执行记录 | 行 id 固定；重跑就地更新 |
| 把 `fail` 当节点不推进 | ⑤节点只看 `state`；`fail` 不阻止「测试」节点完成，但会在⑥被拒并生成缺陷候选/进入缺陷流程 |
| ⑤提前要求全部 pass/对象全 passed/⑥ done | 拒绝；⑤只要求当前清单 run 全部执行状态 done，⑥才判通过/有效放行/必测旅程/本版发现 |
| 有效 na 当 passed 或替代旅程/run | 拒绝；na 需当轮理由/裁决人/证据三字段齐备，仅作不适用闭环，不替代必测旅程或 run 通过结论 |
| `pass` 不带证据 | 技能拒绝；证据是后续复核的唯一凭据 |
| 直接连数据库 | 只走 HTTP；缺表/缺字段报「项目契约未就绪或缺少字段」 |
| 打印凭据 | 严禁打印 `TF_API_KEY`/请求头 |

## 不做

- 不派生用例；`run` 只从闭合`版本.用例清单`生成，不在测试设计派生case。
- 不写 `bug` 表、不写 `indep`/`dep`。
- 不推进第 6 节点；不封版（封版/交付封存由既有073/测试前流程处理，测试实施不封版）。
- `--select` 不改版本节点/范围/测试版本号，不改`版本.用例清单`。


## 075 用户实测尝试与阻塞（封版交付）

`run` 仍是单项进度（本脚本仍写 `run` 的 state/result/evidence）；每次真实用户实测必须用
`scripts/tf_journey.py` 独立追加，绑定目标修订、交付摘要、环境、测试主体与证据。
封版版本的第六灯（`ver.测试验收=done`）由服务端校验：全部必验用例均有有效用户实测通过、
无未决阻塞、无原版否决；否则拒绝。

```bash
export TF_BASE=http://localhost:8091 TF_PROJECT=<项目> TF_ENV=test TF_API_KEY=... TF_AGENT=<B>

# 1) 先只看目标修订，拟独立反例（不含最低清单）
python3 scripts/tf_journey.py show --delivery-id <交付号> --what target
# 2) 再看封版最低清单（原清单只读，不改写）
python3 scripts/tf_journey.py show --delivery-id <交付号> --what checklist
# 3) 追加一次必验/独立尝试（revision 取交付当前 revision；同 operation-id 重放返回原回执）
python3 scripts/tf_journey.py attempt --delivery-id <交付号> \
  --expected-revision 1 --operation-id att-1 --kind mandatory --case-id <用例号> \
  --entry browser-ui --steps '["打开版本页","按用户路径操作"]' \
  --expected "用户看到…" --actual "用户实际看到…" --outcome pass \
  --evidence '{"screenshot":"evidence/1.png"}' \
  --environment '{"site":"b-site","deployment_generation":"gen-1","launch_state":"first_install","artifact_digest":"sha256:...","reset_before":true,"cleaned_after":true}'

# 4) 环境故障：报告阻塞并退出，不登记产品缺陷；恢复同包核验后解除
python3 scripts/tf_journey.py block --delivery-id <交付号> --expected-revision <rev> \
  --reason "现场服务不可用" --recovery-owner "现场管理员" --environment '{"site":"b-site"}'
python3 scripts/tf_journey.py resolve --delivery-id <交付号> --block-id <id> \
  --expected-revision <rev> --resolution '{"restored":true,"same_package":true}'

# 5) 读取结构化记录（attempts/blocks/veto/case_status）
python3 scripts/tf_journey.py show --delivery-id <交付号> --what journey
```

- `attempt` 的 `--outcome fail` 只记录失败尝试并返回 `defect_candidate`（可交给`tf-register`预览确认）与`requires_confirmation=true`：不自动写缺陷、不写原版否决、不建派修/继任版本；同操作重放不重复；失败尝试保留并阻断本交付⑥，后续 pass 不能改判。用户经`tf-register`确认单+确认号后才登记缺陷（按094规则处理发现版本影响）。
- `environment` 必填：`site`、`deployment_generation`、`launch_state`、`artifact_digest`
  （必须等于封版制品摘要）、`reset_before`、`cleaned_after`；缺一项或摘要不符实测不成立。
- `--internal` 标记内部检查，必验旅程会拒绝；环境阻塞用 `block`，不要用 fail 冒充环境故障。


## 076 后继复验、继承信息与部署回执

098 A7-A 起，旅程失败不再自动建立后继版本/派修/否决；后继版本由用户经`tf-dev-plan`建版并在需要时显式关联缺陷。既有后继数据/链接/部署回执的只读与记录接口保持兼容；后继交付封版后，如存在继承链接，materials 可带 `inherited_successor`（原最低清单/适用回归/原反例）。

```bash
# 后继版本 B 复验原反例：用原版失败/独立尝试号标记本次通过尝试
python3 scripts/tf_journey.py attempt --delivery-id <新交付号> --expected-revision 1 \
  --operation-id att-verify-1 --case-id <原用例或继承用例> --entry browser-ui \
  --steps '[\"按原反例步骤\"]' --expected "…" --actual "…" --outcome pass \
  --verifies-attempt-id <原失败尝试号> --evidence '…' --environment '…'
# 读取后继链/继承范围/部署回执
python3 scripts/tf_journey.py show --delivery-id <交付号> --what successors
python3 scripts/tf_journey.py show --delivery-id <交付号> --what inheritance
python3 scripts/tf_journey.py show --delivery-id <交付号> --what deployments
# 已发布版本的新故障：保留发布事实，只追加风险/回滚/后继回执
python3 scripts/tf_journey.py deploy --delivery-id <交付号> --expected-revision <rev> \
  --operation-id dep-risk-1 --kind risk --target prod --successor-version-id <后继版> \
  --body '{"risk":"用户升级后按钮不可用"}' --evidence '{"log":"risk.log"}'
```

- `show` 的六个只读接口（target/checklist/journey/successors/inheritance/deployments）
  返回 HTTP 200 裸载荷即视为成功读取；非 200 或明确 failed/unknown 仍按三态报错。
- 既有继承链接：实际复验通过后记录 `verified`；后继真正发布且存在链接时记录 `released`，原发布事件/交付不变；不再自动创建新链接。
- 旧版执行/批准不能复用：新版本必须有自己的交付、新的 B 实测与新的审批。
- 原版已发布后报告故障只允许追加 `deployed/risk/rolled_back/followup` 回执；原发布
  事件、清单摘要与发布状态不改。实际回滚用 `kind rolled_back` 留独立回执。


## 091：`--to 2` 执行两灯（测试实施 + 测试验收）

- 默认`--to 1`：只做测试实施，推进第5灯。
- `--to 2`（别名`--execute-until 2`）：第5灯完成后内部调用`tf-test-check`完成第6灯测试验收；同一测试Agent身份/Key、`TF_ENV=test`。
- 测试验收失败时：`tf-test-check`先写`测试验收=failed`，输出失败用例bug确认单（不写bug）；两灯编排返回失败并带`test_check.bug_confirmation_id`/`bug_confirmation`，不自动登记bug。
- 测试实施仍有待执行记录/测试灯未done：不调用测试验收，两灯返回失败。
- `--dry-run`：不写run/不调用测试验收；`--select`不能与`--to 2`同用。
- 用户确认失败用例bug确认单后，运行`tf-test-check --version <v> --confirm <id>`，由`tf-register`登记（来源test）。


## 115-AR 角色与编排口径

- 仅测试 Agent Key 可执行⑤；`--to 2` 仅表示测试域⑤⑥连续编排，不代做②或③④。


## 120-AR 收口口径

- 新身份模型项目契约 `board@8/protocol@5`：项目双 Agent 独立 Key、六灯按开发/测试分段；双状态对象使用开发状态/测试状态（BUG-v1.23.39-01：需求对象不再设测试状态，历史值只读，写入拒绝；仅缺陷使用测试状态）。
- 未闭环对象跨版本需显式顺延并留目标/原因；旧契约 `board@5/6/7` 保持只读兼容与显式迁移。
- 128-AR：身份项目测试域命令不读取旧 `project_inits` 设备/入口/联测状态作为阻断；迁移项目旧拓扑记录只读保留。


## DEP-27-BR ⑤/⑥门禁口径

- ⑤开始不要求缺陷测试状态全部 `passed`（需求对象不再设测试状态）、不要求测试结论闭环或⑥已完成；仍须测试责任有效、①至④就绪、有效范围与顺延/重挂载记录有效。
- ⑤完成只要求当前闭合清单每条用例有对应 run 且全部 `执行状态=done`（pass/fail/blocked/skip 均算已执行并留证）；不得要求全部 pass、缺陷测试状态全 passed（需求对象不再设测试状态）或⑥ done。

## 160-AR 来源历史与业务确认快照

- 来源版本原计划与首次测试结论快照不可被目标版本后续操作改写：目标对象 `failed`/`doing`/`passed`/未执行及目标完成只影响目标版本进度，来源历史完成率保持首次快照（如 8/10）；后续重挂/重新确认只更新目标关系/当前有效交付范围/业务确认快照与账本，不覆盖首次结论快照，不新增表/字段/第二进度真源。

## 158-AR 重挂后测试责任

- 缺陷对象测试状态、不适用裁决三字段只由缺陷「当前有效挂载版本」的最新有效测试委派责任人写入（需求对象测试状态/na 写入已停用一律 400）；当前有效挂载按当前范围关系与有效 `version_carryovers`/重挂载账本确定。
- 来源版本历史测试责任人只读保留，不得写入已重挂至目标版本的缺陷测试状态或影响目标版本完成率；需求历史测试状态不参与任何进度/门禁；目标版本未选择测试 Agent/委派为空或未生效时拒绝所有测试状态写入，不回退来源版本 Agent 或默认委派。
- 责任人变更后仅最新有效责任人可写；独立需求/依赖需求/缺陷三类对象及普通、批量、受管入口使用同一判定；当前有效挂载无法唯一确定时拒绝并报告候选版本。
- ⑥/⑤推进与失败 run 不自动代写对象测试状态 `passed` 或关闭（BUG-v1.23.39-02：失败用例若来源为既有缺陷，由 tf-test-check 按结果登记原缺陷 failed/passed，不新建重复缺陷）；旧契约 `board@5/6/7` 保持既有测试责任/状态字段兼容语义。有效 na 三字段与轮次严格按 142-AR 执行，不冒充 passed。
- ⑥测试验收（`tf-test-check`）才要求当前清单 run 全部 done 且每条 pass 或有效放行、必测旅程独立实测通过、本版发现为空；失败 run 阻断⑥但不阻断⑤；有效 na 不冒充 passed，也不替代必测旅程或 run 通过结论。
- 旧契约 board@5/6/7 保持既有旧状态字段兼容，不误套 board@8 双状态/na/放行门禁；规则源见 `docs/rules/current/platform/dual-state.yaml` R-ACCEPT-007。

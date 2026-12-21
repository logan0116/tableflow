---
name: tf-test-implement
description: "推进 tableflow board@5 版本第 5 节点「测试」（软件测试角色）：--select 由测试Agent选择版本建立测试责任；执行时从闭合版本.用例清单补齐run（<版本>--<用例>，todo）并写执行状态/结果/证据，全部done后写ver.测试=done；--to 2 测试域执行两灯，连带内部调用tf-test-check完成测试验收。不封版；pass必须有证据。触发词：tf-test-implement、测试执行、测试Agent选版、第5节点、跑用例、执行两灯、测试验收、run.state、测试节点。"
---

# tf-test-implement：用例跑完了吗？

第 5 节点「测试」只关心**跑没跑**：`run.state` 全部 `done` 才推进；通过与否留在 `run.result`，不进入版本闸门。本技能写执行记录，不判断质量；075 封版版本还要求通过 `tf_journey.py` 追加真实用户实测尝试（见下文）。

090 起两件事：
- `--select`：测试Agent选择版本、建立唯一测试责任；只写委派，不写节点、不封版、不改测试版本号。
- 执行模式：受管版本先校验已选测试Agent，并从闭合`版本.用例清单`补齐`run`（`<版本>--<用例>`，state=todo，追加`版本.测试用例`），再写执行记录；整个过程不封版。

- 075 起：封版（073）后的版本，必验用户旅程每项必须有**有效用户实测**通过；内部测试、模拟、跳过、空清单不能点亮第六灯。测试尝试只追加；失败只记录失败尝试并返回缺陷候选/确认信息，不自动登记缺陷、不自动否决、不建派修/继任版本（098 A7-A）；环境故障走阻塞入口，不记缺陷。

- 角色：软件测试
- 节点：`ver.stage.test`（字段名「测试」）
- 表作用域：读 `版本管理`/`用例执行情况`/`测试用例`；写 `用例执行情况`/`版本管理`（`--select` 只写测试责任委派）
- 口径来源：board@4 `rules.case_done`、`rules.run_state_result_consistency`、`rules.run_one_per_version_case`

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
| 把 `fail` 当节点不推进 | 节点只看 `state`；`fail` 不阻止「测试」节点，但会进缺陷流程 |
| `pass` 不带证据 | 技能拒绝；证据是后续复核的唯一凭据 |
| 直接连数据库 | 只走 HTTP；缺表/缺字段报「项目未迁到 board@5」 |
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

- 新身份模型项目契约 `board@8/protocol@5`：项目双 Agent 独立 Key、六灯按开发/测试分段；双状态对象使用开发状态/测试状态。
- 未闭环对象跨版本需显式顺延并留目标/原因；旧契约 `board@5/6/7` 保持只读兼容与显式迁移。
- 128-AR：身份项目测试域命令不读取旧 `project_inits` 设备/入口/联测状态作为阻断；迁移项目旧拓扑记录只读保留。

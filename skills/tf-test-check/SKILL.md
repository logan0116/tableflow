---
name: tf-test-check
description: "推进 tableflow 版本第 6 节点「测试验收」（测试 Agent；board@8/protocol@5 与旧契约兼容）：只检查本版 run 全部 done 且每条结果 pass 或带有效放行标记，不读依赖需求/缺陷旁证；全部通过且本版发现为空时写 ver.测试验收=done，本版发现非空时⑥不得done（DEP-25-BR：版本应转failed+dropped并写关闭理由/时间，失败用例确认登记新bug同样处置）。不通过先写 ver.测试验收=failed，再把完成但未通过的用例逐条生成 bug 候选，经 tf-register 出确认单；用户确认后带 --confirm <id> 由 tf-register 登记（来源 test）。触发词：tf-test-check、测试验收、第6节点、失败用例登记bug、bug确认单、发布闸门、gate。"
---

# tf-test-check：这版测试验收能过吗？

第 6 节点「测试验收」只检查测试工作：

1. 本版`版本.测试用例`(run)全部`执行状态=done`；
2. 每条`执行结果=pass`，或带有效放行标记（`放行标记=waived`且`放行批准人`、`放行理由`非空）。

**不再读取`依赖需求`/`缺陷`表旁证，不再自动登记“变更回归未通过”bug。** 变更回归由依赖需求自己管理；缺陷验证由用例承载。

- 角色：软件测试
- 节点：`ver.stage.test_accept`（字段名「测试验收」）
- 表作用域：读 `版本管理`/`用例执行情况`/`测试用例`；写 `版本管理`（节点）；bug由`tf-register`写
- 口径来源：`docs/RULES.md` 现行规则（R-TEST-001/002/003/005/006、R-BUG-011、R-REL-008）与对应契约

## 判定不通过

1. 先把`ver.测试验收`写`failed`（`todo`表示还没验收，`failed`才是验收没过）；`--dry-run`/`--no-stage`不写；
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
6. **DEP-25-BR**：本版发现非空时⑥测试验收不得写 `done`（即使run全部通过）；技能与后端门禁均拒绝，版本应保持/转为 `测试验收=failed`、`发布状态=dropped` 并写关闭理由/时间。失败用例确认登记新bug后，`tf-register` 的版本处置同样把发现版转 `dropped`，保留失败run/历史证据。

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
| 确认号对不上还写 | 拒绝；用户修改/run变化后必须重新预览确认 |
| 用缺陷/变更旁证阻断验收 | 不读；只看run是否完成、结果是否通过/有效放行 |
| 本版发现非空仍写done | 拒绝；服务端⑥门禁与技能都会阻止，版本应转failed+dropped |
| 失败run没有用例 | 标题退回run编号，bug候选不带case；不造悬空关联 |
| 待执行run也登记bug | 只有已完成且未通过的run才生成bug候选 |
| 打印凭据 | 严禁打印`TF_API_KEY`/请求头 |

## 不做

- 不写`bug`表（由`tf-register`写）、不写`dep.开发状态`、不写`run.result`。
- 不直接改`发布状态`、不发布；不推进`测试`灯；发现版 `dropped` 由 `tf-register` 内部调用 `tf-release --drop-for-bug` 完成。
- 不直接连数据库。

## 075 用户实测门槛（封版版本）

未封版版本第六灯按本版用例执行记录（run）复算，不要求用户旅程；已封版版本第六灯仍由服务端额外校验必测用户旅程/journey。本技能只做客户端测试工作复算与bug确认流程，不代做实测。


## 115-AR 角色与编排口径

- 仅测试 Agent Key 可执行⑥；失败候选/缺陷登记确认流程保持现行规则。


## 120-AR 收口口径

- 新身份模型项目契约 `board@8/protocol@5`：项目双 Agent 独立 Key、六灯按开发/测试分段；双状态对象使用开发状态/测试状态。
- 未闭环对象跨版本需显式顺延并留目标/原因；旧契约 `board@5/6/7` 保持只读兼容与显式迁移。
- 133-AR：⑥测试验收写入 done/failed 终态时服务端同事务把版本 `alive` 置 false；⑥失败/完成不自动重挂载，未通过对象仅用户显式 `version.remount` 到后续 alive 版本。
- 131-AR：⑥验收门禁只按有效范围排除当前有效显式顺延/重挂载的未通过对象；无有效账本或快照过期保持严格阻断，不伪造 done/passed。

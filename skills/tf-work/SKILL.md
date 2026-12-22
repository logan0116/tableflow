---
name: tf-work
description: "工作收件与双向接续（071-AR / DEP-13-BR）：create 提交 handed off 工作，next 按认证身份发现可办工作与恢复项，show/claim/renew/unclaim/ask/reply/checkpoint/complete/late-evidence/receipt 持久化任务、领取代次、问答、检查点与操作回执。读取不占用任务；写动作显式 --apply；旧领取不能提交，不代签、不点灯、不改冻结范围。触发词：tf-work、待办、领取工作、答复问题、工作回执、接续、handoff。"
---

# tf-work：从空白会话找到工作并接续

tf-work 是**当前版本委派双方的持久工作收件箱**，不是六灯、不是业务表任务板。它解决
“A 留下一件待办并退出，B 在空白会话里还能接上”的收件、领取、问答、检查点与回执问题。

**工作从哪里来**：初始开发工作由 `tf-dev-plan`/受管建版成功后按版本委派幂等生成
（`W-first-<project>-<version>`，`source=version_init`；重复不重复创建，建版失败随事务回滚）；
A/B 可以用本技能的
`create`（或认证 HTTP）提交交接待办；问题也会生成子工作。技能从协调端工作/领取记录读取，
按当前 API Key 主体与本版有效委派决定可办项；不依赖聊天历史，不读业务表来猜任务。

协调端保存工作，不依赖聊天历史或对方在线。**只读查询不占任务、不发写请求；写动作必须
显式 `--apply`（`--dry-run` 优先于 `--apply`）**。技能不签发凭据、不点灯、不发版，也不能
在没有宿主支持时自行唤醒模型。

## 环境变量

`TF_BASE`（协调端）、`TF_PROJECT`（默认 tableflow）、`TF_API_KEY`（只进 `X-API-Key` 头，
任何输出不打印）、`TF_AGENT`、`TF_ORIGIN`（`agent`/`human-request`/`seed`）。
工作按有效 API Key 的主体归属：需要凭据带 `subject_id`（或 label）且项目匹配。

## 启动动作（只读，无需先知道任务号）

```bash
# 查就绪、本人未结、待答复、待对账与配置缺口；读取不领取
python3 scripts/tf_work.py next

# 领取后按工作号展开材料、检查点、允许动作、事件与操作回执
python3 scripts/tf_work.py show --work W-xxxx

# 结果不明时按操作号找回原回执，已提交不重做
python3 scripts/tf_work.py receipt --operation-id op-xxxx
```

`next` 返回 `next`（下一项与原因）、`items`、`waiting`、`others`、`configuration_gaps`、
`hint`。有本人有效领取时优先展示续办；没有可办工作就说明原因或需启动谁。

## 创建交接（create，默认预览）

`create` 提交一份由当前版本另一侧责任主体领取的待办；`expected_revision` 是版本委派修订，
不传时从项目初始化只读视图取当前修订。

```bash
python3 scripts/tf_work.py create --version v1.7.0 --role test --title '验收 v1.7.0 交付' \
  --summary '按材料验收' --materials-json '[{"kind":"file","ref":"release/..."}]' \
  --expected-revision 1 --apply
```

## 写动作（默认预览；预览不写业务）

所有写动作必须带稳定 `operation_id`（缺省生成并打印）与 `expected_revision`
（缺省先只读回读当前修订并发送）。**同键同请求重试返回首次结果；同键改内容明确冲突**。
`renew/unclaim/checkpoint/ask/reply/complete` 必须带 `--claim-id`（`claim` 返回）；
旧领取在超时、改派或撤权后会被拒绝，不能提交结论。

```bash
# 1) 领取：取得 claim_id / attempt / 到期时间 / revision
python3 scripts/tf_work.py claim --work W-xxxx --apply
# 2) 保存进度
python3 scripts/tf_work.py checkpoint --work W-xxxx --claim-id 1 --apply \
  --checkpoint-json '{"step":"done","evidence":["..."]}'
# 3) 续期 / 归还（可带检查点）
python3 scripts/tf_work.py renew --work W-xxxx --claim-id 1 --ttl-seconds 1800 --apply
python3 scripts/tf_work.py unclaim --work W-xxxx --claim-id 1 --apply \
  --checkpoint-json '{"step":"half"}' --note '等待答复'
# 4) 提问：向对侧责任主体生成可领取事项，保存进度并释放原领取
python3 scripts/tf_work.py ask --work W-xxxx --claim-id 1 --apply \
  --question '缺少证据 X 的定位' --checkpoint-json '{"step":"waiting"}'
# 5) 答复问题事项（A/B 各自领取问题事项后）
python3 scripts/tf_work.py reply --work W-question --claim-id 2 --apply \
  --answer '证据位于 release/...' --materials-json '[{"kind":"file","ref":"release/..."}]'
# 6) 提交业务结果（仅当该工作 allowed_actions 含 complete）
python3 scripts/tf_work.py complete --work W-xxxx --claim-id 1 --apply \
  --result-json '{"passed":true}' --note '自验通过'
# 7) 迟到风险的独立补证：只追加事件，不改当前状态/修订
python3 scripts/tf_work.py late-evidence --work W-xxxx --claim-id 1 --apply \
  --evidence-json '{"ref":"release/.../late.log"}'
```

## 约定与边界

- `next/show/receipt` 只需只读权限的 API Key；写动作需要有效 API Key 的主体是本版当前委派
  责任主体（`required_role` 对应 dev/test），否则 403；配置缺口明确报出，不静默丢单。
- 提问会释放原领取并把原工作置为等待答复；答复成功后原工作恢复就绪，原责任不变。
  问答与检查点都不改动看板六灯与冻结范围。
- `complete` 只对明确允许的工作生效；禁止用它替代业务动作、发版或点灯。
- 退出码：0=success，1=failed（400/401/403/404/409/422 不重试），2=unknown（超时/5xx
  先按 `operation_id` 回读，确认才当成功；仍不清保持 unknown 并保留操作号）。


## 120-AR 收口口径

- 新身份模型项目契约 `board@8/protocol@5`：项目双 Agent 独立 Key、六灯按开发/测试分段；双状态对象使用开发状态/测试状态。
- 未闭环对象跨版本需显式顺延并留目标/原因；旧契约 `board@5/6/7` 保持只读兼容与显式迁移。

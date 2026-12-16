---
name: tf-init
description: "项目与版本初始化（070-AR / DEP-12-BR）：onboard 在空项目一键建设备、任意数量开发/测试 Agent、独立 Key 与隔离披露，创建即启用受管试点，不设置项目默认开发/验收对、不执行联测；project 保存项目名册与拓扑，version 固定版本委派，connect 由 Agent 用自身 Key 做 Agent→TF平台连通性校验，drill 保留 A→B→A 收发演练。project/version/drill 不签发密钥；onboard 例外需要管理口令。触发词：tf-init、onboard、一键初始化、项目初始化、版本初始化、设备拓扑、版本委派、连通性校验、收件演练。"
---

# tf-init：项目与版本初始化

受管试点的兼容新增入口；旧项目不受影响。**初始化不点灯、不占版本号、不授予点灯权限**。
`project`/`version`/`drill` 仍必须在项目外已有授权渠道签发的有效 API Key 下写入（不接受旧
`X-Agent-Id` 标签回退），且不签发密钥。`onboard` 是授权例外：用管理口令创建空项目拓扑、
设备、Agent 与独立 Key，写完隔离披露并启用受管试点后输出每个 Agent 的 prompt；不设置
项目默认开发/验收对，不执行联测，prompt 在何处执行由用户决定。预览与只读查询不发写请求。

## 环境变量

`TF_BASE`（协调端）、`TF_PROJECT`（默认 tableflow）、`TF_API_KEY`（只进 `X-API-Key` 头）、
`TF_AGENT`、`TF_ORIGIN`（`agent`/`human-request`/`seed`）。`onboard` 另外需要管理口令：
`TF_ADMIN_TOKEN`（兼容 `TABLEFLOW_ADMIN_TOKEN`），只进 `X-Admin-Token` 头，不落日志。

## 动作

| 动作 | 作用 | 写/读 |
|---|---|---|
| `onboard` | 空项目一键建设备、任意数量开发/测试 Agent、独立 Key 与隔离披露；启用受管试点；不设置项目默认对，不执行联测 | 默认预览；`--apply` 写 |
| `project` | 只读查看或保存项目名册/设备/入口/隔离披露/默认分工/试点开关 | `--show` 或 `--dry-run` 只读；`--apply` 写 |
| `version` | 只读预览或保存某版本委派修订（默认分工或显式改派） | 默认预览；`--apply` 写 |
| `connect` | Agent用自身项目Key发起Agent→TF平台连通性校验并记录项目、Agent、Key、入口、设备和时间；不要求其他Agent参与 | 默认预览；`--apply` 写 |
| `drill` | 演示件收发：`send`/`claim`/`respond`/`ack`/`list` | 写动作需要 `--apply` |

## 用法

```bash
export TF_BASE=http://localhost:8090 TF_PROJECT=tableflow
export TF_API_KEY=...  # 有效 API Key（受管初始化必需）

# 0) 空项目一键初始化（默认一设备两Agent；只输出各 Agent 的 prompt；不执行联测）
python3 scripts/tf_init.py onboard --device-ip 192.168.1.118 --dev-name "开发 A" --test-name "测试 B" --dry-run
python3 scripts/tf_init.py onboard --device-ip 192.168.1.118 --dev-name "开发 A" --test-name "测试 B" --apply

# 多设备、多Agent：--payload 或 --json；设备可以没有Agent，所有Agent必须挂在设备上
# {"devices":[{"name":"开发机1","ip":"192.168.1.101","agents":[{"name":"开发 A","role":"dev"}]},
#             {"name":"测试机","ip":"192.168.1.120","agents":[{"name":"测试 X","role":"test"}]}]}
python3 scripts/tf_init.py onboard --payload team.json --dry-run
python3 scripts/tf_init.py onboard --payload team.json --apply

# 1) 项目名册/默认分工：先预览，再保存（保存时自动带上当前 config_revision）
python3 scripts/tf_init.py project --payload project.json --dry-run
python3 scripts/tf_init.py project --payload project.json --apply

# 2) 收件演练 A→B→A（不点灯、不占版本号）
python3 scripts/tf_init.py drill --action send --apply \
  --from-agent agent-a --to-agent agent-b --from-entry e-a --to-entry e-b --piece '{"nonce":"n1"}'
# 切到 B 的入口/凭据：
python3 scripts/tf_init.py drill --action claim --drill-id drill-xxxx --apply --entry e-b
python3 scripts/tf_init.py drill --action respond --drill-id drill-xxxx --apply \
  --entry e-b --response '{"verified":true}'
# 切回 A：
python3 scripts/tf_init.py drill --action ack --drill-id drill-xxxx --apply --entry e-a
python3 scripts/tf_init.py drill --action list --agent agent-a --status acknowledged

# 3) 第一灯前版本初始化：默认沿用项目分工，可显式改派
python3 scripts/tf_init.py version --version v1.7.0 --use-defaults --apply
python3 scripts/tf_init.py version --version v1.7.1 \
  --payload version.json --apply

# 4) Agent连通性校验：在自己的设备和Key下执行；多入口时用 --entry 指定
python3 scripts/tf_init.py connect --apply
python3 scripts/tf_init.py connect --entry e-a --apply
```

`project.json` 形如：

```json
{
  "agents": [{"id": "agent-a", "name": "开发 A", "capabilities": ["dev"]}],
  "devices": [{"id": "dev-local", "name": "本机"}],
  "entries": [{"id": "e-a", "device_id": "dev-local", "agent_id": "agent-a",
               "receive_mode": "manual", "credential_ref": "key-ref-a"}],
  "isolation": [{"entry_id": "e-a", "credential": "unverified", "process": "shared",
                 "data": "user_declared", "basis": "用户声明"}],
  "defaults": {"dev": {"agent_id": "agent-a", "entry_id": "e-a"}, "test": null},
  "settings": {"coordinator": "http://127.0.0.1:8090", "archive": "release/", "test_site": "本机测试卷"},
  "managed_pilot": false
}
```

`version.json` 可含 `dev_agent`/`dev_entry`/`test_agent`/`test_entry`/`use_defaults`/
`expected_revision`/`base_project_revision`/`operation_id`；未给的修订由技能先读当前值填入，
显式带了旧修订则服务端按冲突拒绝（旧意图不得覆盖新分工）。

## 规则与边界

- **只读预览**：`project --show`、默认（无 `--apply`）的 `project`/`version` 预览、`drill --action list` 均不发写请求。
- **凭据签发**：`project`/`version`/`drill` 仍不签发密钥，凭据走管理渠道；`onboard` 例外，
  它通过管理口令创建 Agent 并签发每个 Agent 的项目 Key，随后输出对应 prompt。
- **onboard 边界**：只接受空拓扑项目；设备可以为空，所有Agent必须挂在一台设备上；
  至少一个开发Agent和一个测试Agent；创建隔离披露（shared/unverified/user_declared）并启用
  受管试点；不设置项目默认开发/验收对，不执行联测，不写版本或业务行。
- **connect 边界**：由Agent用自身项目Key发起；平台只记录成功结果，记录项目、Agent、Key、
  入口、设备和检查时间。项目不要求所有Agent都联测；未联测Agent不能创建版本，其他Agent
  不受阻塞。开发Agent和测试Agent不配对，都只通过平台协作。
- **旧演练兼容**：`drill` 产生的已确认A→B→A演练仍可读，旧项目原有联测证明和版本创建行为
  保持不变；新项目走`connect`。
- **不改旧项目判定**：仅 `managed_pilot=true` 的项目在创建/推进版本灯时校验本版有效委派、执行主体与凭据。
- **换绑**：先停用旧入口/换新入口并保存项目配置；受影响版本显示需接替；新入口完成收件演练后重跑 `version` 初始化，再续未结工作。
- **不做**：不代填版本节点、不写业务表行、不派业务任务、不创建正式版本行。

回执为 JSON（`result`/`mode`/`checks`/`writes`/`readback`），退出码 0=success、1=failed、2=unknown。

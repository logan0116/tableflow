---
name: tf-init
description: "项目与版本初始化（070-AR / DEP-12-BR）：project 保存项目名册、设备↔Agent 拓扑、入口、隔离披露与默认分工；version 在第一灯前解析并固定本版委派修订；drill 走 A→B→A 演示件收发演练。只读预览与写入分开，--apply 才写，不签发密钥、不点灯、不派业务任务。触发词：tf-init、项目初始化、版本初始化、设备拓扑、版本委派、收件演练。"
---

# tf-init：项目与版本初始化

受管试点的兼容新增入口；旧项目不受影响。**初始化不点灯、不占版本号、不授予点灯权限**。
项目配置与版本委派都必须在项目外已有授权渠道签发的有效 API Key 下写入（不接受旧
`X-Agent-Id` 标签回退）。预览与只读查询不发写请求。

## 环境变量

`TF_BASE`（协调端）、`TF_PROJECT`（默认 tableflow）、`TF_API_KEY`（只进 `X-API-Key` 头）、
`TF_AGENT`、`TF_ORIGIN`（`agent`/`human-request`/`seed`）。

## 动作

| 动作 | 作用 | 写/读 |
|---|---|---|
| `project` | 只读查看或保存项目名册/设备/入口/隔离披露/默认分工/试点开关 | `--show` 或 `--dry-run` 只读；`--apply` 写 |
| `version` | 只读预览或保存某版本委派修订（默认分工或显式改派） | 默认预览；`--apply` 写 |
| `drill` | 演示件收发：`send`/`claim`/`respond`/`ack`/`list` | 写动作需要 `--apply` |

## 用法

```bash
export TF_BASE=http://localhost:8090 TF_PROJECT=tableflow
export TF_API_KEY=...  # 有效 API Key（受管初始化必需）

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
- **不签发密钥**：凭据签发与吊销走管理渠道（`/api/admin/keys` 或 `backend/scripts/tf_keys.py`）。
- **不改旧项目判定**：仅 `managed_pilot=true` 的项目在创建/推进版本灯时校验本版有效委派、执行主体与凭据。
- **换绑**：先停用旧入口/换新入口并保存项目配置；受影响版本显示需接替；新入口完成收件演练后重跑 `version` 初始化，再续未结工作。
- **不做**：不代填版本节点、不写业务表行、不派业务任务、不创建正式版本行。

回执为 JSON（`result`/`mode`/`checks`/`writes`/`readback`），退出码 0=success、1=failed、2=unknown。

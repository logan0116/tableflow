---
name: tf-init
description: "项目初始化与连通性（127-AR/120-AR）：init 为全新项目创建/恢复 board@8/protocol@5 身份项目、六张业务表与开发/测试双 Agent 独立 Key；onboard 在空拓扑旧项目配置设备、任意数量开发/测试 Agent、独立 API Key 与隔离披露，创建即受管；connect 由 Agent 用自身项目 Key 做 Agent→TF 平台连通性校验。旧 project/version/drill 已清退；版本只由 tf-dev-plan 创建，测试/开发责任不设项目默认对，不再做 A→B→A 收发演练。触发词：tf-init、init、onboard、一键初始化、项目初始化、身份项目初始化、设备拓扑、连通性校验。"
---

# tf-init：项目初始化与连通性

**初始化不点灯、不占版本号、不创建版本、不授予点灯权限。**
旧 `project`/`version`/`drill` 已清退：版本只由 `tf-dev-plan` 创建；全新身份模型项目由 `init` 创建/恢复，已有空拓扑兼容项目由 `onboard` 配置设备与 Agent，日常保留 `connect` 连通性校验。`init`/`onboard` 是授权例外，需要管理口令；`connect` 必须由 Agent 用自身项目 API Key 发起。预览与只读查询不发写请求。

## 环境变量

`TF_BASE`（协调端）、`TF_PROJECT`（默认 tableflow）、`TF_API_KEY`（只进 `X-API-Key` 头）、
`TF_AGENT`、`TF_ORIGIN`（`agent`/`human-request`/`seed`）。`init`/`onboard` 另外需要管理口令：
`TF_ADMIN_TOKEN`（兼容 `TABLEFLOW_ADMIN_TOKEN`），只进 `X-Admin-Token` 头，不落日志。

## 动作

| 动作 | 作用 | 写/读 |
|---|---|---|
| `init` | 身份模型四步启动：创建/复用项目、绑定 board@8、补齐六张业务表/字段、登记开发/测试 Agent 与独立 Key，并返回就绪检查 | 默认预览；`--apply` 写 |
| `onboard` | 空项目一键建设备、任意数量开发/测试 Agent、独立 API Key 与隔离披露；创建即受管；不设项目默认对，不执行联测 | 默认预览；`--apply` 写 |
| `connect` | Agent 用自身项目 Key 发起 Agent→TF 平台连通性校验，记录项目、Agent、Key、入口、设备和时间 | 默认预览；`--apply` 写 |

## 用法

```bash
export TF_BASE=http://localhost:8090
export TF_ADMIN_TOKEN=...             # init / onboard 需要

# 0) 空项目一键初始化（默认一设备两 Agent；只输出各 Agent 的 prompt；不执行联测）
python3 scripts/tf_init.py onboard --device-ip 192.168.1.118 --dev-name "开发 A" --test-name "测试 B" --dry-run
python3 scripts/tf_init.py onboard --device-ip 192.168.1.118 --dev-name "开发 A" --test-name "测试 B" --apply
# 注：旧契约兼容路径；新项目优先使用下方 init

# 0b) 身份模型四步启动：从不存在项目初始化业务表、双 Agent 与独立 Key（127-AR）
python3 scripts/tf_init.py init --project <项目ID> --name "<项目名>" \
  --dev-name "开发 Agent" --test-name "测试 Agent" --apply

# 多设备、多 Agent：--payload 或 --json；设备可以没有 Agent，所有 Agent 必须挂在设备上
# {"devices":[{"name":"开发机1","ip":"192.168.1.101","agents":[{"name":"开发 A","role":"dev"}]},
#             {"name":"测试机","ip":"192.168.1.120","agents":[{"name":"测试 X","role":"test"}]}]}
python3 scripts/tf_init.py onboard --payload team.json --apply

# 1) Agent 连通性校验：在自己的设备和 Key 下执行；多入口时用 --entry 指定
export TF_API_KEY=...
python3 scripts/tf_init.py connect --dry-run
python3 scripts/tf_init.py connect --apply
python3 scripts/tf_init.py connect --entry e-a --apply
```

## 规则与边界

- **受管强制（旧契约）**：旧契约 `onboard` 创建即受管；保存项目不再接受 `managed_pilot=false`；旧契约受管项目不要求全员联测，但未联测的 Agent 不能创建版本（P5 旧校验原样保留）。
- **身份模型 init**：`board@8/protocol@5` 身份模型项目由 `init` 登记项目 Agent（开发/测试角色）与独立 Key，不建设备/IP/入口、不要求旧 `managed_pilot`/联测/`project_inits`；建版与测试域仅按有效 Key+项目+角色+版本窗口+身份委派判定，不在 init 阶段建版本或点灯。
- **身份初始化就绪（127-AR）**：`init` 对不存在的项目一次事务创建项目、绑定 `board@8/protocol@5`、按 board@8 模板补齐六张业务表与字段、登记开发/测试 Agent 与各自独立 Key；返回 `readiness.ready` 与缺口列表。重复初始化幂等复用绑定/Agent/既有有效 Key，缺表/缺字段可重跑补齐，同名角色冲突拒绝零写入；旧契约项目拒绝静默改绑（先显式迁移）。
- **凭据**：`onboard` 用管理口令创建 Agent 并签发每 Agent 的项目 Key，输出对应 prompt；`connect` 必须使用 Agent 自己的项目 Key，不能用管理员、其他 Agent 或 `X-Agent-Id` 代发。
- **onboard 边界**：只接受空拓扑项目；设备可以为空，所有 Agent 必须挂在一台设备上；至少一个开发 Agent 和一个测试 Agent；创建隔离披露并启用受管；不写版本或业务行。
- **connect 边界**：只记录连通性校验；Key 吊销、入口停用、设备或凭据换绑后旧记录失效；不要求 A/B 成对或直接交互。
- **旧入口清退**：`project`/`version`/`drill` 命令、`/init/version`、`/init/drills` 路由和旧 `X-Agent-Id` 回退均已删除；旧项目按迁移窗口处理，不保留旧数据兼容。
- **不做**：不代填版本节点、不写业务表行、不派业务任务、不创建正式版本行。

回执为 JSON（`result`/`mode`/`checks`/`writes`/`readback`），退出码 0=success、1=failed、2=unknown。


## 120-AR 收口口径

- 新身份模型项目契约 `board@8/protocol@5`：项目双 Agent 独立 Key、六灯按开发/测试分段；双状态对象使用开发状态/测试状态。
- 未闭环对象跨版本需显式顺延并留目标/原因；旧契约 `board@5/6/7` 保持只读兼容与显式迁移。

# protocol@3

**状态**　方向已确认，正文已转入 `specs/`；实现与验收在 v1.15.0，尚未替代 `protocol@2`。
**配套**　[board@6](../019-test-contract/board@6.yaml)、[新约设计记录](../../docs/product/next/new-contract/README.md)。v1.15.0 / `DEP-20-BR`。

## 1. 契约选择与认证

- 协议按项目选择。新项目默认 `board@6/protocol@3`；未迁移项目继续 `protocol@2`，旧路径和旧语义不变。
- 每个受管写命令解析调用者的项目绑定、密钥、职责、当前契约；请求不能自行指定或降级契约。
- 旧客户端、未绑定项目或跨项目密钥不能写新契约的受管对象。拒绝发生在写业务数据和写审计之前；失败审计仍保留。
- `GET /api/agent/v3/projects/{project_id}/capabilities` 是协议入口。返回当前 `contract`、`protocol`、契约修订/摘要、项目模式、可用动作和错误码版本。未知契约不得按旧版处理。

## 2. 回执与错误

所有受管命令采用同一外层：

```json
{"result": "success|failed|unknown", "data": {}, "error": "", "error_code": "", "operation_id": ""}
```

- `success` 表示服务端事务已提交，需回读验证业务事实；`failed` 表示明确拒绝或业务规则不成立；`unknown` 表示结果不确定。
- 超时、连接失败、存储不可用和未收到回执的 5xx 归一为 `unknown`。客户端先按同一授权查原操作，再决定是否用同 `operation_id` 有限重试。
- 已知错误码（草案）：`auth_required`、`forbidden`、`contract_mismatch`、`old_write_rejected`、`invalid_request`、`not_found`、`revision_conflict`、`operation_conflict`、`release_ineligible`、`release_immutable`、`stage_schema_invalid`、`migration_frozen`、`migration_new_writes`、`storage_unavailable`。
- HTTP 状态表达类别，业务处理只能依赖 `result`、`error_code` 和 `data`。读写都必须有稳定信封；不能有的路径裸载荷、有的路径用 `detail`。
- 错误不得把失败说成成功。失败的发布、验收或资格重算不得留下部分成功事实；同事务的回执与审计要么都写入，要么都不写入。

## 3. 操作、修订与并发

- 受管写携带稳定 `operation_id`、请求指纹和适用时的 `expected_revision`。同项目同主体对同一 `operation_id`：
  - 同指纹：返回原回执，不重复写业务变化；
  - 同 id 不同指纹：`operation_conflict`；
  - 过期修订：`revision_conflict`，调用方回读后再决定。
- 领取、交付、发布、验收必须原子推进自身状态和关联对象，不靠客户端分步拼出一个“通过”。
- 只追加事实（证据、尝试、回执、事件）不得被重跑覆盖；后一次尝试不能抹去前一次失败。
- 查询原操作入口：`GET /api/agent/v3/projects/{project_id}/operations/{operation_id}`（与现有 work/delivery 操作查询统一）。`GET` 无副作用。

## 4. 命令清单（草案）

### 4.1 工作

前缀：`/api/agent/v3/projects/{project_id}/work`

| 方法 | 路径 | 作用 |
|---|---|---|
| GET | `/next` | 我的待领、未结和待答复工作 |
| GET | `/{work_id}` | 工作详情、材料、检查点与允许动作 |
| GET | `/operations/{operation_id}` | 旧工作操作回执 |
| POST | `/` | 受理并保存工作 |
| POST | `/{work_id}/claim` | 按修订领取，生成代次 |
| POST | `/{work_id}/renew` | 续有效期 |
| POST | `/{work_id}/unclaim` | 主动交还 |
| POST | `/{work_id}/checkpoint` | 追加检查点 |
| POST | `/{work_id}/ask` | 追加问题 |
| POST | `/{work_id}/reply` | 追加答复 |
| POST | `/{work_id}/complete` | 由业务事实结束工作 |
| POST | `/{work_id}/late-evidence` | 追加迟到证据 |

工作状态：`ready` / `claimed` / `waiting_answer` / `blocked` / `done`。读取不认领；领取写入有效期；超时或用旧代次提交立即失效。

### 4.2 交付与验收

前缀：`/api/agent/v3/projects/{project_id}/deliveries`

| 方法 | 路径 | 作用 |
|---|---|---|
| POST | `/prepare` | 准备封版输入与清单 |
| POST | `/preflight` | 预检范围、基线与取用权 |
| POST | `/` | 一次封版并生成唯一交付 |
| GET | `/by-version/{version_id}` | 按版本查唯一交付 |
| GET | `/{delivery_id}` | 交付详情与当前资格 |
| GET | `/{delivery_id}/artifact` | 取用封存原件 |
| POST | `/{delivery_id}/events` | 追加交付事件 |
| POST | `/{delivery_id}/release` | 发布领域命令；复核当前资格并提升同一原件 |
| GET | `/{delivery_id}/target` | 实际目标与代次 |
| GET | `/{delivery_id}/checklist` | 封版清单 |
| GET | `/{delivery_id}/journey` | 用户旅程与当前完成情况 |
| POST | `/{delivery_id}/attempts` | 追加用户实测 |
| POST | `/{delivery_id}/blocks` | 登记环境/现场阻塞 |
| POST | `/{delivery_id}/blocks/{block_id}/resolve` | 解除阻塞 |
| GET | `/{delivery_id}/successors` | 后继关系 |
| GET | `/{delivery_id}/inheritance` | 继承范围与未发增量 |
| GET | `/{delivery_id}/deployments` | 部署回执 |
| POST | `/{delivery_id}/deployments` | 追加实际部署事实 |

- 交付状态 `sealed` / `released`；尝试 `pass` / `fail`；阻塞 `open` / `resolved`；后继 `bound` / `verified` / `released`。
- `released` 只能由 `/release` 写；`planned` 初始化与 `dropped` 放弃继续走现有版本管理入口。通用行写、建行、改表、导入和删除不得置 `released`，不得改封版原件、清单摘要或已记录结论；已发布版本不得经通用写降级。
- `/release` 在同一事务中重算当前资格、验证目标与原件、记录发布授权和实际部署事实，并回读。目标漂移或资格不足时拒绝；不能换包、移动基线或退回同版本。
- 环境阻塞不算产品失败，也不能让对应必验项通过。

### 4.3 初始化与配置

070 的项目/版本初始化、演练和 078 的项目配置在本轮沿用现有受管路径，仍受项目契约绑定和密钥范围约束：

- `POST /api/agent/projects`（新项目写入默认新约）
- `POST /api/agent/projects/{project_id}/init/project`
- `POST /api/agent/projects/{project_id}/init/version`
- `POST /api/agent/projects/{project_id}/init/drills` 及 `claim` / `respond` / `ack`
- 078 的设备、Agent、密钥配置继续走人侧管理例外，不作为业务数据写入口。

是否把这些路径统一迁入 `/api/agent/v3`，在转入 `specs/` 前决定；未决定前不改变旧路径行为。

## 5. 旧写入拒绝与发布规则

- `board@6` 项目的受管写必须使用绑定该项目的有效 API Key。旧 `X-Agent-Id` 回退、无 Key、未绑定项目或跨项目的 Key 一律拒绝；`capabilities` 之外的写入口不能凭旧标签绕过。通用表/字段/行写与项目删除要求 `scope` 含 `init`；`scope` 为空表示该 Key 不受范围限制。项目创建是建立契约的入口，创建后立即受此约束。
- 项目契约迁移期间进入 frozen 窗口，所有项目写（含管理配置写）返回 `migration_frozen`；迁移后产生新写入的项目不能回退，返回 `migration_new_writes`。迁移预检、备份路径、应用和回退结果写入项目迁移账本。
- 新契约项目的受管对象只能经受管命令写。通用 `/api/agent/tables/**` 行写、字段/表修改、导入、删除必须检查契约与对象归属；命中受管对象时返回 `old_write_rejected`/`forbidden`，业务不变。
- 版本发布状态不得由通用 PATCH 写入。发布命令之外对发布状态的写入一律拒绝，即使请求带有效密钥。
- 版本表身份用表 id 的 `-ver` 约定、发布状态字段或至少两个节点候选识别；节点按契约字段标签或字段 id 的 `stage-*` 语义段识别。标记为版本表后，缺失、重复、类型或值域不符、存在未归属六节点的同值域枚举字段时拒绝推进并返回 `stage_schema_invalid`；不能按字段数量或“碰巧同为四态”猜结构。
- 历史验收结论按当时规则保留；当前资格按当前证据复算。已发布版本只能追加发布、回滚、风险和后续事实，不能重新构建、换包或改历史决定。

## 6. 验收重点

1. 旧项目按 `protocol@2` 行为不变；新项目 capabilities 返回 `protocol@3`。
2. 旧客户端写新契约受管对象被拒；同项目不产生第二套资格。
3. 发布状态绕过与六灯结构漏检被阻断。
4. 同操作重放只产生一次业务变化；同 id 异请求冲突；重启后可按操作号找回。
5. 迁移前后、停写、备份、失败恢复和回退都有可回读记录。

# protocol@5 接口参考

**状态**　接口参考（原 `specs/012-protocol/protocol@3.md` 迁入）；规范规则已统一到 `docs/rules/current/`，本文件只保留路由、命令与接口形状，不再重复规则正文。

**配套**　[board@8](board@8.yaml) · [规则目录](../README.md)

**路由前缀**　沿用既有 `/api/agent/v3` 前缀，协议标识升级为 `protocol@5`；已有 `protocol@2/3/4` 项目继续按原绑定工作或显式迁移。

**身份接口**　新增 `GET /api/projects/{project_id}/identity`、`POST /api/admin/projects/{project_id}/identity/init`、`POST /api/admin/projects/{project_id}/agents/{agent_id}/reissue-key` 与 `POST /api/admin/projects/{project_id}/contract-migration/...`；身份基于项目 API Key 绑定的 Agent 角色，不依赖设备/入口。

## 关联规则

- 契约选择与认证：`R-CB-001`～`R-CB-005`、`R-ID-003`、`R-WRITE-003`
- 信封、三态、错误码与 HTTP：`R-WRITE-005`～`R-WRITE-009`
- 幂等、并发、只追加与操作查询：`R-WRITE-001`、`R-WRITE-010`～`R-WRITE-012`
- 发布与旧写拒绝：`R-REL-004`、`R-REL-006`、`R-ID-005`、`R-MIG-002`
- 版本表结构识别：`R-VER-002`
- 工作/交付状态与配置路径：`R-WORK-001`、`R-DLV-001`、`R-ID-001`、`R-CB-005`

## 响应信封形状

```json
{"result": "success|failed|unknown", "data": {}, "error": "", "error_code": "", "operation_id": ""}
```

字段语义、错误码集合与三态规则见 `R-WRITE-005`～`R-WRITE-009`。

## 操作查询

`GET /api/agent/v3/projects/{project_id}/operations/{operation_id}`（无副作用，行为见 `R-WRITE-012`；工作操作回执见 §4.1）。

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

工作状态见 `R-WORK-001`。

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

交付状态见 `R-DLV-001`，发布与不可改写规则见 `R-REL-004`/`R-REL-006`。

### 4.3 初始化与配置

070 的项目/版本初始化、演练和 078 的项目配置在本轮沿用既有受管路径，仍受项目契约绑定和密钥范围约束（`R-CB-005`、`R-ID-001`）：

- `POST /api/agent/projects`（新项目写入默认新约）
- `POST /api/agent/projects/{project_id}/init/project`
- `POST /api/agent/projects/{project_id}/init/version`
- `POST /api/agent/projects/{project_id}/init/drills` 及 `claim` / `respond` / `ack`
- 078 的设备、Agent、密钥配置继续走人侧管理例外，不作为业务数据写入口。

**待定（非规则）**　是否把这些路径统一迁入 `/api/agent/v3`，在转入 `specs/` 前决定；未决定前不改变旧路径行为。


## 双状态对象接口（117/118-AR）

- 独立规格需求、依赖变更需求、缺陷三表的 `开发状态`（pending/doing/done/rejected/dropped）仅开发 Agent 可写；`测试状态`（pending/doing/passed/failed/na）仅测试 Agent 可写，`na` 必须填写理由/证据。
- 缺陷开发 `done` 后仍由测试验证，`测试状态=passed` 才视为关闭；失败可回流开发返工。
- ③开发按对象开发状态完成判定；④开发验收不依赖测试状态；⑥测试验收与发布预检要求对象测试状态为 `passed` 或带理由的 `na`。
- 旧契约项目继续使用旧状态字段；旧项目显式迁移到 `board@8/protocol@5` 时按 110-AR 映射转换并记录历史理由。

# protocol@2 接口参考（旧项目过渡）

**状态**　旧协议接口参考；规范规则已冻结到 [legacy/protocol@2.yaml](../legacy/protocol@2.yaml)（`R-LEG-001`～`R-LEG-046`，原 `P2-xxx` 别名），标注 `legacy-only`，在 board@5/protocol@2 项目迁移完成后退出。完整历史规格见 [docs/archive/protocol@2-spec.md](../../archive/protocol@2-spec.md)。

本文件只保留接口形状、错误表与审计字段定义；规则正文不再重复。三态判定规则（原 P-024）对应 `R-LEG-024`。

## 请求体形态（写接口）

**请求体形态（写接口；路径里的id优先，body.id可省但必须一致）**

> `protocol@2` 起，请求体**只接受下表列出的顶层键**，多一个键即 `400 failed`，整请求不做部分写入。

| 方法/路径 | 请求体 | 说明 |
|---|---|---|
| `POST /api/agent/projects` | `{id?, name}` | 建项目；`id`省略则服务端生成 |
| `DELETE /api/agent/projects/{project_id}` | 无 | 级联删表/字段/行 |
| `POST /api/agent/projects/{project_id}/tables` | `{id?, name, order?}` | 建表；`order`省略则追加 |
| `PATCH /api/agent/tables/{table_id}` | `{name?, order?}` | 改名/改序 |
| `DELETE /api/agent/tables/{table_id}` | 无 | 被relation引用时拒绝 |
| `POST /api/agent/tables/{table_id}/fields` | `{id?, name, type, options?, order?, visible?}` | 建字段；computed建后自动重算 |
| `PATCH /api/agent/fields/{field_id}` | `{name?, type?, options?, order?, visible?}` | 改字段；改后重算依赖方 |
| `DELETE /api/agent/fields/{field_id}` | 无 | 删字段 |
| `POST /api/agent/tables/{table_id}/recompute` | 无 | 手动重算本表及依赖方 |
| `POST /api/agent/tables/{table_id}/rows/{row_id}` | `{id?, values}` | 建行；`values`键为字段id |
| `PATCH /api/agent/tables/{table_id}/rows/{row_id}` | `{values?, overrides?}` | 合并更新；覆盖计算字段；`id` 一律拒绝 |
| `DELETE /api/agent/tables/{table_id}/rows/{row_id}` | 无 | 硬删除 |

| 编号 | 规则 | 现状 | 判定方式 |

## 错误码与响应形态

### 6. 错误码表

| HTTP | `result` | 触发（示例） | 客户端处置 |
|---|---|---|---|
| 200 | `success` | 写入成功；recompute完成 | 按客户端清单第8步做回读校验，通过即终态success |
| 400 | `failed` | 缺身份；`X-Origin`非法；未知字段键；未知顶层键；枚举外值；行id非法/不可变；行/表/项目/字段不存在；id已存在；type/options非法；relation目标不存在或跨项目；计算字段直写；覆盖非计算字段或缺reason；`allow_override=false`；gate字段设值；`body.id`不一致 | 不重试，修请求或按幂等配方回读对账 |
| 401 | `failed` | 无效key、已吊销key | 不重试，换key或走013签发流程 |
| 404 | 无（`detail`） | 读接口：项目/表/行不存在 | 按failed处理，核对id |
| 405 | 无（`detail`） | 对人侧路径发写请求 | 按failed处理，改走`/api/agent` |
| 422 | 无（`detail`） | JSON语法错误、body类型不符（FastAPI默认校验） | 按failed处理，修请求体；此类请求无审计 |
| 503 | 无（`detail`） | 存储不可用（读连接或写依赖失败）；锁冲突的唯一HTTP形态（写事务与失败审计同时遇锁，qa V062-02与我方探针均复现） | 按unknown处理：先回读，不能定案再退避重试同一幂等键 |
| 503 | `unknown` | 保留：服务端无法确定提交结果时使用（当前无产生路径） | 按unknown处理，回读定案 |
| 5xx其他/超时/非JSON | 无 | 网关、代理、进程崩溃、网络中断 | 按unknown处理，回读定案 |


## 写入审计字段与动作枚举

**P-041 `write_audit`字段（服务端每个写请求一条）**

| 字段 | 类型 | 含义 | 现状 |
|---|---|---|---|
| `id` | 自增整数 | 审计序号 | 满足 |
| `agent_id` | 文本 | 调用者身份：key的label或`X-Agent-Id`；鉴权失败时为请求携带值或`-` | 满足 |
| `key_id` | 文本/null | 发起请求的key标识；旧`X-Agent-Id`调用为null | 满足（013） |
| `origin` | 文本 | `agent`/`human-request`/`seed`，非法值记`agent` | 满足 |
| `action` | 文本 | 动作枚举（见P-042） | 满足 |
| `target` | 文本 | 目标：项目id/表id/字段id/`表id/行id`/`-` | 满足 |
| `payload` | 文本/null | 请求体JSON，截断至4000字符 | 满足（`write_service.py`的`_audit_row`） |
| `result` | 文本 | `success`/`failed`（`unknown`保留） | 满足 |
| `error` | 文本/null | 失败原因（中文，人读） | 满足 |
| `created_at` | 文本 | ISO8601`+08:00`秒级 | 满足 |

**判定方式**：`SELECT * FROM write_audit ORDER BY id DESC LIMIT 1`逐列对照；列集合与`db.py`的`write_audit`建表语句一致，`payload`长度≤4000。

**P-042 `action`与`target`枚举**

| `action` | `target` | 触发 |
|---|---|---|
| `project.create` | `-` | 建项目 |
| `project.delete` | 项目id | 删项目 |
| `table.create` | 项目id | 建表 |
| `table.update` | 表id | 改表名/顺序 |
| `table.delete` | 表id | 删表 |
| `table.recompute` | 表id | 手动重算 |
| `field.create` | 表id | 建字段 |
| `field.update` | 字段id | 改字段 |
| `field.delete` | 字段id | 删字段 |
| `row.create` | `表id/行id` | 建行 |
| `row.update` | `表id/行id` | 改行/覆盖 |
| `row.delete` | `表id/行id` | 删行 |
| `key.issue` | `key_id` | 签发key（013 CLI） |
| `key.revoke` | `key_id` | 吊销key（013 CLI） |

**判定方式**：对每类写操作各执行一次，读审计`action`/`target`与上表一致；出现表外`action`视为协议外新增，需更新本文。

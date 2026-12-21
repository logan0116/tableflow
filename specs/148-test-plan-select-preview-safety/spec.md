# Feature Specification: tf-test-plan --select --dry-run 失败语义与零副作用

**Feature Branch**: `148-test-plan-select-preview-safety`

**Created**: 2026-12-21

**Status**: Draft

**Input**: 2026-12-21 Review P1-10：选版预览会把能力检查失败报告为成功，首次预览还记录联测。缺少项目凭据时能力查询 401，选版 dry-run 仍退出码 0、success、errors=[]，同条件正式选版失败；首次有效测试身份预览令联测记录 1→2，委派、灯位、清单和该次写审计数不变。按 123 FR-004/006，预览必须保留失败或未知语义并使用不产生联测记录的校验路径。

## User Scenarios & Testing

### User Story 1 - 预览正确处理能力查询失败、未知结果与角色校验失败 (Priority: P0)

作为测试负责人与规则维护者，我需要 `tf-test-plan --select --dry-run` 在能力查询失败、结果未知、缺少/无效凭据或角色校验失败时，明确返回失败或未知语义并给出原因，绝不能包装成 `success` 且 `errors=[]`；其判定必须与同条件正式选版一致。

**Independent Test**: 在临时环回服务环境分别构造缺少 API Key、无效 Key、无权限/角色不符身份、能力接口返回 401/403/5xx/超时/畸形 JSON、合法测试身份等场景，运行 `tf-test-plan --select --dry-run`，核对退出码、report.result、errors/状态与正式选版对照，并检查数据库前后无副作用。

**Acceptance Scenarios**:

1. **Given** 缺少项目凭据、Key 被撤销/无效或能力查询返回 401/403，**When** 执行 `tf-test-plan --select --dry-run`，**Then** 命令非成功（非 0 退出码或明确 `failed`/`unknown`，errors 包含能力查询/鉴权失败原因），不得输出 `result=success` 且 `errors=[]`；不得继续把角色校验失败当作成功，同条件下正式选版同样失败且两者不矛盾（`R-SELECT-148-001`）
2. **Given** 能力查询超时、5xx、响应非 JSON/缺少关键字段或结果未知（例如网络异常、服务不可用），**When** 执行 `--select --dry-run`，**Then** 必须保留 `unknown`/失败语义（非 0 退出码或显式 unknown 并带原因），不得默认为成功或跳过角色校验；不得写任何业务记录，允许用户安全重试（`R-SELECT-148-002`）
3. **Given** 能力查询成功但调用方身份不是测试 Agent（如开发 Key）、或被撤销/无效身份、或角色/权限校验失败，**When** 执行 `--select --dry-run`，**Then** 返回明确失败（角色/身份原因）且非成功退出码，零业务写入；只有具备有效测试身份/角色的预览才可返回成功预览结果（`R-SELECT-148-003`）

### User Story 2 - dry-run 零业务副作用并保留正式选版与正常联测行为 (Priority: P0)

作为维护者，我需要 `--select --dry-run` 首次与重复访问均不产生委派、联测记录、修订、灯位、清单、写审计、写入代次等任何业务副作用；`--apply --dry-run` 组合遵循 dry-run 优先且同样零副作用；正式选版与正常联测行为保持不变。

**Independent Test**: 对首次访问、重复访问、缺凭据、无效身份、角色失败及 `--apply --dry-run`/`--dry-run --apply` 组合，在命令前后对版本委派（含 revision）、联测记录、版本灯位/清单、write_audit、write_epoch/project_contracts、业务行等做数据库前后差异断言；再执行不带 dry-run 的正式 `--select --apply` 验证委派与正常联测记录按既有规则生效。

**Acceptance Scenarios**:

1. **Given** 测试身份首次执行 `tf-test-plan --select --dry-run`（数据库联测记录为 0 或已有 1 条）及重复执行多次，**When** 比较执行前后数据库，**Then** `version_delegations`（含 revision/委派主体）、`agent_connectivity_checks`/联测记录、版本灯位与用例清单、`write_audit` 条数/内容、`project_contracts.write_epoch`、业务行/凭据均完全不变；dry-run 不签发/更新 Key，不提交任何事务（`R-SELECT-148-004`）
2. **Given** 缺凭据、无效身份、角色不符、能力失败或未知结果，**When** 以 `--select --dry-run`、`--apply --dry-run` 或 `--dry-run --apply`（含 `--select` 组合）执行，**Then** 一律以 dry-run 语义处理：失败/未知如实返回且零业务副作用；合法测试身份下 `--apply --dry-run` 只做预览不建立委派/不写联测/不改灯位/不清单/不写审计/不计代次，且 `--dry-run` 优先于 `--apply`（`R-SELECT-148-005`）
3. **Given** 合法测试身份执行正式 `tf-test-plan --select --apply`（不带 dry-run），**When** 建立测试责任与执行正常选版，**Then** 正式选版按既有规则创建/修订委派、记录必要审计并保留正常联测行为（首次有效调用可按 113/123 设计记录联测），role 不符/缺凭据仍拒绝且不产生半成品；已有 123/115/116 等正式选版与联测语义不回归（`R-SELECT-148-006`）

## Functional Requirements

- **FR-001**: `tf-test-plan --select --dry-run` 的能力查询必须检查 HTTP 状态/业务结果；缺少凭据、401/403、5xx、网络超时、响应非法/字段缺失或任何非预期结果均不得视为成功，必须返回非成功退出码或显式 `failed`/`unknown` 及原因，禁止 `result=success` 且 `errors=[]` 伪装；同条件正式选版保持失败。
- **FR-002**: dry-run 在不依赖能力查询成功的前提下完成身份与角色校验（测试 Agent 角色/有效身份），失败即拒绝并保留原因；禁止仅在能力调用成功时才校验角色而跳过失败路径；查询/校验路径必须使用不提交任何写操作/联测/审计的只读方式。
- **FR-003**: dry-run 零业务副作用：不得新增/修改 `version_delegations`、委派 revision、`agent_connectivity_checks`/联测记录、版本灯位/用例清单、`write_audit`、`project_contracts.write_epoch`、业务行、Agent/Key/凭据或其它持久数据；首次访问与重复访问、失败路径均满足前后数据库一致，不因预览触发任何提交。
- **FR-004**: `--apply` 与 `--dry-run` 同时出现时（任意顺序）以 dry-run 优先，不执行正式选版/不建立测试责任/不写联测/不写审计；合法身份返回预览结果，非法/缺凭据/未知结果返回对应失败或 unknown 语义且零副作用。
- **FR-005**: 正式 `--select --apply`（无 dry-run）保持既有选版/测试责任建立、委派创建或修订、审计记录与首次/正常联测行为；仅具备有效测试角色与凭据可成功，失败零半成品；正常 API 能力查询/联测记录行为对其他合法命令不被破坏。
- **FR-006**: 新增回归必须覆盖首次/重复 dry-run、缺少凭据、无效 Key/身份、角色不符、能力接口 401/403/5xx/超时/畸形响应、未知结果、`--apply --dry-run` 与 `--dry-run --apply` 组合，以及数据库前后差异（委派/联测/修订/灯位/清单/写审计/代次/业务行）；保留 123/122/115/116/127 等正式选版与预检语义，不通过改测试断言或伪造成功修复。

## Edge Cases

- 缺少 `TF_API_KEY` 或 Key 无效时能力查询 401：必须失败/unknown，不得因为跳过能力调用而输出 success/errors=[]；不得在错误里泄露 Key/口令。
- 能力查询 200 但响应 JSON 缺字段/类型异常或 `managed=false`/契约不支持：视为未知或角色/能力失败，不默认为可预览成功。
- 能力查询超时/5xx/连接失败：保留 unknown/failure 语义与可操作错误，零写入，重试不产生重复委派/联测。
- 首次有效测试身份预览：数据库原本联测 0 条/1 条均保持原样，不新增记录；重复预览同样不变；不得重置/删除已有联测。
- 开发 Key 或撤销身份预览：即使能力查询可成功也必须角色/身份校验失败，零写入；错误原因明确。
- `--select --apply --dry-run`、`--select --dry-run --apply`、普通 `--apply --dry-run`：dry-run 均优先，不建立委派、不写联测/审计/灯位/清单/代次；正式 `--select --apply` 行为保持。
- 版本不存在/参数组合非法：dry-run 返回明确失败且零写入，不伪装成功。

## Success Criteria

- **SC-001**: `--select --dry-run` 在能力查询 401/403/5xx/超时/畸形、缺凭据、无效身份、角色不符与未知结果下均返回失败/unknown，不再出现 success/errors=[] 假成功。
- **SC-002**: dry-run 首次/重复及 `--apply --dry-run` 组合零业务副作用：委派/修订/联测/灯位/清单/写审计/代次/业务行前后完全一致。
- **SC-003**: 正式 `--select --apply`、正常联测与 123/115/116 既有语义保持；新增专项覆盖所有失败/边界/组合并校验数据库前后差异。

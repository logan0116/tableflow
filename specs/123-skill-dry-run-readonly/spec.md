# Feature Specification: 技能 dry-run 完全只读

**Feature Branch**: `123-skill-dry-run-readonly`

**Created**: 2026-12-21

**Status**: Draft

**Input**: 晚间 Review P0-02：`tf-test-plan --select --dry-run` 报告 success/writes=[]，实际写入测试责任委派并退②；需保证所有技能预览只读，正式换人仍按规则生效。

## User Scenarios & Testing

### User Story 1 - 测试选版预览不产生任何写入 (Priority: P1)

作为测试 Agent，我需要 `--select --dry-run`（以及 `--apply --dry-run`）只预检并报告，不改变委派、修订、灯位、清单或业务审计。

**Independent Test**: 在 T1 已完成②的版本上运行 `tf-test-plan --select --dry-run` 及组合 `--apply --dry-run`，对比委派表、修订号、六灯、清单、写审计与业务行。

**Acceptance Scenarios**:

1. **Given** T1 已建立测试责任并完成②，**When** T2 执行 `tf-test-plan --select --dry-run`，**Then** 返回预览报告且 `writes=[]`，委派/修订/②/③/清单/审计与执行前完全一致（`R-DRY-123-001`）
2. **Given** 同上，**When** 同时传入 `--apply --dry-run`，**Then** 仍保持只读，不写委派/灯位/清单/审计（`R-DRY-123-002`）
3. **Given** 同上，**When** T2 执行正式 `--select --apply`，**Then** 仍按既有换人规则写入新委派、②退回 todo 并保留清单/证据（`R-DRY-123-003`）
4. **Given** 其他技能 `--dry-run`/预览路径，**When** 触发报告输出，**Then** 只读不写业务行/审计，写入报告标记 skipped/不产生实际写入（`R-DRY-123-004`）

### User Story 2 - 预览报告与错误语义 (Priority: P1)

作为规则维护者，我需要预览报告明确表达将做什么、不会写什么，角色/责任预检失败时返回明确错误且零写入。

**Independent Test**: 对不同角色 Key、多测试 Agent 选版与无权限场景执行 dry-run，检查回执字段、错误码与数据不变。

**Acceptance Scenarios**:

1. **Given** 多测试 Agent 项目未选版，**When** 测试 Agent 执行 `--select --dry-run`，**Then** 预览可读且不写委派/修订（`R-DRY-123-005`）
2. **Given** 开发 Key 执行测试技能预览，**When** 服务端/技能返回角色错误，**Then** 不伪装 success、零写入、错误脱敏（`R-DRY-123-006`）
3. **Given** 预览目标版本不存在或状态不允许选版，**When** 执行 dry-run，**Then** 返回明确失败/检查项且不写业务数据（`R-DRY-123-007`）
4. **Given** 预览结束后回读，**When** 对比业务写入记录/审计，**Then** 不新增与预览动作关联的写入（`R-DRY-123-008`）

## Functional Requirements

- **FR-001**: `tf-test-plan --select` 分支在任何 HTTP 写调用前处理 `--dry-run`；`--apply --dry-run` 组合仍只读。
- **FR-002**: 预览分支只做必要只读校验/报告，不调用 POST test-agent、不写委派/修订/灯位/清单/审计。
- **FR-003**: 正式 `--select --apply` 保持既有职责与换人重审规则（写委派、②退回、保留清单/证据）。
- **FR-004**: 审计所有技能脚本的 `--dry-run` 路径，确保预览不产生真实写入；发现副作用则修复。
- **FR-005**: 预览报告明确 `mode=dry-run`、写入项为 skipped/计划值，不虚报成功写入。
- **FR-006**: 错误语义保持三态与脱敏，不把权限/状态校验失败包装为 success；失败零写入。
- **FR-007**: 补充自动化回归：选版 dry-run、apply+dry-run、正式换人、其他技能 dry-run 副作用检查。
- **FR-008**: 不改变正式业务接口、角色权限或 115/116 的选版与清单规则。

## Edge Cases

- `--dry-run` 与 `--apply` 同时传入时始终只读（优先 dry-run），不能在参数解析后误执行写。
- 多测试 Agent 无当前责任/已有责任、不同 Key 等边界下预览不得改变既有责任或修订号。
- 预览失败或异常不得留下半写委派、灯位重置或审计噪声。
- 旧契约项目/旧选版路径的 dry-run 行为保持兼容。

## Success Criteria

- **SC-001**: `tf-test-plan --select --dry-run` 与 `--apply --dry-run` 完全只读，委派/修订/六灯/清单/审计零变化。
- **SC-002**: 正式换人仍按既有规则生效；其他技能 dry-run 无副作用。
- **SC-003**: 相关回归测试与全量测试通过。

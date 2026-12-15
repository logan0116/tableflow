# Feature Specification: 六节点回退状态机

**Feature Branch**: `048-stage-rollback`
**Created**: 2026-12-01
**Status**: Accepted

## 背景与问题证据

现有契约 `version_stage_serial` 只规定「后一节点不得早于前一节点到达 done」，没有任何回退规则。开发验收（第 4 节点）不通过时，`tf-dev-check` 只能把第 4 灯置 `failed`，然后就没有下一步了：第 3 灯仍是 `done`，第 4 灯是 `failed`，工具没有合法路径把第 3 灯重新打开。

实际使用时，开发验收不通过意味着「代码还要改」，但版本表停在一个互相矛盾的状态上：开发说做完了、验收说没通过。人只能手工把第 3 灯改回 `todo`，而这会与串行规则冲突，也可能被 400 拒绝。

回退需要成为规则的一部分，而不是人工绕过：开发验收失败要能明确回到开发，改完再验。

## User Scenarios & Testing *(mandatory)*

### User Story 1 - 开发验收不通过时可回退到开发 (Priority: P1)

开发验收判定不通过时，第 4 灯置 `failed`，第 3 灯置 `doing`，系统给出「下一步执行 dev implement」的指令。

**Why this priority**: 不通过就意味着要改代码；没有回退路径，版本会卡死在「开发 done + 验收 failed」的矛盾态。

**Independent Test**: 把第 4 灯置 `failed`，读回版本行，确认第 3 灯为 `doing`、第 4 灯为 `failed`。

**Acceptance Scenarios**:

1. **Given** 版本处于第 4 节点且第 3 灯为 `done`，**When** 把第 4 灯置 `failed`，**Then** 第 3 灯同时被置为 `doing`，写入成功
2. **Given** 第 3 灯为 `doing`、第 4 灯为 `failed`，**When** 读取版本行，**Then** 两个状态并存，不被串行规则判为非法
3. **Given** 回退态下执行开发指令，**When** 开发完成，**Then** 第 3 灯置 `done`、第 4 灯置 `todo`

### User Story 2 - 回退后可以重新推进开发验收 (Priority: P1)

回退后的第 4 灯为 `todo`，可以再次推进开发验收；再次不通过仍可回退，形成可重复的闭环。

**Why this priority**: 一次回退不够；实际开发常常往返多次，状态机必须能重复走。

**Independent Test**: 连续两轮「推进第 4 节点失败 → 回退 → 重新推进」，每轮状态都符合预期。

**Acceptance Scenarios**:

1. **Given** 第 4 灯为 `todo`、第 3 灯为 `done`，**When** 再次推进第 4 节点，**Then** 允许执行，串行校验按首次推进处理
2. **Given** 第二轮仍不通过，**When** 再次置第 4 灯为 `failed`，**Then** 第 3 灯再次回到 `doing`，不报状态冲突
3. **Given** 第 4 灯已是 `done`，**When** 尝试把它改回 `failed`，**Then** 拒绝（已完成节点不回退，只有未完成才回退）

### Edge Cases

- 第 3 灯在回退过程中本身被判 `failed`：此时第 4 灯也应为 `failed`，两者都表示「本版开发未完成」，不构成回退冲突
- 回退发生在已 `released` 的版本上：拒绝，历史版本不回改
- 回退态跨天留存：状态机是持久的，不依赖单次调用顺序
- 由第 3 灯直接跳到第 5 灯的尝试：仍被串行规则拒绝，回退规则不放宽越级推进
- 修复版（无独立需求）同样适用回退，不因版本类型不同

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: 契约 MUST 新增回退状态机规则，与 `version_stage_serial` 并存，明确哪些组合是合法的回退态
- **FR-002**: 第 4 灯置 `failed` 时，系统 MUST 同步把第 3 灯置为 `doing`
- **FR-003**: 系统 MUST 接受「第 3 灯 `doing` + 第 4 灯 `failed`」这一组合，不因串行规则判为 400
- **FR-004**: 开发指令完成时，系统 MUST 把第 3 灯置 `done`、第 4 灯置 `todo`
- **FR-005**: 回退后重新推进第 4 节点时，串行校验 MUST 按首次推进处理，不残留失败记忆
- **FR-006**: 首次推进（无回退历史）的串行校验 MUST 保持不变
- **FR-007**: 已 `released` 版本的六节点 MUST 不回改
- **FR-008**: 技能侧 MUST 在报告里给出「下一步执行 dev implement」这类明确指令，而不是只写失败原因

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 开发验收失败的版本，能在两次调用内回到「第 3 灯 done、第 4 灯 todo」的可重试状态
- **SC-002**: 连续两轮失败再回退，状态始终符合预期，无 400
- **SC-003**: 已发布版本的节点写入仍被拒绝，回归测试通过

## Key Entities

- **版本行（ver）**：六节点四态字段与回退态规则
- **回退态**：第 3 灯 `doing` 与第 4 灯 `failed` 的合法组合

## DEP-15-BR 增补（v1.9.0）

- 开发验收失败回退只发生在出域前；封版完成（第四灯 done 且交付已生成）后禁止回退任何已完成灯，外部构建等待不触发回退。

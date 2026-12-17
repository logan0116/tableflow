# Feature Specification: 开发节点闸门覆盖依赖与缺陷

**Feature Branch**: `047-dev-stage-gate`
**Created**: 2026-11-25
**Status**: Draft

## 背景与问题证据

v1.0.1（DEP-08-BR）把「开发验收」的闸门从「只看规格」扩到「规格 + 依赖回归 + 缺陷清零」。但**开发节点（第 3）仍然只判 plan/tasks 回链与单测通过**，有独立需求时完全不看本版挂着的缺陷和变更单。

后果是台阶缺了一级：cnc_nexus v4.0.2 这种「有独立需求 + 挂着上版缺陷」的版本，开发节点能一路绿灯，直到开发验收才被拦。中间没人提醒「本版还欠着一条缺陷没开始修、一张变更单没合入」，问题被推到最后一刻才暴露。

开发节点的语义应当从「代码写完」变成「本版开发工作收口」——缺陷至少已进入修复，变更单至少已合入待验。

## User Scenarios & Testing *(mandatory)*

### User Story 1 - 缺陷未进入修复时开发不得收口 (Priority: P1)

本版挂着未 `closed` 的缺陷时，把「开发」置 `done` 会被拒绝，并指名是哪几条。

**Why this priority**: 「开发完成」却连缺陷都没开始修，这个绿灯会误导人以为本版可以进测试。

**Independent Test**: 版本挂一条 `open` 缺陷，推进三节点到「开发」置 done，返回 400 且错误里出现该缺陷编号。

**Acceptance Scenarios**:

1. **Given** 本版缺陷状态不是 `closed`（含 open/fixing/verifying），**When** 把「开发」置 `done`，**Then** 返回 400 并指出该缺陷编号与当前状态
2. **Given** 该缺陷改为 `fixing`，**When** 重新置「开发」为 `done`，**Then** 推进成功
3. **Given** 缺陷已是 `closed`，**When** 置「开发」为 `done`，**Then** 成功

### User Story 2 - 变更单未合入时开发不得收口 (Priority: P1)

本版挂着未 `passed` 的变更单时，把「开发」置 `done` 会被拒绝。

**Why this priority**: 变更单是「已验收规格被改动后的回归载体」，改动都没合入就宣布开发完成，等于把回归悬空。

**Independent Test**: 版本挂一张 `todo` 变更单，置「开发」done 返回 400 并指名变更单编号。

**Acceptance Scenarios**:

1. **Given** 本版变更单回归状态不是 `passed`（含 todo/doing/failed），**When** 把「开发」置 `done`，**Then** 返回 400 并指出该变更单
2. **Given** 变更单改为 `doing`（已合入待验），**When** 重新置「开发」为 `done`，**Then** 成功
3. **Given** 本版没有挂变更单，**When** 置「开发」为 `done`，**Then** 放行（空集为真）

### Edge Cases

- 变更单回归只有 `passed` 放行；`todo`/`doing`/`failed` 都拦（097 A8 收紧）
- 缺陷只有 `closed` 放行；`fixing`/`verifying` 不再允许③点绿（097 A8 收紧）
- 已 `released` 的版本不回改历史节点：校验只在「写入并到达 done」的那一刻生效
- 没有独立需求的修复版沿用既有 `_close_fix_version` 判定，不被本需求改变

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: 节点闸门引擎 MUST 支持「状态不落在给定集合内」这类判据（现有只支持「等于某值」）
- **FR-002**: 「开发」置 `done` 时，本版缺陷状态 MUST 全部为 `closed`
- **FR-003**: 「开发」置 `done` 时，本版变更单回归状态 MUST 全部为 `passed`
- **FR-004**: 本版没有缺陷或没有变更单时 MUST 放行（空集为真）
- **FR-005**: `tf-dev-implement` MUST 在推进前预检并在报告里列出未清项，MUST NOT 只等服务端 400
- **FR-006**: 契约 `board@4.yaml` 与 `board@5.yaml` MUST 同步更新 `version_stage_gate_consistency`
- **FR-007**: 校验 MUST 只在节点到达 `done` 的那一刻生效，MUST NOT 回改已 `released` 版本的历史节点
- **FR-008**: 修复版（无独立需求）的既有判定 MUST 保持不变，不引入第二套判据

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: cnc_nexus v4.0.2 那类「开发绿了但缺陷没开始修」的状态，现在推进「开发」直接 400
- **SC-002**: 两条新增单测覆盖缺陷与变更单各一条，全量测试保持通过
- **SC-003**: `tf-dev-implement` 报告里能看到「本版缺陷已进入修复 / 本版变更单已合入」两行检查

## DEP-15-BR 增补（v1.9.0）

- 第三灯要求缺陷全部 closed、变更单全部 passed；开发自验与构建输入随封版清单冻结到底，之后只能由新正式版本改写承诺。

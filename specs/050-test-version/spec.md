# Feature Specification: 测试版本发布

**Feature Branch**: `050-test-version`
**Created**: 2026-12-01
**Status**: Accepted

## 背景与问题证据

开发验收通过后，代码要以「测试版本」交付给测试环境；测试验收通过后再出正式版本。当前契约与看板都没有测试版本的位置：版本行只有一个版本号，`run` 行的行 id 是 `<版本号>--<用例号>`，测试阶段无法区分「验的是哪份构建物」。

版本号规则已经确定：测试版本 = 正式版本号加 `test` 后缀（如 `v1.1.0test`），且**不为测试版本单独建版本行**——一个版本行走完研发与测试全流程，测试版本只是这条行在某一阶段的构建物标识。

此外，技能侧把版本号格式写死为 `^v\d+\.\d+\.\d+$`（`skills/tf-dev-check/scripts/_tf_common.py` 等三份），带 `test` 后缀的版本号目前会被直接拒绝。

## User Scenarios & Testing *(mandatory)*

### User Story 1 - 节点4通过后记录测试版本号 (Priority: P1)

开发验收通过时，版本行记录本版的测试版本号（正式版本号加 `test`），后续测试阶段的证据都指向它。

**Why this priority**: 没有测试版本标识，测试阶段说不清验的是哪份构建物。

**Independent Test**: 推进开发验收至 done，读取版本行的测试版本号字段，值为 `vX.Y.Ztest`。

**Acceptance Scenarios**:

1. **Given** 本版版本号是 `v1.1.0`，**When** 开发验收推进到 done，**Then** 版本行的测试版本号被写成 `v1.1.0test`
2. **Given** 测试版本号已写入，**When** 再次读取版本行，**Then** 该值保持不变（幂等）
3. **Given** 版本行没有测试版本号，**When** 查看测试阶段的证据，**Then** 能明确指出「本版未记录测试版本」

### User Story 2 - 测试版本不单独建版本行 (Priority: P1)

测试版本只作为字段存在于本版版本行，不产生新的版本行；同一独立需求仍只在该版本出现一次。

**Why this priority**: 单独建行会与「同一独立需求在所有版本只出现一次」的规则冲突，也会让六节点重复走两遍。

**Independent Test**: 记录测试版本号后，版本总行数不变，该独立需求的挂载次数仍为 1。

**Acceptance Scenarios**:

1. **Given** 本版已有测试版本号，**When** 列出全部版本行，**Then** 不多出 `v1.1.0test` 这一行
2. **Given** 本版独立需求已挂载，**When** 生成测试版本，**Then** 该需求在全部版本中的出现次数仍为 1
3. **Given** 版本表新增测试版本号字段，**When** 读已有版本行，**Then** 字段为空而不是报错

### User Story 3 - 版本号校验接受 test 后缀 (Priority: P1)

技能侧接受 `vX.Y.Ztest` 形态的版本号，不再因格式写死而拒绝。

**Why this priority**: 这是测试版本能落地的前提，不改就寸步难行。

**Independent Test**: 以 `v1.1.0test` 作为版本号调用需要版本号的技能，能通过格式校验。

**Acceptance Scenarios**:

1. **Given** 版本号 `v1.1.0test`，**When** 调用技能做版本号校验，**Then** 通过
2. **Given** 版本号 `v1.1.0`，**When** 调用同一校验，**Then** 仍然通过（原形态不回归）
3. **Given** 版本号 `1.1.0`（缺 v），**When** 调用校验，**Then** 仍然拒绝

### Edge Cases

- 版本号本身已带 `test`：不再叠加后缀，按幂等处理
- 开发验收失败回退后重新通过：测试版本号以最终那次为准，不因中间失败而变
- 已发布版本回填测试版本号：拒绝，历史版本不回改
- 版本号含其他后缀（如 `-rc1`）：不在本需求范围，仍按原规则拒绝
- 修复版（无独立需求）：同样记录测试版本号，规则不因版本类型不同

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: 版本表 MUST 新增「测试版本号」字段，文本类型，可空
- **FR-002**: 开发验收推进到 done 时 MUST 写入测试版本号，值为 `<正式版本号>test`
- **FR-003**: 测试版本号 MUST NOT 产生独立的版本行
- **FR-004**: 同一独立需求在全部版本中的出现次数 MUST 保持为 1
- **FR-005**: 技能侧的版本号校验 MUST 接受 `vX.Y.Ztest`，并保留原 `vX.Y.Z` 的通过行为
- **FR-006**: 测试版本号写入 MUST 幂等，重复推进不改变既有值
- **FR-007**: 已 released 版本的测试版本号 MUST 不回改
- **FR-008**: 缺测试版本号时，报告 MUST 明确提示，而不是静默继续

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: v1.1.0 这类版本推进开发验收后，版本行能读到 `v1.1.0test`
- **SC-002**: 版本总行数不因测试版本增加
- **SC-003**: 带 `test` 后缀的版本号在三个技能里都能通过校验

## Key Entities

- **版本行（ver）**：新增「测试版本号」字段
- **测试版本**：一次测试阶段的构建物标识，不是独立版本实体

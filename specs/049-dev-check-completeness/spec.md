# Feature Specification: 开发验收改为 speckit 流程完备审查

**Feature Branch**: `049-dev-check-completeness`
**Created**: 2026-12-01
**Status**: Accepted

## 背景与问题证据

现有 `tf-dev-check` 的判据只有两条：每份规格的 `speckit-implement状态` 为 `done`，以及本版变更单全部回归通过、缺陷全部关闭（`skills/tf-dev-check/scripts/tf_dev_check.py:73-125`）。它不检查 speckit 流程本身——独立需求表里另外七个阶段字段（constitution、specify、clarify、analyze、checklist、plan、task）在节点 1 与节点 3 被写入后，再没有任何闸门读取它们。

结果是「流程完备」这一层完全悬空：一份规格可能 specify 停在 `todo`、plan 空着、tasks 全是未勾选项，只要 implement 被置 `done`，开发验收就放行。`specs/verify-v080.md` 记录的 S3 正是这个形态——空计划骨架被当成完成的设计。

开发验收的语义应当是「这套 speckit 交付物齐备、可交付」，而不是「实现字段是 done」。

## User Scenarios & Testing *(mandatory)*

### User Story 1 - 阶段状态不齐时开发验收不通过 (Priority: P1)

任一份规格的八个 speckit 阶段中，除 `na` 之外的任一阶段不是 `done` 时，推进开发验收返回 400，并指出是哪份规格、哪个阶段。

**Why this priority**: 这是「流程完备」的最小判据，缺它就等于没审。

**Independent Test**: 把某份规格的 `speckit-plan状态` 置回 `todo`，推进第 4 节点，返回 400 且错误里出现该规格编号与阶段名。

**Acceptance Scenarios**:

1. **Given** 规格的 `speckit-plan状态` 为 `todo`，**When** 推进开发验收，**Then** 返回 400 并指出该规格与「plan」阶段
2. **Given** 八个阶段全部为 `done`，**When** 推进开发验收，**Then** 阶段检查通过
3. **Given** 某阶段为 `na`（如未启用 constitution），**When** 推进开发验收，**Then** 该阶段被跳过而不是判失败

### User Story 2 - 产物文件不完整时开发验收不通过 (Priority: P1)

规格目录下 `spec.md`、`plan.md`、`tasks.md` 任一缺失或为空，或 `tasks.md` 仍有未勾选任务时，推进开发验收返回 400。

**Why this priority**: 阶段字段是自报的，产物文件是实证；两者都查才能拦住空骨架。

**Independent Test**: 清空某份规格的 `tasks.md`，推进第 4 节点，返回 400 并指出缺失项。

**Acceptance Scenarios**:

1. **Given** 规格目录下没有 `plan.md`，**When** 推进开发验收，**Then** 返回 400 并指出该文件缺失
2. **Given** `tasks.md` 里仍有 `- [ ]` 未勾选任务，**When** 推进开发验收，**Then** 返回 400 并给出未勾选条数
3. **Given** 三份文件都存在且任务全部勾选，**When** 推进开发验收，**Then** 产物检查通过

### User Story 3 - 不做单测复跑 (Priority: P1)

开发验收不执行任何测试命令；单测结果由开发节点采集并写入 `speckit-implement状态` 的证据。

**Why this priority**: 同一件事判两次会带来两个真相；用户已明确「完全不跑单测」。

**Independent Test**: 在单测必然失败的仓库状态下推进开发验收，若阶段与产物都齐备，仍应放行。

**Acceptance Scenarios**:

1. **Given** 阶段与产物检查全部通过，**When** 执行开发验收，**Then** 不调用任何测试命令
2. **Given** 开发节点已记录单测通过，**When** 执行开发验收，**Then** 直接采纳该结论，不重新验证

### Edge Cases

- 规格目录路径存在但文件为空：按缺失处理，空文件不算产物
- `tasks.md` 使用 `- [x]` 与 `- [ ]` 混排：只统计未勾选项，大小写与空格容错
- 一份规格的 `na` 阶段很多：只要非 `na` 阶段都是 `done` 即通过
- 开发验收再次执行（已是 `accepted`）：幂等跳过，不重复写
- 修复版（无独立需求）：沿用既有缺陷与变更单判定，不被本需求改变

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: 开发验收 MUST 读取每份规格的八个 speckit 阶段字段，不再只读 `implement`
- **FR-002**: 八个阶段中非 `na` 的值 MUST 全部为 `done`，其中 `implement` MUST NOT 为 `na`
- **FR-003**: 系统 MUST 检查规格目录下 `spec.md`、`plan.md`、`tasks.md` 存在且非空
- **FR-004**: `tasks.md` 中的未勾选任务数 MUST 为 0
- **FR-005**: 规格结构 MUST 满足 039 定义的下限（User Story、验收场景、FR、边界情况）
- **FR-006**: 本版变更单回归状态 MUST 全部为 `passed`，缺陷状态 MUST 全部为 `closed`（沿用现有）
- **FR-007**: 开发验收 MUST NOT 执行或复跑任何测试命令
- **FR-008**: 失败信息 MUST 逐项列出缺哪个阶段、缺哪个文件、缺几条勾选，而不是只给一个总判定

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 把某份规格的 plan 状态改回 `todo` 后，开发验收直接 400 并指名该阶段
- **SC-002**: `specs/verify-v080.md` 记录的 S3 形态（空计划骨架）不再能通过开发验收
- **SC-003**: 开发验收执行期间测试命令调用次数为 0

## Key Entities

- **独立规格需求（indep）**：八个 speckit 阶段状态字段
- **规格目录**：`specs/<dir>/` 下的 spec、plan、tasks 三份产物

## DEP-15-BR 增补（v1.9.0）

- 保留 speckit 流程完备审查，不代做 B 的测试；受管封版模式下增加最终构建回执、制品归档可读与摘要核对，预检不通过时第四灯不完成且不创建验收待办。
- 第四灯与唯一交付凭证、唯一主验收待办同事务产生；不再仅凭版本字符串过灯。

# Feature Specification: 版本表列序与计数显示

**Feature Branch**: `060-version-columns`
**Created**: 2026-12-02
**Status**: Accepted

## 背景与问题证据

v1.5.0 把版本表的缺陷拆成两列之后，新增bug 排在了表格最右侧（横向滚动区里），与 bug修复 隔了负责人、变更说明、测试版本号三列。两列讲的是同一件事的两面，隔开之后要看全必须横向拖动。

同一版里，本版发现数按「已完成/总数」的形式显示成 `0/0`。这个数字没有分子分母之分，全版本只有一行数据，`0/0` 让人以为存在一个数据集。它应该就是一个计数。

## User Scenarios & Testing *(mandatory)*

### User Story 1 - 新增bug紧跟bug修复 (Priority: P1)

版本表里新增bug列紧挨在bug修复列右侧，两列相邻可见。

**Why this priority**: 两列是同一件事的两面，隔开就看不出对比。

**Independent Test**: 打开版本表，读表头顺序，新增bug紧接在bug修复之后。

**Acceptance Scenarios**:

1. **Given** 版本表已渲染，**When** 读表头序列，**Then** 新增bug 紧跟在 bug修复 后面
2. **Given** 两列相邻，**When** 横向查看，**Then** 不需要滚动即可同时看到两列
3. **Given** 其他合并组，**When** 检查列序，**Then** 独立需求、依赖需求、测试的位置不受影响

### User Story 2 - 本版发现数显示为单个计数 (Priority: P1)

本版发现数显示成一个数字，没有斜杠与分母。

**Why this priority**: `0/0` 会让人误解为存在分子分母的数据集。

**Independent Test**: 打开版本表，读本版发现列的单元格文本，只有数字。

**Acceptance Scenarios**:

1. **Given** 某版本本版发现数为 0，**When** 查看该单元格，**Then** 显示 `0`
2. **Given** 某版本本版发现数为 2，**When** 查看该单元格，**Then** 显示 `2`
3. **Given** 独立需求、测试等本来就带比率的列，**When** 查看，**Then** 仍按已完成/总数显示

### Edge Cases

- 本版发现数缺失（字段未迁移）：单元格留空，不显示 `0/0`
- 两列都为空：仍按列序显示，不合并
- 其他项目的版本表没有这两列：列序不受影响

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: 新增bug列 MUST 排在 bug修复列之后
- **FR-002**: 两列之间 MUST NOT 插入其他字段
- **FR-003**: 本版发现列 MUST 显示单个数字
- **FR-004**: 其他合并列的比率显示 MUST 保持不变
- **FR-005**: 字段缺失时 MUST 留空，MUST NOT 用 `0/0` 兜底
- **FR-006**: 列序调整 MUST 通过字段顺序完成，MUST NOT 改动字段标识与既有数据

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 表头顺序中新增bug紧接bug修复
- **SC-002**: 本版发现单元格只有数字

## Key Entities

- **版本表**：合并组的列序与单元格形态
- **本版发现数**：单个计数

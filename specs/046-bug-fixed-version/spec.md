# Feature Specification: 缺陷解决版本号

**Feature Branch**: `046-bug-fixed-version`
**Created**: 2026-11-25
**Status**: Draft

## 背景与问题证据

缺陷表只有「发现版本号」，回答不了「这个 bug 在哪个版本修好的」。当前只能靠证据字段里的文字或翻 git tag 反查，跨版本追溯时尤其费劲：cnc_nexus v4.0.2 挂着 `BUG-4.0.1-01`，看板块只知道它来自 4.0.1，不知道解决在 4.0.2 还是更晚。

「发现」与「解决」是一对：一个管进哪个版本的 Bug 集合，一个管修在了哪一版。补齐后者，缺陷行的生命周期才闭合。

## User Scenarios & Testing *(mandatory)*

### User Story 1 - 在缺陷行记录解决版本号 (Priority: P1)

打开缺陷表能看到「解决版本号」列，关闭缺陷时填上修复所在版本。

**Why this priority**: 没有这个字段，缺陷的追溯只能靠人记；补上它才能回答「这版修了哪些」，也才能把缺陷与版本对应起来。

**Independent Test**: 在任意项目的缺陷表新增一行，填「解决版本号」为 `v1.0.1`，保存后回读一致。

**Acceptance Scenarios**:

1. **Given** 缺陷表已含该字段，**When** 打开缺陷表，**Then** 列顺序为「发现版本号 → 解决版本号 → 证据」
2. **Given** 一行缺陷，**When** 写入解决版本号 `v1.0.1`，**Then** 回读该字段等于 `v1.0.1`
3. **Given** 一行历史已关闭缺陷，**When** 未填解决版本号，**Then** 允许保存，字段为空

### User Story 2 - 存量项目与新建项目一致 (Priority: P1)

8 个已迁移项目的缺陷表都补齐该列，新建项目的模板也自带。

**Why this priority**: 只改 tableflow 一家，其余项目就永远缺一列——这正是前几次「只有 tableflow 配了」的复发原因。

**Independent Test**: 逐个读 8 个项目的缺陷表，都能取到该字段；用模板建的项目同样有。

**Acceptance Scenarios**:

1. **Given** 8 个已迁移项目，**When** 读各自缺陷表，**Then** 都包含「解决版本号」，且 order 紧随发现版本号
2. **Given** 建表模板，**When** 生成新项目结构，**Then** 缺陷表含该字段
3. **Given** 迁移脚本重复执行，**When** 字段已存在，**Then** 跳过，不重复插入

### Edge Cases

- 历史已关闭缺陷的解决版本号留空，不回填（无从考证，编造比留空更糟）
- 解决版本号是文本，不校验语义版本格式：项目可能用 `4.0.0_001` 这类非 semver 编号
- 缺陷未关闭时允许先填解决版本号（计划在哪个版本修），字段不参与任何闸门判定

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: 契约 MUST 在 `bug` 表声明 `bug.fixed_version`（名称「解决版本号」，类型 text）
- **FR-002**: 字段位置 MUST 紧随「发现版本号」，其后字段统一后移一位
- **FR-003**: 建表模板 MUST 生成该字段，使新建项目自带
- **FR-004**: 迁移脚本 MUST 幂等：字段已存在时跳过，重复执行不产生第二列
- **FR-005**: 8 个已迁移项目 MUST 全部补齐该字段
- **FR-006**: 该字段 MUST NOT 设为必填，也 MUST NOT 参与任何闸门或计算
- **FR-007**: 契约一致性测试 MUST 断言模板产物含该字段，防止新项目再漏

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 8 个项目的缺陷表字段数从 11 变为 12，且该列在「发现版本号」右侧
- **SC-002**: 新建项目（走模板）的缺陷表自带该列，无需二次迁移
- **SC-003**: 重复执行迁移脚本两次，第二次新增 0 个字段

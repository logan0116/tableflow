# Feature Specification: 缺陷单测结果字段

**Feature Branch**: `053-bug-unit-result`
**Created**: 2026-12-01
**Status**: Accepted

## 背景与问题证据

开发节点与开发验收的判据都写「关联的 bug 单测完成」，但缺陷表只有「证据」一个自由文本字段，没有专门记录单测结果的位置。写进「证据」会和截图、日志混在一起，无法机器判定「这条缺陷的单测到底过没过」。

缺陷修复也是代码改动，同样应当有单测支撑；没有独立字段，这条要求只能靠人工记忆。

## User Scenarios & Testing *(mandatory)*

### User Story 1 - 缺陷可以记录单测结果 (Priority: P1)

缺陷行有独立字段记录本次修复所附单测的执行结果，取值可被机器读取。

**Why this priority**: 没有结构化字段，「bug 单测全部通过」这句判据无法落地。

**Independent Test**: 给一条缺陷写入单测结果，回读得到该值。

**Acceptance Scenarios**:

1. **Given** 一条缺陷，**When** 写入单测结果 `pass`，**Then** 回读得到 `pass`
2. **Given** 从未填写单测结果，**When** 读取该字段，**Then** 得到空值而不是报错
3. **Given** 写入非法取值（如 `ok`），**When** 保存，**Then** 返回 400

### User Story 2 - 空值可被区分对待 (Priority: P1)

单测结果为空的缺陷与「单测未通过」的缺陷可区分；开发节点收口时能指出「哪几条缺陷还没跑单测」。

**Why this priority**: 空值和失败混在一起，判据就只能一刀切，无法提示具体缺什么。

**Independent Test**: 版本挂两条缺陷，一条单测 `pass`、一条为空，开发节点报告分别列出。

**Acceptance Scenarios**:

1. **Given** 缺陷单测结果为空，**When** 查看开发节点报告，**Then** 该缺陷被列为「未跑单测」
2. **Given** 缺陷单测结果为 `fail`，**When** 查看开发节点报告，**Then** 该缺陷被列为「单测未通过」
3. **Given** 全部缺陷单测 `pass`，**When** 查看开发节点报告，**Then** 不出现未跑/未通过的提示

### Edge Cases

- 不具可测性的缺陷（如文案错误）：允许填 `na` 并在剩余事项里写明理由
- 缺陷单测结果与「证据」并存：两者都要，字段记录结论、证据记录可核验材料
- 单测结果在缺陷关闭后修改：允许，但保留变更记录
- 历史缺陷没有该字段值：按空处理，不要求批量回填

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: 缺陷表 MUST 新增「单测结果」字段，enum 类型，取值 `pass`/`fail`/`na`/空
- **FR-002**: 非法取值 MUST 返回 400，零写入
- **FR-003**: 空值 MUST 与 `fail` 区分，前者表示未跑、后者表示未通过
- **FR-004**: 开发节点报告 MUST 列出单测为空或 `fail` 的缺陷
- **FR-005**: 单测结果为 `na` 时 MUST 要求填写理由，否则视为不合格
- **FR-006**: 字段变更 MUST 进业务变更记录，可倒查
- **FR-007**: 历史缺陷该字段为空 MUST NOT 阻断其它字段的编辑
- **FR-008**: 「证据」字段 MUST 保留，与新字段并存，不互相替代

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 缺陷行能读到单测结果，空值与失败可区分
- **SC-002**: 开发节点报告能点名「哪条缺陷没跑单测」
- **SC-003**: 填 `na` 但没写理由时无法保存

## Key Entities

- **缺陷（bug）**：新增「单测结果」enum 字段

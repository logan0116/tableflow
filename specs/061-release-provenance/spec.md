# Feature Specification: 发布链可复现

**Feature Branch**: `061-release-provenance`
**Created**: 2026-12-02
**Status**: Accepted

## 背景与问题证据

v1.4.0 起版本表把缺陷拆成「新增bug」与「bug修复」两列，新增bug 组只有两个字段。`frontend/src/version-grouping.ts` 的合并列循环仍按三列解构 `definition.fields`，读到第三个元素时得到 undefined，取 `statusDef.suffix` 抛 `TypeError`，整页白屏。

修复只存在于工作树，从未提交。v1.4.0、v1.5.0、v1.5.1 三个 tag 的源码树都含该缺陷，155 上运行的镜像是部署时用未提交工作树构建的。由此产生两个后果：按任何 tag 重建都会白屏；线上产物找不到对应的提交。

## User Scenarios & Testing *(mandatory)*

### User Story 1 - 修复进主干，tag 可重建 (Priority: P1)

白屏修复提交到主干，任何人从 tag 检出源码重新构建都能得到可用产物。

**Why this priority**: 发布的前提是产物可由一个提交重建，否则发布记录失去意义。

**Independent Test**: 从 tag 检出源码，构建前端，打开版本表，两列正常显示且无控制台报错。

**Acceptance Scenarios**:

1. **Given** 修复已提交，**When** 查看工作树状态，**Then** 没有未提交的改动
2. **Given** 从 v1.5.2 tag 检出源码，**When** 查看分组逻辑，**Then** 按定义长度解析而不是按固定列数解构
3. **Given** 分组单测运行，**When** 传入两列组，**Then** 测试通过；退回旧写法时同一测试失败

### User Story 2 - 部署可追溯 (Priority: P1)

每次部署都能说清用的是哪个提交，工作树不干净时不允许部署。

**Why this priority**: 线上产物无提交锚点是这次事故的直接原因。

**Independent Test**: 制造一处未提交改动后执行部署，脚本拒绝；清干净后部署，健康接口返回的提交号等于 tag 指向的提交。

**Acceptance Scenarios**:

1. **Given** 工作树有未提交改动，**When** 执行部署脚本，**Then** 脚本拒绝并说明原因
2. **Given** 工作树干净，**When** 完成部署，**Then** 健康接口返回构建时的提交号
3. **Given** 部署完成，**When** 比对健康接口的提交号与 tag 指向的提交，**Then** 两者相同

### User Story 3 - 版本号与 tag 一致 (Priority: P2)

制品自报的版本号与 tag 一致，不再出现 tag 到 1.5.1 而制品报 1.0.2 的情况。

**Why this priority**: 制品无法自证版本时，回滚与排障只能靠记忆。

**Independent Test**: 读三处版本号声明，与 tag 比对。

**Acceptance Scenarios**:

1. **Given** 发布 v1.5.2，**When** 读三处版本号声明，**Then** 三处都是 1.5.2
2. **Given** 发布完成，**When** 读健康接口返回的版本号，**Then** 与 tag 一致

### Edge Cases

- 工作树只有未跟踪的构建产物（`frontend/dist`）时，按干净处理，不阻断部署
- 没有 git 环境时，部署脚本明确报错，不使用默认版本号静默继续
- 复用已有镜像、不重新构建时，提交号校验仍然成立
- 分组逻辑遇到字段缺失时退回普通列，不合并也不报错

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: 分组逻辑 MUST 按定义中的字段数量解析，MUST NOT 按固定列数解构
- **FR-002**: 分组逻辑 MUST 有自动化单测，覆盖两列组与三列组
- **FR-003**: 修复 MUST 提交到主干，MUST NOT 以未提交工作树状态部署
- **FR-004**: 部署脚本 MUST 在 git 工作树不干净时拒绝执行，并说明哪些文件未提交
- **FR-005**: 构建 MUST 注入 git 提交号，健康接口 MUST 返回该值
- **FR-006**: 部署完成后 MUST 校验健康接口的提交号与 tag 指向的提交一致
- **FR-007**: 三处版本号声明 MUST 一致，且与 tag 一致
- **FR-008**: 打 tag 前 MUST 通过后端全量测试与前端测试

## Success Criteria *(mandatory)*

- 从 v1.5.2 tag 重建的产物能正常打开版本表，两列显示正常，控制台无报错
- 健康接口返回的提交号与 tag 指向的提交相同
- 工作树有未提交改动时，部署脚本拒绝执行
- 三处版本号声明与 tag 均为 1.5.2

## DEP-15-BR 增补（v1.9.0）

- 最终构建与签名回执在封版前提交并进清单；发布只能通过交付发布入口提升与封版摘要一致的同一制品，归档字节或请求摘要不一致即拒绝。
- 发布前复核六节点全部完成且本版发现数为 0；二次签名/重新打包须由新的正式版本重新走六灯与验收，封存原件不可换包。

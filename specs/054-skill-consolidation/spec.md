# Feature Specification: 技能合并为单一包

**Feature Branch**: `054-skill-consolidation`
**Created**: 2026-12-01
**Status**: Accepted

## 背景与问题证据

仓库里有10个技能目录，其中9个带脚本的目录各自带一份完全相同的 `_tf_common.py`（md5 一致，每份28.5KB），9份副本共 256KB 纯冗余。整个 `skills/` 目录 1.8M，其中约 1.2M 是 `__pycache__`（占67%）。

同事装技能要逐个装10个目录，且缓存文件一起搬运。装机成本高、升级要重复十次，是当前最直接的抱怨点。

技能之间共享同一份客户端与校验逻辑，本来就该是一个包里的一个模块。

## User Scenarios & Testing *(mandatory)*

### User Story 1 - 一条安装即得到全部命令 (Priority: P1)

把技能包放进技能目录一次，九个业务命令都能用；不需要逐个复制目录。

**Why this priority**: 这是需求的核心动机，装10次是当前最直接的摩擦。

**Independent Test**: 只有一个 `tableflow/` 目录时，逐个执行九个脚本的帮助命令，全部可用。

**Acceptance Scenarios**:

1. **Given** 技能目录下只有 `tableflow/`，**When** 运行开发计划脚本的帮助，**Then** 正常输出用法
2. **Given** 同一目录，**When** 运行测试设计脚本的帮助，**Then** 正常输出用法
3. **Given** 同一目录，**When** 运行需求登记脚本的帮助，**Then** 正常输出用法

### User Story 2 - 共享代码只存一份 (Priority: P1)

九个脚本共用同一份客户端模块，包里只有一份 `_tf_common.py`。

**Why this priority**: 九份副本不仅占体积，还让同一处修改要做九次，容易漂移。

**Independent Test**: 统计包内 `_tf_common.py` 的数量，结果为1。

**Acceptance Scenarios**:

1. **Given** 合并后的包，**When** 查找 `_tf_common.py`，**Then** 只有一份
2. **Given** 九个脚本，**When** 各自导入公共模块，**Then** 都成功
3. **Given** 公共模块的一处行为，**When** 任一脚本调用，**Then** 结果一致

### User Story 3 - 触发词与命令行为不变 (Priority: P1)

用户仍用原来的词发起：`tf-dev-plan`、`tf-dev-check`、`tf-test-implement`、`tf-register` 等；脚本参数与输出保持一致。

**Why this priority**: 合并不能改变使用方式，否则同事要重新学。

**Independent Test**: 用原有词发起一次只读命令，输出与合并前逐字段一致。

**Acceptance Scenarios**:

1. **Given** 合并后的包，**When** 用 `tf-dev-plan --dry-run` 发起，**Then** 行为与合并前一致
2. **Given** 合并后的包，**When** 用 `tf-test-check --dry-run` 发起，**Then** 行为与合并前一致
3. **Given** 合并后的包，**When** 用 `tf-register --dry-run` 发起，**Then** 行为与合并前一致

### Edge Cases

- 缓存放进包里：安装体积会回到1.8M，必须在打包与入库两侧排除
- 脚本用 `__file__` 推导仓库根：目录层级变化后仍要能定位到仓库根
- 旧技能目录残留在技能目录里：允许并存，但两者同名命令会冲突，需在文档里说明只装新包
- 合并后描述变短：`/` 菜单里不再逐个列出九个名字，触发依赖描述里的关键词

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: 九个业务技能 MUST 合并到一个 `tableflow/` 包内
- **FR-002**: 包内 `_tf_common.py` MUST 只有一份
- **FR-003**: 九个脚本 MUST 保持原有文件名与命令行参数
- **FR-004**: 脚本 MUST 能从新目录层级正确定位仓库根
- **FR-005**: 包的描述 MUST 保留原九个技能的关键触发词
- **FR-006**: 包的技能说明 MUST 采用索引加分册，主文件只放索引与通用约定
- **FR-007**: 包内 MUST NOT 包含 `__pycache__` 等缓存
- **FR-008**: 原九个技能目录 MUST 在本需求完成后移除，避免两套并存

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `_tf_common.py` 数量从9降到1
- **SC-002**: 安装体积从1.8M降到400K以内（排除缓存）
- **SC-003**: 九个脚本的 `--help` 与只读命令行为不变

## Key Entities

- **技能包（tableflow）**：唯一的安装单元
- **分册（references/）**：每个业务的详细说明
- **公共模块（_tf_common.py）**：唯一一份

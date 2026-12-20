# Feature Specification: 迁移绑定与写入代次保护

**Feature Branch**: `122-migration-binding-epoch-guard`

**Created**: 2026-12-21

**Status**: Draft

**Input**: 晚间 Review P0-01：board@7→board@8 迁移后重复初始化清空 migration_id、重置 write_epoch，导致二次回退覆盖迁移后新业务数据；需保护同契约重复初始化、回退身份核对和迁移后写入历史。

## User Scenarios & Testing

### User Story 1 - 同契约重复初始化不改写迁移身份与代次 (Priority: P1)

作为项目维护者，我需要已绑定 `board@8/protocol@5` 的项目重复执行身份初始化时只复用名册/Key 与绑定，不能清空迁移号或重置写入代次。

**Independent Test**: 构造旧契约项目迁移到 board@8 并产生新写入，重复调用 `identity/init`，核对 project_contracts 的 contract、migration_id、write_epoch 与数据。

**Acceptance Scenarios**:

1. **Given** 项目已迁移到 `board@8/protocol@5` 且 `migration_id` 非空、`write_epoch>0`，**When** 重复执行 `POST /api/admin/projects/{p}/identity/init`，**Then** 绑定仍为同契约，`migration_id` 与 `write_epoch` 保持原值（`R-MIG-122-001`）
2. **Given** 重复初始化包含同名册/已有 Agent，**When** 执行初始化，**Then** 复用既有 Agent 与有效 Key，不重复创建、不意外换发、不修改业务数据（`R-MIG-122-002`）
3. **Given** 未迁移/显式旧契约项目，**When** 调用 `identity/init`，**Then** 仍按既有规则拒绝且不改绑/不写账本（`R-MIG-122-003`）
4. **Given** 全新项目首次初始化，**When** 建立绑定，**Then** 写入初始绑定 `migration_id=NULL`、`write_epoch=0`（`R-MIG-122-004`）

### User Story 2 - 回退校验迁移身份与业务写入历史 (Priority: P1)

作为项目维护者，我需要回退只允许匹配原迁移且无新业务写入的状态，拒绝时所有迁移后数据完整保留。

**Independent Test**: 对迁移后写入/重复初始化/连续迁移回退场景执行 `project_migration.rollback_migration` 与 API，核对拒绝原因、契约绑定、代次与数据。

**Acceptance Scenarios**:

1. **Given** 项目迁移后有任意有效业务写入（write_epoch 已递增），**When** 执行回退，**Then** 返回 `migration_new_writes` 拒绝；即使随后重复初始化，二次回退仍拒绝（`R-MIG-122-005`）
2. **Given** 回退请求的 migration_id 与当前绑定记录的迁移身份不匹配，**When** 执行回退，**Then** 拒绝回退并保留当前绑定与数据（`R-MIG-122-006`）
3. **Given** 迁移后无新写入，**When** 执行回退，**Then** 按既有规则回退契约并保留迁移账本/历史；来源绑定与历史写入代次不被错误清空/覆盖（`R-MIG-122-007`）
4. **Given** 连续迁移/回退组合，**When** 检查账本与绑定，**Then** 每次迁移身份、来源、写入代次可追溯，不丢失历史记录（`R-MIG-122-008`）

## Functional Requirements

- **FR-001**: `bind_identity_project`（或等价绑定逻辑）对已存在且契约相同的项目保持 `contract_revision/contract_digest/bound_at/migration_id/write_epoch` 不变；只补齐缺失绑定。
- **FR-002**: `identity.init` 重复初始化只复用名册/Key，不修改项目绑定元数据与历史代次，不覆盖业务行。
- **FR-003**: 回退入口依据当前 `migration_id`（和目标/来源契约）核对迁移身份，不匹配拒绝且零写入。
- **FR-004**: 迁移后写代次递增逻辑保持有效；任意有效业务写入后回退必须返回 `migration_new_writes`，拒绝后迁移后数据/绑定/账本完整保留。
- **FR-005**: 无新写入回退保留迁移账本与来源/历史写入代次信息，连续迁移与回退不丢失绑定来源历史。
- **FR-006**: 迁移/重复初始化/回退失败路径事务一致，不产生半迁移或半回退状态，不泄露凭据。
- **FR-007**: 补充回归测试覆盖重复初始化、迁移后写入+重初始化+二次回退、迁移身份不匹配、连续迁移/回退、旧契约与全新项目兼容。
- **FR-008**: 不改动现有迁移状态映射、回退还原旧 schema/旧值的行为与其他业务口径。

## Edge Cases

- 迁移后写入发生在不同表/字段或通过合法技能/API 写入：回退一律拒绝，不能因重复初始化导致代次归零。
- 重复初始化传入同名不同角色、或已有吊销 Key 时按既有名册/凭据规则处理，不能借机重置迁移元数据。
- 回退被拒绝后再次查询数据与绑定必须与拒绝前一致；不得产生部分回退或半删账本。
- 旧契约项目无 project_contracts 行、或连续迁移来源为旧契约/新契约时分别按兼容规则处理。

## Success Criteria

- **SC-001**: 迁移后重复初始化不清空 migration_id/不重置 write_epoch，二次回退仍拒绝且新数据完整。
- **SC-002**: 迁移身份不匹配、写后回退、连续迁移/回退回归测试通过。
- **SC-003**: 全量后端/迁移测试通过，旧契约与全新项目行为不回归。

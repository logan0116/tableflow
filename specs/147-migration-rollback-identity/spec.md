# Feature Specification: 连续迁移回退保留前次迁移身份

**Feature Branch**: `147-migration-rollback-identity`

**Created**: 2026-12-21

**Status**: Draft

**Input**: 2026-12-21 Review P1-09：连续迁移后回退丢失前一次迁移身份。执行 board@5→board@7→board@8 连续迁移（每次预检、备份，期间无业务写入），从 8 回退到 7 后原 7 的 migration_id 丢失，继续从 7 回退到 5 报 migration_identity_mismatch。回退应原样恢复来源绑定的完整迁移身份、写入代次及必要历史元数据。

## User Scenarios & Testing

### User Story 1 - 连续迁移可逐级回退并原样恢复前一绑定身份 (Priority: P0)

作为项目负责人与规则维护者，我需要在无新业务写入的情况下，连续迁移 board@5→board@7→board@8 后可以从 8 回退到 7、再从 7 回退到 5，每一步恢复来源绑定的完整迁移身份（contract、contract_revision、contract_digest、bound_at、migration_id、write_epoch 及必要历史元数据），同时保留全部迁移记录。

**Independent Test**: 用真实迁移流程在临时库执行 5→7→8（每步预检+备份，无业务写入），逐级回退 8→7→5，核对每步契约绑定字段、迁移记录状态、业务行/字段、旧契约读取与历史元数据；同时验证错配/新写入场景严格拒绝。

**Acceptance Scenarios**:

1. **Given** 项目 board@5/protocol@2 依次显式迁移到 board@7/protocol@4 再到 board@8/protocol@5，两次迁移均预检/备份且期间无业务写入，**When** 执行 board@8 迁移回退，**Then** 回退成功并原样恢复来源绑定：contract=board@7/protocol@4、contract_revision/contract_digest/bound_at、migration_id=前一次迁移 ID、write_epoch=前次值，迁移 8 记录标记 rolled_back 且保留历史，迁移 7 记录仍为 applied/可继续回退（`R-MIG-147-001`）
2. **Given** 已回退到 board@7 且身份已恢复为前次迁移 ID，**When** 继续执行 board@7→board@5 回退，**Then** 回退成功并原样恢复 board@5/protocol@2 原始绑定/迁移身份/写入代次/历史元数据，真实 5→7→8→7→5 链路全部通过且旧契约数据/字段可正常读取（`R-MIG-147-002`）
3. **Given** 任一迁移后发生新业务写入（write_epoch 变化）或请求迁移 ID/当前绑定身份不匹配，**When** 尝试回退，**Then** 严格拒绝且零写入，当前契约、绑定身份、代次、业务数据与全部迁移记录保持不变；重复初始化/身份恢复不得清空或重置 migration_id、write_epoch 或历史迁移记录（`R-MIG-147-003`）

### User Story 2 - 迁移来源元数据持久保存、事务与兼容 (Priority: P0)

作为维护者，我需要迁移开始时持久保存来源绑定的完整身份/代次/历史元数据，回退事务原子恢复，所有迁移账本记录只追加不改写，旧契约兼容与既有迁移回归保持。

**Independent Test**: 检查每次迁移预检/应用写入的迁移账本来源快照字段；对连续迁移、回退、错配、新写入、重复回退/重复初始化和旧契约项目做回归；核对契约绑定、migrate 账本、业务字段与旧契约读写。

**Acceptance Scenarios**:

1. **Given** 发起一次迁移，**When** begin/preflight/apply 持久化迁移记录，**Then** 记录包含完整来源绑定快照（from_contract、来源 contract_revision、contract_digest、bound_at、来源 migration_id、来源 write_epoch 及必要历史元数据），以便 rollback 原样恢复而不是把 migration_id/epoch 清零；连续迁移每条记录各自保存其直接来源身份（7 的来源是 5，8 的来源是 7）（`R-MIG-147-004`）
2. **Given** 迁移回退被拒绝或执行中出现错误，**When** 回退失败，**Then** 事务回滚零写入：契约绑定、迁移记录状态、字段/业务行、write_epoch 与审计保持原样（除脱敏失败审计）；只有成功回退才把目标迁移记录标为 rolled_back 并恢复来源绑定，旧迁移记录保留可追溯（`R-MIG-147-005`）
3. **Given** 已有 107/115/122 迁移与旧契约兼容场景、重复初始化/中断恢复及跨契约读取，**When** 运行回归与新增真实链路测试，**Then** 旧契约数据/字段兼容、单次迁移回退与有写入后拒绝回退仍正确，重复初始化不清空迁移身份/代次/账本，不出现越界清理或历史丢失（`R-MIG-147-006`）

## Functional Requirements

- **FR-001**: 迁移记录（preflight/apply 账本）必须保存完整来源绑定身份与元数据：来源契约、contract_revision、contract_digest、bound_at、来源 migration_id、来源 write_epoch 及实现所需的历史绑定元数据；不得只保存 from_contract 而在回退时把 migration_id 置空、write_epoch 归零或丢历史。
- **FR-002**: 连续迁移的每条迁移记录必须绑定其直接来源快照：5→7 记录来源 5 身份，7→8 记录来源 7 身份（含 7 的 migration_id/epoch）；回退 8 恢复 7 身份后，回退 7 必须以恢复后的 7 身份校验通过并恢复 5 身份，完整支持 5→7→8→7→5。
- **FR-003**: 回退必须保留全部历史迁移记录（不删除、不覆盖其他迁移行），只把被回退迁移状态置为 rolled_back 并记录 rolled_back_at；来源/目标契约、字段迁移与旧契约数据按既有迁移回滚逻辑完整恢复。
- **FR-004**: 严格保留写后拒绝回退与身份校验：当前绑定 migration_id 必须与请求迁移一致（错配返回 migration_identity_mismatch），迁移后发生新业务写入导致 write_epoch 变化时拒绝回退；任一拒绝/失败整事务零写入；重复回退已回退记录拒绝。
- **FR-005**: 重复 identity/init、项目初始化或中断恢复不得清空/重置 migration_id、write_epoch、迁移账本或绑定元数据；显式迁移流程、备份/冻结窗口、旧契约兼容读取与 107/115/122 既有语义保持。
- **FR-006**: 新增回归覆盖真实 5→7→8→7→5 无写入链路、每级来源绑定字段精确恢复、写后拒绝、身份错配、缺失/重复回退、迁移记录历史保留、重复初始化保留身份及旧契约读取；不得通过手工改库或删除校验实现。

## Edge Cases

- 连续迁移之间无业务写入且 write_epoch 均为 0：回退 8 后必须恢复 7 的 migration_id 与 epoch，才能继续通过 7 的身份校验并回退到 5。
- 来源绑定字段（revision/digest/bound_at）在连续迁移中可能不同：每级必须保存并恢复其直接来源的原始值，不以空值/默认值覆盖。
- 迁移后发生任意业务写入（write_epoch 增加）：8 回退、7 回退均应拒绝且不改变当前绑定/数据/账本；即使另一个层级身份正确也不能绕过当前 epoch 检查。
- 身份错配（当前 migration_id 与请求迁移不一致）或回退目标缺失/已 rolled_back：明确拒绝零写入，保留原因码与审计。
- 迁移记录历史：全部保留（applied/rolled_back 状态可读），不得级联删除先前迁移行；重复初始化/中断恢复不清空 migration_id/write_epoch。
- 旧契约 board@5/7 读取兼容与字段回退：5→7→8→7→5 每步后旧字段/旧契约读取与业务行语义完整，不残留下一契约新字段或破坏旧行。

## Success Criteria

- **SC-001**: 真实 5→7→8→7→5 在无新业务写入时逐级回退成功，每级契约绑定、migration_id、write_epoch、revision/digest/bound_at 与历史元数据原样恢复，全部迁移记录保留。
- **SC-002**: 新业务写入后、身份错配、缺失/重复回退均严格拒绝零写入；重复初始化不清空/重置迁移身份与代次。
- **SC-003**: 107/115/122 既有迁移/回退/旧契约兼容与 143 初始化保护回归通过，新增专项覆盖真实链路与所有拒绝边界。

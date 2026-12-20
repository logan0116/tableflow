# Feature Specification: board@6 兼容与 board@6→board@7 迁移回归

**Feature Branch**: `107-board7-compat-migration-tests`

**Created**: 2026-12-20

**Status**: Draft

**Input**: 规则一致性审计缺口③：补 board@6 兼容与 board@6→board@7 迁移测试。

## User Scenarios & Testing

### User Story 1 - board@6/protocol@3 旧项目保持兼容 (Priority: P1)

作为已有 board@6 项目的维护者，我需要确认升级 board@7/protocol@4 后旧项目仍按原契约受管，不被错误降级或拒绝。

**Independent Test**: 构造绑定 board@6/protocol@3 的项目，通过 capabilities、受管写与发布命令验证既有行为。

**Acceptance Scenarios**:

1. **Given** 项目显式绑定 `board@6/protocol@3`，**When** 读取 capabilities，**Then** 返回 `board@6`、`protocol@3`、`managed=true` 和原有可用动作
2. **Given** board@6 项目和绑定项目的有效 API Key，**When** 执行需要的受管写，**Then** 写入成功且写审计记录主体和动作
3. **Given** board@6 项目且使用旧 X-Agent-Id 或跨项目 Key，**When** 写入受管对象，**Then** 返回拒绝且业务数据不变
4. **Given** board@6 项目，**When** 通过通用写直接修改发布状态为 released，**Then** 仍按新契约拒绝

### User Story 2 - board@6→board@7 显式迁移与回退限制 (Priority: P1)

作为项目管理员，我需要把 board@6 项目安全迁移到 board@7/protocol@4，并在冻结窗口、回退限制和账本中留下可回读证据。

**Independent Test**: 对临时 SQLite 项目执行迁移预检、冻结、应用与回退测试，检查绑定、写代次和 capability 返回。

**Acceptance Scenarios**:

1. **Given** 项目绑定 `board@6/protocol@3`，**When** 执行迁移预检与应用，**Then** 项目改绑为 `board@7/protocol@4`，capabilities 返回新契约，迁移账本记录来源与目标
2. **Given** 项目已开始迁移冻结，**When** 尝试业务写入或管理配置写入，**Then** 返回 `migration_frozen` 且业务数据不变
3. **Given** 迁移刚应用且没有新写入，**When** 执行回退，**Then** 项目恢复为 `board@6/protocol@3`，保留迁移账本
4. **Given** 迁移后有合法新写入，**When** 尝试回退，**Then** 返回 `migration_new_writes` 并保持 board@7 绑定

## Functional Requirements

- **FR-001**: 提供 board@6/protocol@3 项目的兼容回归测试，覆盖 capabilities、受管写、旧身份拒绝与通用写发布状态限制。
- **FR-002**: 提供 board@6/protocol@3 → board@7/protocol@4 的迁移预检、冻结、应用测试，验证来源/目标账本和 capabilities 返回。
- **FR-003**: 覆盖迁移后无新写入可回退到 board@6，以及有新写入时拒绝回退并返回 `migration_new_writes`。
- **FR-004**: 测试使用临时 SQLite 和本机环境，不连接协调端、被测端或生产库。
- **FR-005**: 迁移测试须验证冻结窗口同时阻断受管写和管理配置写，且业务数据零变化。
- **FR-006**: 若回归测试发现实现缺口，应在同一需求范围内补齐实现并更新对应规则/证据；完成后更新审计矩阵并运行相关测试。

## Edge Cases

- 项目已绑定 board@7 时重复迁移应拒绝并返回明确错误，不产生第二条账本或部分写入。
- 迁移回退时若原项目没有显式绑定行（旧 board@5 项目）与有显式 board@6 绑定行的回退结果不同，测试分别覆盖。
- 迁移应用后发生新写入再回退，必须拒绝且保留迁移账本和当前 board@7 绑定。
- capabilities 对未知契约或已冻结项目的响应不能被误判为受管成功。

## Success Criteria

- **SC-001**: board@6/protocol@3 兼容场景的回归测试全部通过。
- **SC-002**: board@6→board@7 迁移、冻结、回退与拒绝回退场景的回归测试全部通过。
- **SC-003**: 相关测试与规则/契约校验通过，审计矩阵中对应缺口状态更新。

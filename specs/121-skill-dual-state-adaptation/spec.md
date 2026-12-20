# Feature Specification: 技能脚本双状态与新契约自适应更新

**Feature Branch**: `121-skill-dual-state-adaptation`

**Created**: 2026-12-20

**Status**: Draft

**Input**: 120-AR 收口 review 发现：技能脚本仍硬编码旧契约字段（验收状态/回归状态/bug 状态=closed）与旧状态值；需要按项目契约/表字段自适应旧契约与 board@8 双状态项目，并补 board@8 技能端到端回归。

## User Scenarios & Testing

### User Story 1 - 开发/测试/生命周期/登记技能按契约自适应字段与状态 (Priority: P1)

作为使用新身份模型项目的开发/测试 Agent，我需要现有技能脚本在 board@8 双状态项目上正确读写开发状态/测试状态，不因旧字段缺失报错或越权写测试状态，同时旧契约项目保持原有行为。

**Independent Test**: 分别以 board@8 双状态项目和旧 board@7 项目运行 tf-dev-plan/tf-dev-implement/tf-dev-check/tf-lifecycle/tf-register 的技能函数或脚本，核对字段选择、状态值、角色边界与写入结果。

**Acceptance Scenarios**:

1. **Given** board@8 项目存在 `开发状态`/`测试状态` 字段，**When** 运行 `tf-dev-plan`、`tf-dev-implement`、`tf-dev-check`，**Then** 技能按新字段读写开发状态（`done`/`dropped` 等），不要求旧 `验收状态`/`回归状态`，旧 board@7 项目仍按旧字段与旧值工作（`R-SKILL-121-001`）
2. **Given** board@8 bug 双状态行，**When** 开发 Agent 执行 `tf-dev-implement` 收口，**Then** 仅写开发状态完成/解决版本号等开发字段，不写测试状态 `passed/closed`；旧契约 bug 仍按旧收口路径兼容（`R-SKILL-121-002`）
3. **Given** board@8 项目运行 `tf-dev-check`，**When** 检查开发验收条件，**Then** 按对象开发状态判据通过/拒绝且不要求测试状态闭环；旧契约项目继续校验旧状态（`R-SKILL-121-003`）
4. **Given** board@8 独立需求运行 `tf-lifecycle` 的 unlink/drop/split/cleanup，**When** 技能读取/写入状态，**Then** 使用开发状态与双状态识别，不访问旧字段，保留清单/证据/顺延记录且活动版本正确退②（`R-SKILL-121-004`）
5. **Given** board@8 项目运行 `tf-register` 登记需求/变更/缺陷，**When** 技能读取来源状态与写入新行，**Then** 按双状态字段与枚举初始化/校验，不写旧字段或越权测试状态，旧契约项目保持兼容（`R-SKILL-121-005`）

### User Story 2 - board@8 技能端到端回归与旧契约兼容 (Priority: P1)

作为维护者，我需要新增 board@8 双状态项目的技能端到端测试与静态门禁，确保技能更新可复验且不回归旧契约项目。

**Independent Test**: 在临时 SQLite + 环回服务上以 board@8 双状态夹具运行技能子进程（至少覆盖开发/生命周期/登记/检查链路与关键字段读写），同时运行旧契约技能回归和全量测试/静态检查。

**Acceptance Scenarios**:

1. **Given** board@8 双状态临时项目和开发/测试 Key，**When** 运行 `tf-dev-implement`/`tf-dev-check` 等技能链路，**Then** 成功读写双状态字段、不触碰旧字段、不越权写测试状态，结果可回读（`R-SKILL-121-006`）
2. **Given** board@8 项目已建立测试责任与清单，**When** 运行 `tf-lifecycle` 技能脚本执行 unlink/drop，**Then** 通过技能入口完成并保留用例清单/证据/顺延记录，活动版本按规则退②（`R-SKILL-121-007`）
3. **Given** 技能脚本与旧契约项目夹具，**When** 运行旧技能回归测试，**Then** board@7 旧字段/旧状态值行为保持通过，无因新契约适配回归（`R-SKILL-121-008`）
4. **Given** 仓库静态检查，**When** 运行 `check_skill_fields.py --strict` 与全量后端测试，**Then** 技能旧的硬编码字段不再造成错误选择/静默失败，检查与测试全部通过（`R-SKILL-121-009`）

## Functional Requirements

- **FR-001**: 在技能公共层提供契约/字段自适应能力：按表实际字段选择旧字段（验收状态/回归状态/状态）或新双状态字段（开发状态/测试状态），并统一状态值语义与写入映射。
- **FR-002**: 更新 `tf-dev-plan`、`tf-dev-implement`、`tf-dev-check`：board@8 读写开发状态/测试状态时遵守开发 Agent 权限与 ④不要求测试闭环规则；旧契约项目保持旧字段/旧值行为。
- **FR-003**: 更新 `tf-dev-implement` 对 board@8 bug 的收口：只写开发状态与解决版本号等开发字段，不写测试状态 passed/closed；旧契约 bug 仍写旧状态 closed。
- **FR-004**: 更新 `tf-lifecycle` 技能脚本：按双状态识别独立需求表与状态，drop/split/unlink/cleanup 可在 board@8 执行并保留历史/顺延/清单，旧字段兼容。
- **FR-005**: 更新 `tf-register` 技能脚本：需求/变更/缺陷登记读取来源状态、创建新行时按 projects 契约初始化旧字段或开发/测试双状态，不写测试状态越权值，旧契约兼容。
- **FR-006**: 其他技能脚本（tf-test-plan/tf-test-implement/tf-test-check/tf-release/tf-bug-link-case/tf-create-case 等）扫描硬编码旧字段点，必要时补自适应兼容，避免技能在 board@8 项目静默失败。
- **FR-007**: 补充 board@8 双状态项目的技能端到端回归测试（技能子进程/核心函数+临时库+环回服务），覆盖开发/检查/生命周期/登记关键路径；保留旧契约技能回归。
- **FR-008**: 更新技能说明/字段检查口径并跑通全量后端测试、ruff 与静态检查；不改变 110-AR D1–D12 决策与业务 API 行为。

## Edge Cases

- 项目表同时存在旧字段与新双状态字段（迁移中间态/测试夹具）时，优先新双状态字段并避免写入旧字段，保持字段选择确定性。
- board@8 对象状态值不合法或技能试图越权写测试状态/旧字段时，技能提前拒绝并返回脱敏错误，不产生部分写入。
- 旧契约项目缺少新字段或使用旧枚举值（accepted/passed/closed）时，字段自适应不误判、不要求新字段。
- 技能脚本在登记/收口/生命周期中对不存在行、状态未满足前置或字段缺失时应失败并保留原数据，不静默吞错。

## Success Criteria

- **SC-001**: board@8 双状态项目可正常运行更新后的开发/检查/生命周期/登记技能；旧契约项目技能回归全部通过。
- **SC-002**: 技能不再硬编码旧字段造成 board@8 读写失败/越权；静态检查与全量测试通过。
- **SC-003**: 新增 board@8 技能端到端回归用例覆盖核心路径，结果可复验。

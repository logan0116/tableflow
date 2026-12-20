# Feature Specification: 六灯技能与测试设计责任编排改造

**Feature Branch**: `115-six-lights-orchestration`

**Created**: 2026-12-20

**Status**: Draft

**Input**: 114-AR 测试设计责任设计定稿与 110-AR 总纲 D5–D8：`tf-dev-plan` 仅建版与①后停止；`tf-test-plan` 仅测试 Agent 执行②；`tf-dev-implement`/`tf-dev-check` 仅开发 Agent 执行③④且依赖②完成；`tf-test-implement`/`tf-test-check` 负责⑤⑥；移除跨角色 `--to` 编排并更新技能说明。

## User Scenarios & Testing

### User Story 1 - 技能角色归属与分段停止点 (Priority: P1)

作为项目负责人，我需要六灯技能严格按角色执行并在②前后正确停点，不允许开发自动代做测试设计或测试越权推进开发灯。

**Independent Test**: 使用测试/开发 API Key 分别运行 `tf-dev-plan`、`tf-test-plan`、`tf-dev-implement`、`tf-dev-check`、`tf-test-implement`、`tf-test-check`，核对角色拒绝、停点与灯位变化。

**Acceptance Scenarios**:

1. **Given** 开发 Key 与一个待建版本范围，**When** 运行 `tf-dev-plan` 创建版本并推进①，**Then** ①完成后停止，不再自动调用②或③④；跨角色 `--to 2/--to 4` 不再执行跨角色编排（`R-ORCH-001`）
2. **Given** 版本①已完成，**When** 测试 Agent 用自身测试 Key 运行 `tf-test-plan`，**Then** 允许执行②并维护测试设计/版本清单；开发 Key 调用 `tf-test-plan` 被拒绝（`R-ORCH-002`）
3. **Given** 版本②未完成，**When** 开发 Agent 运行 `tf-dev-implement` 或 `tf-dev-check`，**Then** 拒绝推进③④并说明等待②；②完成后开发 Agent 才能按自身权限推进③/④（`R-ORCH-003`）
4. **Given** 测试 Agent 与版本①–④完成，**When** 运行 `tf-test-implement`，**Then** 只执行⑤及测试域编排；`--to 2` 只内部调用 `tf-test-check` 完成⑤⑥，不代做②/③④（`R-ORCH-004`）

### User Story 2 - 技能说明、错误语义与回归覆盖 (Priority: P1)

作为规则维护者，我需要技能文档与安装说明同步到新角色口径，错误提示可操作，并有端到端/脚本回归防止旧跨角色编排回退。

**Independent Test**: 检查 `skills/tf-*/SKILL.md`、CLI 帮助与技能脚本，运行技能回归测试验证各角色拒绝、停点与 `--to` 语义。

**Acceptance Scenarios**:

1. **Given** 任意技能命令与 `--help`/SKILL.md，**When** 检查其说明，**Then** 明确开发/测试允许角色、①/②停点、`--to` 新语义和不再跨角色调用（`R-ORCH-005`）
2. **Given** 开发或测试 Key 调用非本角色技能，**When** 接收错误回执，**Then** 明确提示角色不符/缺少权限，不把服务端 403 包装成成功，不修改灯位/清单（`R-ORCH-006`）
3. **Given** ②未完成、②已完成、测试责任未建立等边界，**When** 依次运行技能，**Then** 停点/拒绝/继续行为与 114-AR 设计一致，已完成事实不丢失（`R-ORCH-007`）
4. **Given** 旧项目/旧契约数据，**When** 运行技能读取/校验，**Then** 按原契约兼容提示，不因新技能说明强制改写旧项目职责（`R-ORCH-008`）

## Functional Requirements

- **FR-001**: `tf-dev-plan` 只负责建版与①；移除/废弃跨角色 `--to 2/--to 4` 的自动跨技能编排，①完成后返回等待②的明确结果。
- **FR-002**: `tf-test-plan` 仅允许测试 Agent 执行②；支持按 114-AR 口径进行测试设计与清单维护（含多测试 Agent 选版入口由 116-AR 服务端落实），开发 Key 被明确拒绝。
- **FR-003**: `tf-dev-implement` 与 `tf-dev-check` 仅允许开发 Agent；检查①、②均已完成才可进入③/④；不得内部调用测试设计技能。
- **FR-004**: `tf-test-implement` 与 `tf-test-check` 仅允许测试 Agent；`tf-test-implement --to 2` 仅编排测试域⑤⑥；⑥失败候选/缺陷登记确认流程保持现行语义。
- **FR-005**: 各技能 `/help`、SKILL.md、安装清单与错误提示同步更新角色/命令口径；不再存在跨角色自动连续推进前四灯的入口。
- **FR-006**: 技能收到服务端 401/403/409 时保持 failed/unknown 三态语义，返回脱敏错误，不写业务数据、不绕过角色校验。
- **FR-007**: 补充技能回归/端到端测试覆盖：角色拒绝、①后停止、②未完成拒绝③、测试域 `--to 2`、命令帮助/文档一致性。
- **FR-008**: 不实现 116-AR 的服务端角色/清单窗口新逻辑与 117-AR 对象双状态字段；只用已有/116 提供接口，旧契约兼容行为不破坏。

## Edge Cases

- 项目存在多个测试 Agent 且②尚未选版：`tf-test-plan` 应提示先建立唯一测试责任并拒绝推进②，不默认任选其一。
- 开发 Key 调用 `tf-test-plan` 或测试 Key 调用 `tf-dev-plan`/`tf-dev-implement`/`tf-dev-check`：返回明确角色错误，零写入。
- ①完成但②未完成时调用 `tf-dev-implement`/`tf-dev-check`：停止并提示等待②；不得跳过②或自动调用测试设计。
- 旧项目没有新身份字段或旧测试责任记录时，技能读取保持兼容提示，不因新命令校验误报或改写旧事实。

## Success Criteria

- **SC-001**: 六个六灯技能均按角色边界执行；跨角色 `--to` 编排不再发生。
- **SC-002**: ①后停点、②后进入③、测试域 `--to 2` 的端到端回归通过；错误回执脱敏且不误报成功。
- **SC-003**: SKILL.md/帮助/安装清单与实现一致，全量后端/技能测试通过。

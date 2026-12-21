# Feature Specification: 身份项目去除旧拓扑/联测依赖

**Feature Branch**: `128-identity-scope-without-legacy`

**Created**: 2026-12-21

**Status**: Draft

**Input**: Review P1-07：身份项目追加版本范围仍依赖 `managed_pilot`/旧入口/联测；显式迁移到 `board@8` 的项目建版仍被 P5 旧联测拦截；需同时覆盖全新与迁移项目并保持旧契约兼容。

## User Scenarios & Testing

### User Story 1 - 新身份与迁移项目建版/范围追加不再依赖旧拓扑 (Priority: P1)

作为开发 Agent，我需要在全新 `board@8` 项目、以及已显式迁移到 `board@8` 的项目上，仅凭有效项目 Key 与开发角色即可建版和追加版本范围，不再被旧 `managed_pilot`、设备、入口或联测记录拦截。

**Independent Test**: 分别构造无 `project_inits` 的全新身份项目，以及保留旧 `project_inits`（`managed_pilot=true`、旧入口/联测不完整）的迁移项目；确认 capabilities 为 `board@8/protocol@5` 后，用开发 Agent Key 创建版本、追加版本范围并核对成功与数据一致。

**Acceptance Scenarios**:

1. **Given** 全新 `board@8/protocol@5` 身份项目且没有任何 `project_inits`/设备/入口/联测记录，**When** 开发 Agent 用自身有效 Key 创建版本并追加版本范围，**Then** 仅按身份模型（Key+项目+角色+版本窗口与范围规则）校验通过，成功写入并记录审计（`R-SCOPE-128-001`）
2. **Given** 项目由旧契约显式迁移到 `board@8/protocol@5`，保留旧 `project_inits` 与不完整旧委派状态（如缺少旧入口/联测/既有 `managed_pilot`），**When** capabilities 确认新契约后开发 Agent 创建新版本或追加范围，**Then** 不再被 P5 旧联测/设备/入口/`managed_pilot` 拦截，成功且旧拓扑记录只读保留（`R-SCOPE-128-002`）
3. **Given** 身份项目已建立有效版本测试责任，**When** 测试 Agent 执行选版、清单维护或测试域命令，**Then** 校验使用身份模型的项目 Agent/版本委派，不读取旧 `project_inits` 的设备/入口/联测状态作为阻断（`R-SCOPE-128-003`）
4. **Given** 未迁移的旧契约项目（`board@5`/`board@6`/`board@7`），**When** 调用版本创建、范围追加或测试域命令，**Then** 保持既有 `managed_pilot`/设备/入口/联测/P5 校验与错误语义，不因新契约逻辑放松旧契约约束（`R-SCOPE-128-004`）

### User Story 2 - 身份鉴权、版本责任与兼容边界一致 (Priority: P1)

作为规则维护者，我需要去除旧拓扑依赖后仍保持权限边界、错误语义与新迁移兼容行为一致，避免绕过校验或新旧契约定性混淆。

**Independent Test**: 对全新/迁移身份项目与旧契约项目分别以缺失 Key、吊销 Key、跨项目 Key、测试 Key 调用建版/追加范围/测试域命令，并核对错误码、零写入、能力视图与版本委派一致性。

**Acceptance Scenarios**:

1. **Given** 身份项目的 Key 缺失、无效、已吊销、绑定其他项目或角色不符（如测试 Agent 调建版/追加范围），**When** 调用建版/范围追加，**Then** 返回 401/403 且零写入，不因不再要求旧拓扑而放行，不回退 `X-Agent-Id`（`R-SCOPE-128-005`）
2. **Given** 全新项目与迁移项目的 capabilities/就绪视图，**When** 读取当前契约与能力，**Then** 均明确返回 `board@8`/`protocol@5` 与身份模型状态；迁移项目旧委派 `incomplete` 等只读历史状态不再作为新契约动作阻断依据（`R-SCOPE-128-006`）
3. **Given** 身份项目已有有效开发/测试 Agent，**When** 新建版本后检查版本委派，**Then** 开发责任绑定建版开发 Agent、测试责任按唯一测试 Agent 默认绑定或显式选版规则建立，与全新/迁移项目一致（`R-SCOPE-128-007`）
4. **Given** 旧契约项目或项目已绑定其他契约，**When** 调用身份模型专属路径或迁移入口，**Then** 保持显式绑定检查与 `contract_mismatch` 拒绝语义，不静默改绑或套用新契约校验（`R-SCOPE-128-008`）

## Functional Requirements

- **FR-001**: 新身份项目（含无 `project_inits` 的全新项目）的建版、版本范围追加、测试域选版/责任与阶段写入授权，统一由 API Key 绑定的项目与 active Agent 角色、版本窗口及身份模型委派判定，不再要求 `managed_pilot`、设备、入口或联测记录。
- **FR-002**: 显式迁移到 `board@8/protocol@5` 的项目，旧 `project_inits` 与旧委派/联测记录仅只读保留，不得继续作为新契约建版、范围追加、测试责任与阶段写入的阻断条件；覆盖版本创建、范围追加、测试域选版/清单/执行与既有 122/124/125/126 行为。
- **FR-003**: 未迁移旧契约项目继续执行原有 `managed_pilot`/设备/入口/联测/P5 校验与错误语义，行为不变；不得以新逻辑放宽旧契约。
- **FR-004**: 身份鉴权保持 fail-closed：缺失/无效/吊销/跨项目 Key 返回 401/403，角色越权（测试 Key 建版或追加范围）返回 403，拒绝时零写入并记录脱敏审计；不接受 `X-Agent-Id` 回退。
- **FR-005**: 全新与迁移项目的版本委派规则一致：开发责任绑定建版开发 Agent；唯一 active 测试 Agent 默认绑定，多测试 Agent 显式选版；测试责任主体与角色校验一致。
- **FR-006**: capabilities 与只读就绪/身份视图如实反映当前契约与 `identity_model`，迁移项目旧状态不得误报为新契约动作阻塞；错误信息能定位契约、角色、版本窗口或权限原因。
- **FR-007**: 补充回归测试同时覆盖无旧拓扑的全新身份项目、保留旧 `project_inits` 的迁移项目、未迁移旧契约项目；覆盖建版、范围追加、测试域命令、权限拒绝与委派一致性。
- **FR-008**: 同步受影响规则/技能文档口径，不改变 122–126 的迁移身份、na 裁决、顺延失效与历史删除保护语义，也不改动正式发布/关闭业务规则本身。

## Edge Cases

- 迁移项目保留 `project_inits.managed_pilot=1`，但旧入口为空、旧委派 `status=incomplete` 或缺少旧入口联测：新契约建版/追加范围/测试域操作仍应成功；旧行只读保留供追溯。
- 全新身份项目完全没有 `project_inits` 行：不得被误判为“未启用受管试点”而拒绝建版或追加范围。
- 旧契约项目缺少 `managed_pilot` 或未完成旧联测：仍按旧契约拒绝，不能因为新增身份分支而跳过旧校验。
- 同一项目存在多个 active 测试 Agent 时：不得默认随便绑定，必须显式选版建立唯一测试责任。
- Key 跨项目或已吊销、或使用测试 Key 调建版/范围追加：拒绝并保持数据不变，错误码与审计可定位。

## Success Criteria

- **SC-001**: 无旧拓扑的全新身份项目与显式迁移项目均可完成建版与范围追加，且不出现 P5/`managed_pilot` 旧拦截。
- **SC-002**: 旧契约项目校验、权限拒绝、测试责任与迁移兼容回归全部通过，拒绝路径零写入。
- **SC-003**: 全量测试与规则/契约/技能字段检查通过，文档口径同步。

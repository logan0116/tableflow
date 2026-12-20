# Feature Specification: 去拓扑后的项目双 Agent 与 API Key 目标模型

**Feature Branch**: `111-project-agent-model`

**Created**: 2026-12-20

**Status**: Draft

**Input**: 110-AR 总纲 D1–D4/D12：移除项目设备、入口、拓扑绑定与联测记录对业务写入的依赖，建立项目内开发/测试 Agent 与 API Key 目标模型，版本责任改用 Agent，保留旧项目只读兼容与显式迁移。

## User Scenarios & Testing

### User Story 1 - 新项目以双 Agent 和 API Key 组织身份 (Priority: P1)

作为项目负责人，我需要新项目不再登记设备和入口，只保留项目内开发 Agent、测试 Agent 与各自 API Key，并且业务写入不再依赖入口或设备。

**Independent Test**: 在临时 SQLite 创建新项目并读取项目/Agent/Key 视图，验证无设备/入口/联测依赖时开发与测试主体仍可识别和写入。

**Acceptance Scenarios**:

1. **Given** 新项目尚未初始化，**When** 创建项目并登记默认开发 Agent、测试 Agent 及各自 API Key，**Then** 项目只包含项目名册、Agent 角色与 Key，不创建设备/IP/入口/联测记录（`R-TOP-001`）
2. **Given** 已初始化项目的开发/测试 Agent 各自持有项目 Key，**When** 读取项目身份视图，**Then** 返回 Agent id、角色、Key 所属 project/agent 与状态，不要求返回 device_id/entry_id（`R-TOP-002`）
3. **Given** 项目只有项目层 Agent 与 Key，**When** 执行受管业务读取/写入，**Then** 身份解析只依赖 API Key 对应的 project+agent+role，不因缺少入口或设备拒绝（`R-TOP-003`）

### User Story 2 - 版本责任与旧项目兼容迁移 (Priority: P1)

作为维护者，我需要版本责任改用 Agent，并保留旧项目（board@5/6/7）设备/入口/委派数据的只读兼容与显式迁移路径，不自动改写历史。

**Independent Test**: 构造新契约项目与旧契约项目，分别验证版本责任字段、旧项目读取不变、显式迁移与未迁移拒绝新模型写入。

**Acceptance Scenarios**:

1. **Given** 项目开发 Agent 创建版本，**When** 版本创建成功，**Then** 开发责任记录为 `dev_agent`（测试责任以 Agent 标识表达，不再要求 dev_entry/test_entry），版本仍按六灯初始化为 todo（`R-TOP-004`）
2. **Given** 旧项目显式绑定 board@5/6/7 且含设备/入口/版本委派快照，**When** 读取项目、初始化视图与版本责任，**Then** 旧数据保持原样只读可查，不因升级自动删除或改写（`R-TOP-005`）
3. **Given** 旧项目尚未显式迁移新模型，**When** 使用新契约项目身份接口写入，**Then** 返回明确拒绝；**When** 执行显式迁移预检/应用，**Then** 事务写迁移账本、改绑新契约并保留来源记录（`R-TOP-006`）
4. **Given** 旧项目迁移后发生新写入，**When** 尝试回退迁移，**Then** 按新写入限制拒绝回退；无新写入时可回退并保留账本（`R-TOP-007`）

## Functional Requirements

- **FR-001**: 在项目身份领域实现开发 Agent、测试 Agent 与独立 API Key 的目标模型；Key 绑定 project+agent，角色由 Agent 派生。
- **FR-002**: 新项目初始化流程不再要求设备、IP、入口、隔离披露驱动拓扑或联测证明；仍支持中断回读复用（与 112-AR 的启动流程对齐）。
- **FR-003**: 业务身份解析从 API Key 读取 project/agent/role，不依赖 `dev_entry`/`test_entry`/`device_id`；版本责任字段改用 Agent 标识并保持六灯语义。
- **FR-004**: 保留旧 board@5/protocol@2、board@6/protocol@3、board@7/protocol@4 项目读取兼容；旧设备/入口/委派/联测数据不自动删除或补写。
- **FR-005**: 提供旧项目到新身份模型的显式迁移：预检、冻结、应用、账本、回退限制与新契约改绑原子化；未迁移项目不得走新模型写入。
- **FR-006**: 更新项目/Agent/Key/版本责任的契约、模板与迁移脚本；迁移/兼容行为可回读、幂等，错误零写入。
- **FR-007**: 为身份模型、版本责任、旧项目兼容与迁移限制补充后端 API/迁移测试，并运行全量测试、契约/字段/规则校验。
- **FR-008**: 不实现 112-AR 的前端四步启动/复制交付界面，不实现 113-AR 的完整动作权限矩阵（仅保留必要身份解析接口），不实现 117-AR 的对象双状态字段。

## Edge Cases

- 旧项目存在多个设备/入口/多 Agent 或缺失角色记录时，迁移预检应列出问题并拒绝可能产生歧义的自动映射，不伪造默认 Agent。
- 同一 Agent 存在多把 Key（历史签发/换发）时，读取/解析需按 Key 状态和绑定关系确定身份；已吊销 Key 不得作为有效身份。
- 迁移过程中出现新业务写入、冻结窗口写入或迁移记录已应用时，重复调用应幂等或按状态拒绝，不产生第二条账本或半迁移数据。
- 新项目名称/项目 ID 重名或项目初始化中断重跑时，不得创建重复 Agent/Key 或覆盖既有身份。

## Success Criteria

- **SC-001**: 新项目无设备/入口即可创建并具备开发/测试 Agent 与独立 Key；业务身份解析不再依赖入口/设备。
- **SC-002**: 版本责任以 Agent 记录并可按 Key 校验，六灯初始化行为不变。
- **SC-003**: 旧项目只读兼容、显式迁移、账本/回退限制全部通过回归；全量测试与契约/规则校验通过。

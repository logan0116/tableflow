# Feature Specification: Agent连通性校验

**Feature Branch**: `081-agent-connectivity`

**Created**: 2026-12-16

**Status**: Draft

**Input**: v1.20.1。每个Agent独立完成“Agent→TF平台”的连通性校验并留下记录；项目不等待所有Agent全部校验；未联测Agent不得创建版本。版本责任归属和测试Agent选择不在本版。

**目标**　每个Agent用自己的项目Key从实际设备发起一次到TF平台的连通性检查，平台记录项目、Agent、Key、入口、设备和检查时间。联测记录只约束该Agent自己的后续动作，不对整个项目设置“全部Agent都联测”的门槛。

**范围**　本版只做Agent到平台的连通性校验和版本创建门禁。项目层创建、默认分工删除和受管试点开关沿用080；版本由开发Agent创建并成为开发责任、测试Agent选择版本测试，按后续场景实现。

## User Scenarios & Testing

### User Story 1 - Agent自己发起连通性校验并留下记录 (Priority: P1)

Agent在自己的运行环境中使用自己的项目Key联系TF平台。平台确认它确实是本项目的一个Agent，找到它的有效入口，记录这次成功校验。

1. **Given** 项目有一个已联测入口的Agent，**When** 该Agent用自己的Key发起连通性校验，**Then** 平台记录项目、Agent、Key、入口、设备和检查时间，并返回成功
2. **Given** 同一个Agent有多个有效入口，**When** 发起校验但没有指定入口，**Then** 请求失败，提示明确选择入口；指定错误入口或已停用入口时也失败且不写记录
3. **Given** 非项目Agent的Key、已吊销Key、旧`X-Agent-Id`回退或另一个项目的Key，**When** 发起连通性校验，**Then** 请求失败且不写连通性记录
4. **Given** 校验记录生成后Key被吊销、入口被停用或Agent/入口的设备发生变化，**When** 读取该Agent状态，**Then** 旧记录不再算有效联测
5. **Given** 两个Agent都登记在本项目，**When** 第一个Agent发起连通性校验，**Then** 不需要第二个Agent参与或收到任何事项，不产生Agent之间的直接交互

### User Story 2 - 未联测Agent不能创建版本，其他Agent不受阻塞 (Priority: P1)

项目里有的Agent已联测、有的未联测。未联测Agent不能创建版本；已经联测的Agent可以继续创建版本，不用等待其他Agent。

1. **Given** 受管试点项目里一个Agent没有有效联测记录，**When** 它尝试创建版本，**Then** 请求失败、版本不创建、零业务写入
2. **Given** 5个开发Agent里2个已经联测、3个未联测，**When** 两个已联测Agent分别创建版本，**Then** 两个版本都创建成功；项目不为另外3个Agent设置全局等待
3. **Given** 已联测Agent创建版本后，**When** 另一个未联测Agent尝试用同样的方式创建版本，**Then** 后者被拒绝，已经创建的版本不受影响
4. **Given** 旧项目已有已确认的A→B→A演练、未产生新的连通性记录，**When** 旧项目继续创建版本，**Then** 旧演练仍按兼容口径视为联测证明，旧项目行为不被强制迁移
5. **Given** 受管项目创建版本，**When** 当前Key属于项目但不是Agent主体，**Then** 请求失败，不能绕过Agent连通性校验

## Functional Requirements

- **FR-001**: 连通性校验 MUST 由Agent使用自己的项目API Key发起；MUST NOT 由管理员口令、其他Agent的Key或旧`X-Agent-Id`标签代发。
- **FR-002**: 平台 MUST 通过当前Key识别项目与Agent，并确认该Agent在本项目名册中；非项目Agent、跨项目Key、已吊销Key MUST 被拒绝。
- **FR-003**: Agent有且只有一个有效入口时 MUST 可直接校验；有多个有效入口时 MUST 显式指定；入口 MUST 属于该Agent、处于启用状态且与当前Key绑定。
- **FR-004**: 每次成功校验 MUST 记录项目、Agent、Key、入口、设备和平台检查时间；历史记录保留，项目只读视图能读到最新有效状态。
- **FR-005**: 校验 MUST NOT 创建版本、需求、缺陷、用例、执行记录、工作任务或业务表行，也不得点亮六灯。
- **FR-006**: 校验 MUST NOT 要求第二个Agent参与，MUST NOT 建立开发/测试Agent之间的配对关系，也不要求平台主动连接Agent。
- **FR-007**: 项目 MUST NOT 以“所有已登记Agent都联测”为创建版本或推进版本的前置条件。
- **FR-008**: 受管试点项目中，未联测Agent MUST NOT 创建版本；已联测Agent可以创建版本，其他未联测Agent不得阻塞。
- **FR-009**: 连通性记录 MUST 绑定当前Key、当前入口和当前设备；Key吊销、入口停用、设备或凭据换绑后旧记录失效，需重新校验。
- **FR-010**: 旧项目已有的已确认A→B→A演练 MUST 保持兼容可读，继续作为旧项目的联测证明；本版不迁移、不重写历史记录。
- **FR-011**: 本版 MUST NOT 实现版本创建者自动成为开发责任、测试Agent选择版本、测试Agent选择条件或Agent之间直接交互。
- **FR-012**: 校验失败 MUST 返回明确失败或未知状态，保留审计；不得把连接失败登记为产品缺陷。

## Edge Cases

- 项目没有任何Agent时，无法发起Agent校验。
- Agent有多个入口而调用方没有指定入口时，必须要求明确选择。
- Agent的当前Key没有绑定到入口凭证时，不能把检查记到该入口上。
- 同一Agent多次检查时保留历史，读取时只使用当前仍有效的记录。
- 旧项目只有A→B→A演练，没有连通性记录时，不能因为本版上线就失去版本创建能力；版本创建按旧证明兼容处理。
- 连通性检查成功但项目有其他未联测Agent时，项目继续可用，不等待这些Agent。

## Success Criteria

- **SC-001**: Agent能从自己的运行环境用自身Key完成一次连通性校验，平台能按项目/Agent/Key/入口/设备/时间查到记录。
- **SC-002**: 未联测Agent创建版本被拒绝且零写入；同项目已联测Agent不被其他未联测Agent阻塞。
- **SC-003**: 平台不要求Agent两两配对，不需要平台主动连接Agent，也不产生Agent之间的直接交互。
- **SC-004**: Key、入口或设备变化后旧联测失效；旧项目的演练记录和版本创建行为保持兼容。

## Key Entities

Agent、API Key、入口、设备、连通性检查记录、版本创建请求、旧演练记录。

# Feature Specification: 用例创建与bug用例关联能力

**Feature Branch**: `085-test-case-authoring`

**Created**: 2026-12-17

**Status**: Draft

**Input**: v1.20.6 场景5。交付两个独立技能：`tf-create-case`（Agent 分析 spec 设计场景用例并记录）与`tf-bug-link-case`（把已有用例关联到 bug）；用例表拆分三个来源字段；本版不接`tf-register`/`tf-test-plan`，不做版本用例关联。

## 范围

本版只交付两个可独立使用的技能及所需的用例数据模型：

- `tf-create-case`：Agent 按技能说明分析 spec 的设计、用户故事和场景，设计具体场景下的用例，再由脚本写入后端；必须带独立需求/依赖需求/bug 三者之一作为来源；用例资产与版本解耦，不检查来源关联版本或第四灯。
- `tf-bug-link-case`：把一个bug与一个或多个已有用例关联；只写`bug.关联用例`；不创建用例、不改用例来源字段、不改bug其他字段；测试阶段也可用。
- 用例表来源落点拆成三个字段：`来源独立需求`、`来源依赖需求`、`来源bug`；原`来源规格`由`来源独立需求`替代；`bug.关联用例`保留。
- 不修改`spec.md`（单向 spec → 用例）；不使用确认单；1.20.6不修改`tf-register`/`tf-test-plan`的调用流程，不做版本用例关联。

**不在本版**：

- 1.20.7：`tf-register`调用这两个技能修复bug登记缺陷。
- 1.20.8：`tf-test-plan`调用`create-case`、版本与用例关联（`--link-case`）。
- 修改`spec.md`（反向写回）；自动分析spec并生成自然语言用例（由Agent按技能说明完成设计，脚本负责校验与落库）。
- 版本与用例关联；版本清单冻结（第四灯绿后不再向该版本加用例，1.20.8的`tf-test-plan`负责）；run创建与测试执行。
- 旧项目旧数据迁移。

## User Scenarios & Testing

### User Story 1 - Agent按技能说明创建场景用例 (Priority: P1)

Agent调用`tf-create-case`，按说明分析spec的设计与场景，设计符合该场景的用例，再由技能记录到后端；用例单一来源为独立需求、依赖需求或bug之一。

1. **Given** 独立需求存在，**When** Agent按`tf-create-case`说明设计场景用例并记录，**Then** 生成一条`case`：`来源独立需求`指向该需求，其余两个来源为空，未建run、未改版本关系、未改spec
2. **Given** 依赖需求存在，**When** 创建用例，**Then** 生成一条`case`：`来源依赖需求`指向该变更单
3. **Given** 用户自建bug存在（无论其发现版本/待修版本状态），**When** 创建bug验证用例，**Then** 生成一条`case`：`来源bug`指向该bug，其余来源为空；此时不写`bug.关联用例`
4. **Given** 来源同时未带三者中任何一个、或同时带多个来源，**When** 创建用例，**Then** 拒绝，不写任何case
5. **Given** 来源目标行不存在，**When** 创建用例，**Then** 拒绝，不写case
6. **Given** 来源没有关联任何版本，**When** 创建用例，**Then** 允许创建（用例资产不依赖版本）
7. **Given** 来源关联的版本已`开发验收=done`（第四灯绿）或已发布，**When** 创建用例，**Then** 允许创建（不写版本关联，不改变已有版本清单）
8. **Given** Agent传入显式`用例号`，**When** 创建用例，**Then** 使用该编号；未传时按`<来源号>-Cnn`自动生成，且不与已有用例冲突

### User Story 2 - 用例编号与字段记录 (Priority: P1)

`tf-create-case`记录用例的用例号、用例名、前置条件、操作步骤、预期结果、优先级、来源字段；不写版本关联和run。

1. **Given** 用例设计内容完整，**When** 记录，**Then** 回读字段与设计一致；优先级默认`P1`，允许`P0/P1/P2`
2. **Given** 未传用例号，**When** 连续创建两条同源用例，**Then** 自动编号递增且不重复
3. **Given** 显式用例号已存在且来源相同，**When** 重复提交，**Then** 按幂等更新用例内容，不新建重复行
4. **Given** 显式用例号已存在但来源不同，**When** 提交，**Then** 拒绝，避免把已有用例改挂来源
5. **Given** 一批多个用例中任一项校验失败，**When** 提交，**Then** 整批不写入
6. **Given** 技能说明要求分析spec设计，**When** Agent执行创建，**Then** 技能不读取/不修改`spec.md`以外的规格真源路径，也不写回spec

### User Story 3 - bug关联已有用例 (Priority: P1)

`tf-bug-link-case`只把一个bug与已有用例关联，支持一次多个用例，也允许同一用例复用挂到多个bug。

1. **Given** bug与一个或多个已存在用例，**When** 执行关联，**Then** 把用例追加到`bug.关联用例`，重复项不重复写入
2. **Given** 用户自建bug的验证用例由`create-case`写入`case.来源bug`，**When** 再执行`tf-bug-link-case`，**Then** `bug.关联用例`包含该用例；两侧都有关系
3. **Given** test-check发现的bug复用已存在的规格用例，**When** 执行关联，**Then** 只追加`bug.关联用例`；用例的`来源独立需求`/`来源依赖需求`/`来源bug`保持不变
4. **Given** bug不存在或用例不存在，**When** 执行，**Then** 拒绝，不写
5. **Given** 同一用例已被多个bug关联，**When** 再关联到新bug，**Then** 允许；一个用例可挂多个bug
6. **Given** 版本第四灯已绿、已进入测试阶段，**When** 执行bug用例关联，**Then** 允许（只关联已有用例，不新增用例）
7. **Given** 重复执行同一关联，**When** 提交，**Then** 幂等，不产生重复项、不改其他字段

### User Story 4 - 用例来源字段拆分与旧字段处置 (Priority: P1)

用例表以三个来源字段表达归属；`bug.关联用例`保留表示“哪些用例测出该bug”；旧`来源规格`由`来源独立需求`替代。

1. **Given** 新项目契约/模板，**When** 检查用例表，**Then** 有`来源独立需求`、`来源依赖需求`、`来源bug`三个relation字段，且不再有`来源规格`
2. **Given** bug表，**When** 检查字段，**Then** 保留`关联用例`relation字段
3. **Given** 一条用户自建bug用例，**When** 创建并关联，**Then** `case.来源bug`与`bug.关联用例`都指向对方；双向写入只发生在这种场景
4. **Given** test-check bug关联已有规格用例，**When** 关联，**Then** 只写`bug.关联用例`，不写回`case.来源bug`
5. **Given** 旧项目含`来源规格`字段，**When** 使用本版技能，**Then** 明确提示字段未升级；不静默兼容；迁移另行讨论

## Functional Requirements

- **FR-001**: `tf-create-case`与`tf-bug-link-case`MUST是两个独立skill，各有`SKILL.md`与脚本；不跨包import；1.20.6不改`tf-register`/`tf-test-plan`。
- **FR-002**: `tf-create-case`MUST单向读取spec/来源信息并写用例，MUST NOT修改`spec.md`或任何规格文件。
- **FR-003**: `tf-create-case`创建的每条用例MUST且仅MUST带`来源独立需求`、`来源依赖需求`、`来源bug`之一；三者对应的目标行必须存在。
- **FR-004**: `tf-create-case`MUST只校验来源唯一且来源目标行存在；MUST NOT检查来源的版本关联、`发现版本号`、`版本.关联的已知bug`或第四灯状态；用例资产与版本解耦。
- **FR-005**: `tf-create-case`MUST NOT写`bug.关联用例`、`版本.测试用例`、run行或版本关系；这些分别由`tf-bug-link-case`或1.20.8的`tf-test-plan`负责。
- **FR-006**: `tf-create-case`MUST记录用例号/用例名/前置条件/操作步骤/预期结果/优先级与唯一来源字段；优先级默认`P1`；用例号未给时自动`<来源号>-Cnn`，显式用例号不得与既有来源冲突。
- **FR-007**: `tf-create-case`同号同源重复提交MUST幂等更新；一批中任一项校验失败MUST整批零写入。
- **FR-008**: `tf-bug-link-case`MUST只追加`bug.关联用例`；支持一次多个用例；不创建case、不改case来源字段、不改bug其他字段。
- **FR-009**: `tf-bug-link-case`MUST校验bug和所有case存在；重复关联幂等；同一case可关联多个bug；不因第四灯绿/进入测试阶段而拒绝（前提是只关联已有case）。
- **FR-010**: 两个技能MUST不走确认单；支持`--dry-run`只读预览与显式写入；凭据只进`X-API-Key`头、不打印。
- **FR-011**: 用例表MUST使用三个来源relation字段（`来源独立需求`/`来源依赖需求`/`来源bug`），替代原`来源规格`；bug表MUST保留`关联用例`；模板、契约与测试夹具同步。
- **FR-012**: 用户自建bug场景MUST双向写入：`create-case`写`case.来源bug`，`tf-bug-link-case`写`bug.关联用例`；test-check bug复用场景只写`bug.关联用例`，保持原有用例来源字段不变。
- **FR-013**: 本版MUST NOT实现`tf-register`/`tf-test-plan`调用方接入、版本与用例关联、run创建、旧项目迁移。
- **FR-014**: 技能说明MUST指导Agent分析spec的设计/用户故事/应用场景并设计具体场景用例；脚本负责校验、编号、落库与回读，不承担自然语言设计。

## Edge Cases

- 来源是bug时，仅登记了`发现版本号`、未挂任何版本：仍允许创建用例资产；后续版本关联由1.20.8处理。
- 来源关联版本已第四灯绿/已发布：仍允许创建用例资产；不自动进入旧版本、不改旧版本测试清单。
- 独立需求与依赖需求同时作为来源：拒绝，要求每次只选一个来源。
- 显式用例号与已有用例号冲突但来源相同：幂等更新；来源不同：拒绝。
- 自动编号与已有显式编号冲突：跳过已占用号，取下一个可用`Cnn`。
- `bug-link-case`传入重复case号或已关联case：去重并保持幂等；不写其他字段。
- 用例已被一个bug关联后再关联到另一个bug：允许；`bug.关联用例`是关系承载；`case.来源bug`保持原创建来源。
- 项目仍是旧`来源规格`字段：创建/关联技能拒绝并提示升级字段；不静默回退旧字段。
- `create-case`一批中一条来源无版本、一条合法：整批零写入。
- 创建用例时只写case和三个来源字段，不产生run；在1.20.8版本关联前，用例资产可以存在。

## Success Criteria

- **SC-001**: 两个独立skill可分别运行；`tf-create-case`能按说明创建带唯一来源的场景用例，`tf-bug-link-case`能关联多个已有用例到bug。
- **SC-002**: 来源合法且存在即可创建用例；来源无关联版本或关联版本第四灯已绿不阻止创建；`create-case`零写入版本/run/bug关联；版本清单冻结由1.20.8负责。
- **SC-003**: 用户自建bug用例双向关系正确；test-check复用场景只写bug侧，用例原来源不变。
- **SC-004**: 用例表三来源字段与bug.关联用例模型落地；同号/批写/重复关联幂等且原子。
- **SC-005**: 本版未改`tf-register`/`tf-test-plan`调用，未做版本用例关联和run。

## Deferred Rules

- 1.20.7：`tf-register`登记bug时调用`tf-create-case`/`tf-bug-link-case`，修复bug登记设计缺陷。
- 1.20.8：`tf-test-plan`调用`tf-create-case`、版本与用例关联、run创建及版本清单冻结（第四灯绿后不向该版本加用例）。
- 旧项目字段迁移与数据迁移。
- `create-case`反向修改spec（明确禁止）。
- 版本清单冻结/测试阶段后向版本追加用例（1.20.8在版本用例关联层实现；本版create-case只创建用例资产）。

## Key Entities

独立规格需求、依赖变更需求、缺陷、测试用例、来源独立需求/来源依赖需求/来源bug、bug.关联用例、`tf-create-case`、`tf-bug-link-case`；版本清单冻结属于1.20.8。

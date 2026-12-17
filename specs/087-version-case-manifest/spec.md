# Feature Specification: 版本用例清单与第四灯闭合

**Feature Branch**: `087-version-case-manifest`

**Created**: 2026-12-17

**Status**: Draft

**Input**: v1.20.8。用例资产与版本解耦后，版本需要显式承载“设计阶段用例清单”并在第四灯开发验收通过时发布测试版本、闭合清单；run只在测试阶段生成。`tf-test-plan`内部调用`tf-create-case`，删除旧spec派生入口。

## 范围

- 版本表新增`用例清单`（relation→case，设计清单）；保留现有`测试用例`（relation→run，测试实施清单）。
- `tf-test-plan`：内部调用/包含`tf-create-case`；不再从spec派生case、不创建run；把版本规格来源case、显式`--link-case`、`--reuse-from`源版本用例、版本`关联的已知bug`的全部关联用例写入`版本.用例清单`。
- 第四灯门禁只由`开发验收=done`决定：done后拒绝追加用例；done前追加时第二灯保持`done`，第三/四灯退回`todo`。
- `tf-dev-check`第四灯通过时发布测试版本（`测试版本号`）并校验、闭合`版本.用例清单`。
- 旧项目缺`用例清单`字段时`tf-dev-check`兼容跳过；字段迁移单独做，可插队。

**不在本版**：

- 测试阶段从闭合清单生成run（`tf-test-implement`配套项，单独版本/任务；本版`tf-test-plan`不写run）。
- 旧项目字段迁移与旧版本回填（单独做）。
- 从版本摘除已纳入用例/删除run（本版只追加；闭合后仅新版本）。
- 修改`spec.md`；新增`new_cases`字段；确认单。

## User Scenarios & Testing

### User Story 1 - 版本有显式设计用例清单 (Priority: P1)

版本表同时提供“设计”和“测试实施”两类信息，测试设计阶段只写设计清单。

1. **Given** 新契约模板，**When** 查看版本表，**Then** 有`用例清单`relation→case与`测试用例`relation→run两个字段
2. **Given** 版本表已有`测试用例`→run，**When** 加入`用例清单`→case，**Then** 两个字段并存：设计清单记录本版要验的case，测试实施清单记录run
3. **Given** `tf-test-plan`运行，**When** 完成测试设计，**Then** 只写`版本.用例清单`与节点，不写`run`表、不写`版本.测试用例`
4. **Given** 旧版本/旧项目没有`用例清单`字段，**When** 读取或迁移前使用，**Then** 技能明确提示需要087字段/迁移

### User Story 2 - tf-test-plan内部调用create-case并选用例 (Priority: P1)

`tf-test-plan`不自己派生case，内部调用`tf-create-case`；版本清单按明确规则选取。

1. **Given** 版本关联规格尚无来源用例，**When** 运行`tf-test-plan`，**Then** 拒绝并提示先在`tf-test-plan`内部按`tf-create-case`说明创建用例；不再从spec派生case
2. **Given** 版本关联规格已有来源case（`来源独立需求`/`来源依赖需求`命中版本），**When** 运行`tf-test-plan`，**Then** 自动纳入这些case到`用例清单`
3. **Given** 用户用`--link-case`指定已有case（含未挂本版本的独立需求来源），**When** 关联，**Then** 纳入清单且不改case来源
4. **Given** 用户用`--reuse-from`指定源版本，**When** 关联，**Then** 复制源版本`用例清单`（旧项目回退源run→case）到本版清单；`--case`只做源范围过滤
5. **Given** 版本`关联的已知bug`，**When** 运行`tf-test-plan`，**Then** 全部`bug.关联用例`纳入清单；缺用例视为数据损坏并拒绝
6. **Given** 版本没有任何来源关系指向某无关case，**When** 运行`tf-test-plan`，**Then** 不自动纳入该case

### User Story 3 - 第四灯闭合与追加门禁 (Priority: P1)

第四灯开发验收通过时发布测试版本并闭合用例清单；闭合后禁止追加。

1. **Given** 版本`开发验收=done`且清单已闭合，**When** `tf-test-plan`尝试向该版本新增case，**Then** 拒绝，清单不变
2. **Given** 版本`开发验收!=done`，**When** `tf-test-plan`追加新case，**Then** 写入清单；第二灯保持`done`，第三/四灯退回`todo`；不碰run
3. **Given** `tf-dev-check`准备通过第四灯，**When** 用例清单为空（无规格且无已知bug除外）、规格无来源用例、已知bug关联用例未全部在清单内，**Then** 闭合校验失败，不发布测试版本、不完成第四灯
4. **Given** 清单完整且规格/bug覆盖齐全，**When** `tf-dev-check`通过，**Then** 写`测试版本号=vXtest`、`开发验收=done`，清单闭合
5. **Given** 旧项目版本表没有`用例清单`字段，**When** `tf-dev-check`通过第四灯，**Then** 跳过闭合校验（兼容），不阻断历史项目
6. **Given** 版本无规格且无已知bug，**When** `tf-dev-check`通过，**Then** 空清单允许闭合（0条用例），写测试版本号

## Functional Requirements

- **FR-001**: 版本表MUST新增`用例清单`（relation→case）；`测试用例`（relation→run）MUST保留，两类信息并存。
- **FR-002**: `tf-test-plan`MUST内部调用/包含`tf-create-case`；MUST NOT从`spec.md`直接派生case；MUST NOT创建/修改run或`版本.测试用例`。
- **FR-003**: `tf-test-plan`自动纳入版本`独立需求管理`/`依赖需求管理`来源的已有case；无来源case的规格MUST拒绝并提示create-case。
- **FR-004**: `tf-test-plan`MUST支持`--link-case`显式关联已有case（允许来源不在本版，保持B5-52）、`--reuse-from`复用源版本清单（`--case`过滤源范围）、不自动纳入无关case。
- **FR-005**: `tf-test-plan`MUST把版本`关联的已知bug`的全部`bug.关联用例`纳入清单；缺字段/缺用例作为数据损坏拒绝。
- **FR-006**: `tf-test-plan`门禁只看`开发验收=done`：done时新增case MUST拒绝；非done时追加MUST写清单并保持第二灯done、第三/四灯退回todo；无新增时幂等。
- **FR-007**: `tf-dev-check`在第四灯通过前MUST闭合校验：清单非空（无规格/无bug可空）、case存在、每份版本独立需求规格至少一条来源case、已知bug全部关联case在清单内；失败不得发布测试版本/完成第四灯。
- **FR-008**: 闭合通过后MUST发布测试版本（写`测试版本号`）并写`开发验收=done`；之后不得向该版本追加case。
- **FR-009**: 旧项目缺`用例清单`字段时`tf-dev-check`MUST兼容跳过；`tf-test-plan`MUST明确拒绝并提示迁移；字段迁移单独做。
- **FR-010**: 本版MUST NOT实现测试阶段run生成、从版本摘除case/删除run、spec修改、新增`new_cases`字段或确认单。

## Edge Cases

- 版本有规格但来源case全部缺失：`tf-test-plan`拒绝，不写清单。
- 版本规格来源case只覆盖部分规格：拒绝并列出未覆盖规格。
- 已知bug关联多条case：全部纳入；任一未入清单则闭合失败。
- `--link-case`不存在的case：拒绝；已在清单内幂等。
- 第四灯done后重复运行`tf-test-plan`且没有任何新增：允许幂等成功，不改清单/灯态；有新增则拒绝。
- 追加新case时第三灯done、第四灯todo：第三灯也必须退回todo；第四灯done直接拒绝。
- 源版本`用例清单`为空但旧`测试用例`(run)有值：旧项目回退run→case复用；两者都空则拒绝。
- 旧项目版本表无`用例清单`：`tf-dev-check`跳过闭合；`tf-test-plan`拒绝并提示迁移。
- 无规格且无已知bug的版本：`tf-dev-check`允许空清单闭合（0条用例）。

## Success Criteria

- **SC-001**: 版本表并存`用例清单`→case与`测试用例`→run；测试设计只写设计清单，run只在测试阶段。
- **SC-002**: `tf-test-plan`内部调用create-case、删除旧派生、正确纳入规格来源/显式/复用/bug全部用例。
- **SC-003**: 第四灯done后拒绝追加；四灯前追加保持第二灯done、重置第三/四灯todo。
- **SC-004**: 第四灯通过时发布测试版本并闭合清单；不完整清单无法通过；旧项目兼容。
- **SC-005**: 规格/计划/任务、模板/契约、技能说明、测试、规则与文档同步；登记087-AR/v1.20.8到8090。

## Deferred Rules

- 测试阶段`tf-test-implement`从闭合`版本.用例清单`生成run（配套项，单独版本/任务）。
- 三来源字段迁移与旧版本字段回填（单独做，可插队）。
- 从版本摘除case/删除run（本版只追加）。

## Key Entities

版本、测试用例、`版本.用例清单`（设计）、`版本.测试用例`（run/测试实施）、`tf-test-plan`、`tf-create-case`、`tf-dev-check`、`测试版本号`、第四灯闭合。

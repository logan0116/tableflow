# Feature Specification: 测试Agent选版与测试实施run生成

**Feature Branch**: `090-test-implement`

**Created**: 2026-12-17

**Status**: Draft

**Input**: v1.20.11 场景9：测试Agent通过`tf-test-implement --select`选择版本、建立唯一测试责任；测试实施从闭合`版本.用例清单`补齐run并执行第5灯；测试实施不封版。

## 范围

- 测试Agent选版：放进`tf-test-implement --select`模式，不拆新技能；只写测试责任委派，不写节点、不封版、不改测试版本号。
- 选版条件：版本`planned`、前四灯`done`、尚未选择测试Agent（或同一Agent幂等）、测试Agent有效入口且完成联测、非开发主体/开发贡献者；换测试Agent拒绝。
- run生成：受管版本执行`tf-test-implement`前，由已选测试Agent调用`test-runs`，从闭合`版本.用例清单`补齐`<版本>--<用例>`的run（state=todo），追加`版本.测试用例`；幂等、不派生case、不改清单。
- 执行：校验测试Agent已选后，沿用现有执行记录写入（state/result/evidence/time/executor）、全部done推进第5灯；**测试实施不封版**。
- 封版口径不动：现有073“一次封版”语义为测试交付封存（四灯时受管且已选测试Agent才触发），真实封版/发布留后续；已封版交付沿用075用户实测/journey。
- 测试失败登记bug、测试验收（场景10）不在本版。

## User Scenarios & Testing

### User Story 1 - 测试Agent选版 (Priority: P1)

1. **Given** 版本前四灯done且测试Agent完成联测，**When** 测试Agent执行`tf-test-implement --version X --select --apply`，**Then** 写入唯一测试责任委派，不写节点、不封版、不改测试版本号
2. **Given** 版本前四灯未done或非planned，**When** 测试Agent选版，**Then** 拒绝并说明条件
3. **Given** 开发Agent或已参与开发的测试Agent，**When** 尝试选版，**Then** 拒绝（非测试角色/同版自验）
4. **Given** 同一测试Agent重复选版，**When** 再次执行，**Then** 幂等返回已存在；已有其他测试Agent时拒绝换人

### User Story 2 - 从闭合用例清单生成run (Priority: P1)

1. **Given** 已选测试Agent且`版本.用例清单`非空，**When** 执行`tf-test-implement`，**Then** 为首条执行自动补齐缺失run（`<版本>--<用例>`，state=todo）并追加`版本.测试用例`
2. **Given** run已存在，**When** 再次执行准备，**Then** 幂等不重复建run、不重复追加
3. **Given** 尚未选测试Agent或调用者不是已选测试Agent，**When** 生成run，**Then** 拒绝
4. **Given** 用例清单为空或引用不存在用例，**When** 生成run，**Then** 按闭合清单语义处理/拒绝并指出问题

### User Story 3 - 测试实施执行与第五灯 (Priority: P1)

1. **Given** 测试Agent已选且run已生成，**When** 用`--case`或`--all-pending`写入结果/证据，**Then** 就地更新run；pass必须有证据
2. **Given** 本版全部run执行状态done，**When** 推进节点，**Then** 写`ver.测试=done`并回读
3. **Given** 受管版本尚未选测试Agent，**When** 直接执行测试实施，**Then** 拒绝并提示先`--select`
4. **Given** 测试实施/选版/run生成，**When** 完成，**Then** 不封版、不创建交付、不改测试验收

## Functional Requirements

- **FR-001**: `tf-test-implement --select`MUST作为测试Agent选版入口；只写测试责任委派，不写版本节点、不封版、不改测试版本号/用例清单。
- **FR-002**: 选版MUST校验：调用者Key绑定项目、项目名册`role=test`、唯一有效入口、已完成联测；版本存在、`planned`、前四灯done、测试/测试验收todo、未封存/发布；调用者不得是开发主体或本版开发贡献者。
- **FR-003**: 选版MUST保持唯一测试责任：同一Agent重复选版幂等；已有其他测试Agent拒绝换人。
- **FR-004**: 受管版本测试实施前MUST校验已选测试Agent且委派`effective`；未选/非当前测试Agent拒绝。
- **FR-005**: 受管版本测试实施前MUST从闭合`版本.用例清单`补齐缺失run（id=`<版本>--<用例>`，state=todo，用例号/用例关系正确）并追加`版本.测试用例`；已有run保留；幂等；不派生case、不改清单；清单引用不存在用例拒绝。
- **FR-006**: 测试实施沿用执行记录写入与第5灯推进；pass必须有证据；失败/阻塞/跳过记录可带原因；测试实施不封版、不创建交付、不改测试验收。
- **FR-007**: 现有073封版/075 journey/076后继流程MUST保持；选版/test-runs不触发封版；旧/未受管项目测试实施保持原有run清单行为。
- **FR-008**: 规则/技能说明/文档同步；090-AR与v1.20.11登记到8090（第一灯），不部署。

## Edge Cases

- 旧版本已有run（v1.20.4-7）：manifest与run并存时保留已有run，补齐缺失；不在清单内的已有run报告extra不删除。
- 受管版本无`用例清单`字段：拒绝并提示迁移/字段问题。
- 选版时版本已封存/发布或已进入测试/测试验收：拒绝。
- 测试阶段中途重复执行：选版幂等、run生成幂等、执行记录就地更新。
- 旧/未受管项目：没有受管委派视图，不强制`--select`，保持原有测试执行行为。
- `--select --dry-run`：只做本地前置检查，不写委派；`--select`与执行参数同用拒绝。

## Success Criteria

- **SC-001**: 前四灯done的版本可由联测测试Agent选版；唯一测试责任；开发/贡献者不能选版，不封版不写节点。
- **SC-002**: 测试实施首次执行从闭合用例清单补齐run并追加版本测试用例；重复执行幂等；未选测试Agent拒绝。
- **SC-003**: run执行/结果/证据/第5灯沿用既有语义；测试实施不封版；封版/journey流程不受影响。
- **SC-004**: 后端领域命令、技能、规则P23/P24、090-AR/v1.20.11登记与文档同步；全量测试通过。

## Deferred Rules

- 场景10：测试验收只看测试、失败用例确认后由`tf-register`登记bug、测试验收`failed`。
- 测试交付封存的语义重命名/位置调整（073 vs 测试域通过后封版）另行设计。
- 部署新后端与统一测试。

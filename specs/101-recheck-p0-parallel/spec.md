# Feature Specification: 复评P0并行批（R04预览等待、R05确认失效与同批追加、R07混合版逐项校验）

**Feature Branch**: `101-recheck-p0-parallel`

**Created**: 2026-12-18

**Status**: Draft

**Input**: `docs/v1.20.x/consistency-recheck-2026-12-18.md` P0并行项 R04/R05/R07（T06/T07/T08/T09）。

## 范围

- **R04**：`tf-dev-plan`对新需求等待确认预览、已提交、失败返回明确状态；等待确认时即使带`--to 2/4`也不得执行后续内部技能（保持②和设计清单原值）；`--new-requirement`只接受需求类型，缺陷走`--bug`/既有登记路径；预览前后六表/灯位/子进程零变化。
- **R05**：`tf-register`确认单绑定目标行预览时的原值摘要（baseline）；目标行在预览后发生变化时旧确认失效、保留中间值、不写入；`apply_plan`在批写前再次核对当前行摘要（事务内校验另以批写前无变化为准）；同一批对同一目标重复追加预先拒绝并零写入（不丢A或B）。
- **R07**：`tf-dev-plan`对混合版本逐类检查本版缺陷复现证据（不因有规格/变更而跳过缺陷）；`tf-dev-implement`混合/纯修复/纯变更等所有范围都逐项检查缺陷/变更证据（单测结果`fail`、剩余事项未清、无依据不修复等不得被项目级测试成功覆盖）；先收集全部缺项再写状态；保留有依据的na关闭；④校验不再对旧约误放宽`verifying`（仅匹配旧约兼容）。
- 不处理R08/R09与P1/P2；不改`docs/RULES_v2.md`评审稿。

## User Scenarios & Testing

### User Story 1 - 预览等待确认不得推进后续灯位（R04）

1. **Given** 已完成①且`--new-requirement`未确认，**When** 执行`tf-dev-plan --to 2`（无`--apply`或`--apply`无`--confirm`），**Then** 返回等待确认/preview，②保持`todo`、设计清单不变、不调用内部技能
2. **Given** `--new-requirement`输入包含bug类型，**When** 解析参数，**Then** 明确拒绝并提示用`--bug`或`tf-register`，零写入
3. **Given** 已确认并提交，**When** 带匹配`--confirm`执行`--to 2/4`，**Then** 范围回读成功后才按顺序执行后续灯位；错误确认/失败即停

### User Story 2 - 确认单绑定行基线且同批同目标追加原子（R05）

1. **Given** 需求in_place条款预览后，另一确认先把条款改为中间值，**When** 使用旧确认提交，**Then** 拒绝，保留中间值，不改写
2. **Given** 同一批对同一缺陷追加两条证据A、B，**When** 预览/提交，**Then** 预先拒绝并零写入（原证据不变），不出现只保留B丢失A
3. **Given** 不同目标批量登记且一项非法，**When** 预览/提交，**Then** 整批预检失败/零写入；旧确认不匹配当前清单时拒绝；同确认重放安全

### User Story 3 - 混合版本逐项校验缺陷证据与单测（R07）

1. **Given** 混合版本含规格与缺陷（缺陷缺复现证据），**When** 执行`tf-dev-plan`推进①，**Then** 拒绝并指出缺复现证据的缺陷，不因有规格跳过
2. **Given** 混合版本含规格及单项单测失败、有剩余事项的缺陷，**When** 执行`tf-dev-implement --apply --test-cmd true`，**Then** 拒绝且缺陷保持open/单测fail/剩余事项不变，不写closed/pass/清空
3. **Given** 混合版本中多项存在缺项，**When** 执行`tf-dev-implement`，**Then** 收集全部缺项后停止、零写状态；有依据的`na`且剩余事项非空可保留；正常全部满足时按既有流程写closed/passed

## Functional Requirements

- **FR-001**: `_register_new_requirements`等待用户确认时MUST设置明确等待标记并调用`report.finish("preview")`/等价状态；`tf-dev-plan main`MUST在等待确认/失败时立即返回，`--to 2/4`MUST NOT调用任何内部技能或改变灯位/清单。
- **FR-002**: `--new-requirement`MUST只接受需求类型（requirement/req/需求或缺省且含clause）；出现bug类型/明确缺陷字段MUST拒绝并提示`--bug`/`tf-register`，零写入。
- **FR-003**: `tf-register`对既有目标行（in_place需求、追加bugs）MUST把预览时原值摘要写入确认单/计划；`apply_plan`批写前MUST重读目标行核对摘要，不一致时拒绝且零写入；确认单所含基线/内容变化时确认号变化。
- **FR-004**: `tf-register`同一批若多次更新同一目标行（如两条追加同一缺陷证据）MUST在预览预检阶段拒绝整批并零写入；不得先提交再回读发现丢失。
- **FR-005**: `tf-dev-plan`对混合/纯缺陷/纯变更/纯规格版本MUST逐类检查本版缺陷复现证据；任何存在缺陷且证据为空MUST拒绝①，不因版本含规格/变更跳过。
- **FR-006**: `tf-dev-implement`写三类状态前MUST逐项校验：缺陷不得以`单测结果=fail`、无可测依据的`na`、未清剩余事项等被写closed/pass；变更单未`passed`/证据不足不得被写passed；先收集全部缺项再写，任何缺项MUST零写状态并失败；`na`有剩余事项依据的关闭保留。
- **FR-007**: ④检查旧约`verifying`例外仅用于旧契约兼容；新约不因`verifying`放行；现有正常流程（全部已满足）行为不变；新增回归覆盖T06–T09。

## Edge Cases

- `--new-requirement`等待确认后再次运行同样的预览：确认号稳定，仍不推进灯位；带错误`--confirm`报确认号不一致且零写入。
- 旧确认与当前清单不一致但目标行未变：确认号校验拒绝；目标行已变：基线校验/确认号校验拒绝并保留中间值。
- 同一批两条追加不同缺陷：允许；同目标重复：拒绝整批。
- 有依据的`na`关闭（剩余事项写明原因）与`fail`/空单测/未清剩余事项区分；无规格纯修复版仍要求缺陷已进入修复且单测收口。
- 旧项目缺`单测结果`/`剩余事项`字段时按字段存在性兼容，不凭缺失字段强行判失败。

## Success Criteria

- **SC-001**: T06–T09全部转绿；预览等待/错误确认/bug类型输入/旧确认/同批重复/混合版单项失败均有回归。
- **SC-002**: 正常路径（确认后执行、不同目标批量、单测通过且证据齐备的混合版）不回归。
- **SC-003**: 后端全量通过；`v1.20.23`前四灯与部署记录。

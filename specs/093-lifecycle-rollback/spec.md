# Feature Specification: 解除需求关联、拆分确认与退回第2灯

**Feature Branch**: `093-lifecycle-rollback`

**Created**: 2026-12-17

**Status**: Draft

**Input**: v1.20.14 场景13：`tf-lifecycle`新增`unlink`；`split`经`tf-register`子函数校验/预览确认后原子写入；`split`/`unlink`/`drop`对活动未封版版本自动退回第2灯；保留用例/清单/run/测试版本号/缺陷；不回滚三类状态；`cleanup`不退灯。

## 范围

- `unlink`：`tf-lifecycle --version V --action unlink --spec R`，从版本`独立需求管理`摘除R；需求行保留原状态，不置`dropped`；仅支持独立需求。
- `split`：不改版本关联；经`tf-register.build_plan`校验/预览（承接需求登记项+拆分记录一张确认单），`--apply --confirm <id>`后由后端一次事务创建承接需求+写拆分记录+活动版本退第2灯；承接需求支持`--clause`/`--dir`，缺省自动生成“承接 X 拆分移交：clauses”。
- 退回第2灯：重置`测试设计`/`开发`/`开发验收`/`测试`/`测试验收`→`todo`，`版本需求设计`保持`done`；允许窗口`planned`、未封版、`测试`/`测试验收`均`todo`、`开发验收`∈{`todo`,`doing`,`failed`}；已封版/已发布/测试已开始/开发验收done拒绝。
- 保留：用例行、`版本.用例清单`、`版本.测试用例`(run)及结果、`测试版本号`、缺陷关联；不回滚三类状态（验收accepted/依赖passed/bug closed）。
- `drop`：受影响的活动未封版版本同步退第2灯；`cleanup`只去重、不退灯。
- 不部署；新后端路由/校验需后续部署到8090才能线上执行。

## User Scenarios & Testing

### User Story 1 - 解除需求关联 (Priority: P1)

1. **Given** 版本planned未封版且持有需求R、开发验收非done、测试todo，**When** `tf-lifecycle --version V --action unlink --spec R --apply`，**Then** R从版本独立需求管理摘除，版本第2-6灯todo，第1灯保持done
2. **Given** 需求R已挂版本，**When** unlink，**Then** 需求行保留原验收状态，不置dropped、不删行
3. **Given** 开发验收done、测试已开始、已封版或已发布版本，**When** unlink，**Then** 拒绝且零写入
4. **Given** 未带`--apply`或`--dry-run`，**When** unlink，**Then** 只预览不写

### User Story 2 - split确认与原子写入 (Priority: P1)

1. **Given** 未accepted的原需求，**When** `tf-lifecycle --action split --spec X --to Y --clauses ...`预览，**Then** 输出承接需求+拆分记录确认单和确认号，不写任何行
2. **Given** 确认号匹配，**When** `--apply --confirm <id>`，**Then** 后端一次事务创建承接需求、写拆分记录、活动版本退第2灯；失败整批回滚
3. **Given** 缺确认号/确认号不一致/目标已存在/原需求已accepted，**When** 执行，**Then** 拒绝且零写入
4. **Given** `--clause`/`--dir`，**When** split确认写入，**Then** 承接需求条款/规格目录按参数写入；未给则自动生成“承接 X 拆分移交：clauses”

### User Story 3 - 退灯边界、保留与drop/cleanup (Priority: P1)

1. **Given** 活动版本持有原需求，**When** split成功，**Then** 该版本第2-6灯todo、第1灯done、版本关联不变
2. **Given** 退灯，**When** 检查版本与关联表，**Then** 用例/用例清单/run及结果/测试版本号/缺陷关联保留；验收accepted/依赖passed/bug closed不回滚
3. **Given** 活动未封版版本持有需求，**When** drop，**Then** 需求置dropped并同步退第2灯；`cleanup`只去重、不退灯
4. **Given** 原需求不在指定版本中，**When** split，**Then** 不触发退灯但仍可完成拆分（版本存在且合法）
5. **Given** 非活动/已封版版本，**When** split/drop，**Then** 拒绝自动退灯、整次动作零写入

## Functional Requirements

- **FR-001**: `tf-lifecycle`MUST新增`unlink`：`--version V --spec R`；只从该版本`独立需求管理`摘除R；需求行状态/值保留，不置dropped；仅支持独立需求。
- **FR-002**: `tf-lifecycle`MUST支持`--action split`的确认流：用`tf-register.build_plan`校验承接需求并生成含“承接需求登记项+拆分记录”的确认单；`--apply`必须带匹配`--confirm`；缺号/不匹配拒绝零写入。
- **FR-003**: split确认后MUST由后端一次事务完成：校验/创建承接需求（使用tf-register计划值）、写原需求拆分记录、活动版本退第2灯；任一步失败整批回滚；`split`不改版本关联。
- **FR-004**: split承接需求MUST支持可选`--clause`、`--dir`；未给clause时自动生成`承接 <原编号> 拆分移交：<clauses>`；承接需求由tf-register计划校验必填/枚举/阶段默认值。
- **FR-005**: `unlink`/`split`/`drop`对活动未封版版本MUST退第2灯：`测试设计`/`开发`/`开发验收`/`测试`/`测试验收`→`todo`，`版本需求设计`保持`done`；允许窗口`planned`、未封版、`测试`/`测试验收`todo、`开发验收`∈{todo,doing,failed}。
- **FR-006**: 退灯MUST保留用例、版本用例清单、run及结果、测试版本号、缺陷关联；MUST NOT回滚验收accepted/依赖passed/bug closed；`cleanup`MUST NOT退灯。
- **FR-007**: 已发布/已封版/测试已开始/开发验收done版本MUST拒绝自动退灯，整次动作零写入；drop对受影响版本同样校验。
- **FR-008**: 规则P28/P29、技能说明、模板/台账/测试同步；093-AR与v1.20.14登记到8090第一灯，不部署。

## Edge Cases

- 原需求不在split指定版本中：不退灯，仍完成拆分（版本需存在）；split不改版本关系。
- 版本表无六节点结构（旧项目）：不做退灯，仅执行摘除/拆分（兼容）。
- `drop`影响多个版本：对每个满足窗口的活动版本退第2灯；不满足窗口则整次拒绝。
- 已封版版本（有delivery）：拒绝关闭/退灯/摘除。
- split预览后看板变化（目标已存在/原需求已accepted）：build_plan预检失败，确认号失效。
- `--confirm`与`--clause`/`--dir`变化：确认号重新生成，旧号拒绝。
- 退灯窗口内版本第2-6灯已部分todo：只重置非todo项，仍成功并保留其余数据。

## Success Criteria

- **SC-001**: `unlink`摘需求保留需求行与证据；活动版本退第2灯，非窗口拒绝。
- **SC-002**: `split`预览不写；确认后一次原子写入承接需求+拆分记录+退灯；确认号/目标/acceptance校验有效；不改版本关联。
- **SC-003**: 退灯保留用例/清单/run/测试版本号/缺陷，不回滚三类状态；drop退灯、cleanup不退灯；封版/已发布拒绝。
- **SC-004**: 规则P28/P29、文档/测试/规格同步；093-AR/v1.20.14第一灯登记。

## Deferred Rules

- 场景2延后项（bug默认发现版本/最后一灯转红/版本废弃）单独一版。
- 新后端的部署与统一测试（8090新镜像、8091升级）。

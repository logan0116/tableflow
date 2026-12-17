# Feature Specification: 三类状态写入职责与执行2/4灯快捷编排

**Feature Branch**: `089-dev-status-and-shortcuts`

**Created**: 2026-12-17

**Status**: Draft

**Input**: v1.20.10，合并场景6/7/8：`tf-dev-implement`统一写三类状态；`tf-dev-check`只检查未完成项、发布测试版本并闭合版本用例清单；`tf-dev-plan`支持执行2灯/4灯快捷编排。发布链路不再代关bug。

## 范围

- 场景6：`tf-dev-implement`在开发收口写：版本独立需求`验收状态=accepted`、依赖需求`回归状态=passed`、版本`关联的已知bug`的`状态=closed`+`解决版本号=[版本]`（清空剩余事项）。
- 场景7：`tf-dev-check`只校验三类状态/规格完备/用例清单闭合，不再写独立需求验收状态；保留第四灯职责——发布测试版本（写`测试版本号`）并校验/闭合`版本.用例清单`。
- 场景8：`tf-dev-plan --to 2`在完成第1灯后内部调用`tf-test-plan`；`--to 4`依次内部调用`tf-test-plan`→`tf-dev-implement`→`tf-dev-check`；同一开发主体/Key，前四灯归开发主体；`tf-test-plan`角色标注改为软件开发。
- 发布链路`successor_flow`不再在发布时关闭bug；bug关闭由开发实施写入。

**不在本版**：

- 场景11（执行2灯并连带测试验收）/测试Agent选择/测试实施。
- 场景13/14的退灯与开发验收失败回写（需要时另做）。
- 部署镜像；测试阶段run生成。
- 改变前四灯权限映射（仍归本版开发主体）。

## User Scenarios & Testing

### User Story 1 - 开发实施写三类状态 (Priority: P1)

1. **Given** 版本规格全部开发完成且单测通过，**When** `tf-dev-implement`收口，**Then** 本版规格`验收状态=accepted`
2. **Given** 版本关联依赖需求，**When** 开发收口，**Then** 本版依赖需求`回归状态=passed`
3. **Given** 版本关联已知bug，**When** 开发收口，**Then** 缺陷`状态=closed`、`解决版本号=[本版]`、剩余事项清空
4. **Given** `--dry-run`/`--plan-only`，**When** 运行开发实施，**Then** 三类状态不写（dry-run只预览；plan-only只做计划/任务）

### User Story 2 - 开发验收只校验并发布测试包 (Priority: P1)

1. **Given** 本版规格验收状态不是`accepted`，**When** `tf-dev-check`执行，**Then** 拒绝且不代写状态
2. **Given** 依赖需求非`passed`或已知bug非`closed`，**When** `tf-dev-check`执行，**Then** 拒绝并列出未完成项
3. **Given** 全部检查通过且用例清单完整，**When** `tf-dev-check`通过，**Then** 写`测试版本号=vXtest`、`开发验收=done`并闭合`版本.用例清单`
4. **Given** 发布链路后继版本发布，**When** 发布完成，**Then** 不再代替写bug关闭/解决版本

### User Story 3 - tf-dev-plan执行2灯/4灯 (Priority: P1)

1. **Given** `tf-dev-plan --to 2`，**When** 第1灯完成，**Then** 内部调用`tf-test-plan`完成第2灯（同一开发主体/Key）
2. **Given** `tf-dev-plan --to 4`，**When** 执行，**Then** 内部依次调用`tf-test-plan`/`tf-dev-implement`/`tf-dev-check`完成前四灯
3. **Given** 中间任一灯失败，**When** 快捷编排执行，**Then** 立即停止并报告失败，不继续后续灯位
4. **Given** `--dry-run`或`--no-stage`，**When** 指定`--to 2/4`，**Then** dry-run只预览不调用；`--no-stage`与`--to`同时使用拒绝
5. **Given** `tf-test-plan`运行，**When** 报告角色，**Then** 标注软件开发（前四灯归开发主体）


### User Story 4 - 开发验收失败退回开发 (Priority: P1，场景14)

1. **Given** 开发验收业务校验不通过（规格/依赖/bug/用例清单等），**When** `tf-dev-check`运行，**Then** 写`开发验收=failed`，后端联动把`开发`退回`doing`；不回滚三类状态
2. **Given** `--dry-run`或`--no-stage`或版本已`开发验收=done`或非`planned`，**When** 校验失败，**Then** 不写`failed`、不回退
3. **Given** 封版预检失败（缺构建回执/归档/摘要），**When** 开发验收阶段，**Then** 不写`failed`（保持原节点），只报失败
4. **Given** `--to 4`快捷编排在第4灯失败，**When** 回退发生，**Then** 停止编排并报告失败，已完成的第1-3灯保留

## Functional Requirements

- **FR-001**: `tf-dev-implement`开发收口MUST写本版规格`验收状态=accepted`（`--spec`子集写已处理规格）。
- **FR-002**: `tf-dev-implement`全量收口MUST写本版依赖需求`回归状态=passed`、已知bug`状态=closed`、`解决版本号=[版本]`并清空剩余事项。
- **FR-003**: `tf-dev-implement`的`--dry-run`/`--plan-only`MUST不写三类状态。
- **FR-004**: `tf-dev-check`MUST只校验不再写三类状态；规格验收状态非`accepted`、依赖非`passed`、bug非`closed`均列为未完成项并拒绝。
- **FR-005**: `tf-dev-check`通过时MUST保留第四灯职责：发布测试版本（写`测试版本号`）、校验并闭合`版本.用例清单`、写`开发验收=done`。
- **FR-006**: 发布链路MUST不再代写bug关闭/解决版本；bug关闭由`tf-dev-implement`负责。
- **FR-007**: `tf-dev-plan --to 2`MUST在成功完成第1灯后内部调用`tf-test-plan`；`--to 4`MUST依次调用`tf-test-plan`→`tf-dev-implement`→`tf-dev-check`；内部调用使用同一开发身份/Key，失败即停。
- **FR-008**: `tf-dev-plan --to 2/4`与`--dry-run`同用只预览不调用；与`--no-stage`同用拒绝；`tf-test-plan`角色标注改为软件开发。
- **FR-009**: `tf-dev-check`业务校验失败且版本`planned`、未`done`、非dry-run/no-stage时MUST写`开发验收=failed`，由后端联动`开发=doing`；MUST NOT回滚三类状态；封版预检失败MUST保持原节点。
- **FR-010**: `tf-dev-plan --to 4`MUST透传封版参数（`--seal`/构建回执/制品/源码/配置契约/操作号/期望修订）；空版本或未挂范围MUST拒绝`--to 2/4`；目标灯已done时MUST跳过对应内部调用保持幂等。
- **FR-011**: `tf-dev-implement`关闭已知bug时MUST同时写`单测结果=pass`（字段存在时）；`tf-dev-check`文档/规则与后继发布文档MUST清理旧“代写accepted/发布关bug”表述。

## Edge Cases

- 规格子集`--spec`：只写已处理规格的验收状态，不写版本级依赖/bug、不推进版本节点。
- 依赖/bug已是目标状态：幂等跳过写入并报告。
- bug状态为open且无spec的纯修复版：开发实施仍按既有前置检查拒绝收口（先进入修复）。
- 快捷编排中间灯失败：已完成的灯保留，停止后续，不伪造成功。
- 受管项目需要封版的版本，`--to 4`由`tf-dev-check`走既有封版流程；缺构建回执时第4灯失败并停止。
- 旧后端/缺`解决版本号`字段：写状态时跳过该字段（新契约项目字段齐全）。

- 业务失败写`failed`后重跑`tf-dev-implement`成功，再跑`tf-dev-check`可重新通过（状态可重新写）；若重跑失败，`开发`停在`doing`、第4灯`failed`。
- 已封版/已发布版本业务再校验失败：不写`failed`不回退，直接报错。

## Success Criteria

- **SC-001**: 开发实施收口后独立需求accepted、依赖passed、已知bug closed+解决版本；dev-check只校验不写。
- **SC-002**: dev-check通过仍发布测试版本并闭合`版本.用例清单`；发布链路不代关bug。
- **SC-003**: `tf-dev-plan --to 2/4`同身份内部编排前四灯；失败即停；dry-run/no-stage边界正确。
- **SC-004**: 场景14业务失败写`failed`并退回开发，dry-run/seal预检/已封版不回退，三类状态不自动回滚；
- **SC-005**: `--to 4`封版参数透传、空版本拒绝、已完成灯跳过；bug关闭带`单测结果=pass`；旧文档表述清理；
- **SC-006**: 规格/计划/任务、技能说明、测试、规则与文档同步；089-AR/v1.20.10登记到8090。

## Deferred Rules

- 场景13（需求拆分/放弃/解除关联+退回第二灯）：后续单独版本。
- 场景2延后项（bug默认发现版本/最后一灯转红/版本废弃）：单独一版。
- 测试实现两灯（test implement）：测试域，后续推进。
- 测试阶段run生成、test-check清理、测试Agent选择：测试域后续推进。

## Key Entities

版本、独立规格需求、依赖变更需求、缺陷、`tf-dev-implement`、`tf-dev-check`、`tf-test-plan`、`tf-dev-plan`、执行2/4灯、测试版本号、`版本.用例清单`。

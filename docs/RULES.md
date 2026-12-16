# TableFlow 规则总集（唯一标准）

**版本**：v0.1　**生效日期**：2026-12-17　**维护**：每次规则变更先改本文件，再同步实现、契约、协议、技能和测试。

> **唯一标准声明**：除《TableFlow宪法》外，本文件是TableFlow全部产品、流程、契约、协议和技能执行规则的唯一汇集与唯一标准。其他文档、规格、契约、协议、代码注释、技能说明与本文冲突时，以本文为准；其他文件中残留的规则表述从此只作为历史材料或技术实现定义，不再具有独立标准地位。
>
> **上位约束**：宪法是最高治理约束；本文服从宪法，不重述其全文。涉及产品边界、开发过程和验收原则时，以[宪法](../.specify/memory/constitution.md)为准。
>
> **未决事项**：尚未确认、仍在讨论的问题不是规则，本文不为它们背书；它们记录在[open-issues](v1.20.x/open-issues.md)和[14场景台账](v1.20.x/14-scenarios.md)。
>
> **实现关系**：`rules.py`、`rules.md`、`board@5.yaml`、`board@6.yaml`、`protocol@2`/`protocol@3`、技能脚本和测试是实现/机器可读载体；它们必须实现本文，凡是与本文不一致的，按本文修实现，不得用实现反推标准。
>
> **收录范围**：本文件收录全部跨需求、受管、契约、协议、流程和技能执行规则，以及已确认的待生效规则；单份规格中的验收场景和单个需求的验收细节属于需求规格，不在本文逐条抄录，但不得与本文件冲突。

## 0. 规则编号与状态

| 状态 | 含义 |
|---|---|
| 现行 | 当前生效；按对应适用范围执行 |
| 待生效 | 用户已确认，但尚未在代码/契约中实现；实现后转为现行 |
| 过渡 | 只对旧项目/旧版本有效，新项目不得使用；随迁移删除 |
| 废止 | 不得再使用；等待代码/文档清理 |

编号规则：`C/L/S/D/P`沿用`rules.py`；`B5.<key>`是board@5契约规则；`B6.<id>`是board@6规则；`P2-xxx`是protocol@2规则；`P3-xx`是protocol@3规则；`T-xx`是已确认待生效规则。

## 1. 上位宪法（摘要，不得与本文件冲突）

宪法是最高治理文件；以下只摘录原则标题与边界，完整条款以[宪法原文](../.specify/memory/constitution.md)为准。

| 原则 | 约束摘要 |
|---|---|
| I 人只读、Agent读写 | 业务表行数据人只读、Agent经写接口读写；078项目级配置管理按管理口令例外；写审计与业务变更同事务；管理通道不得写业务事实。 |
| II 无读缓存 | 每次现拉数据；禁止服务端缓存、CDN缓存和前端持久化业务数据；SQLite是唯一数据源。 |
| III Schema驱动渲染 | 前端按字段type通用渲染；不得硬编码业务列；只读筛选、专用只读视图按例外执行。 |
| IV DOM表格与滚动性能 | 表格和工作图用DOM/SVG，禁止canvas/WebGL自绘和受禁表格库。 |
| V 固定技术栈与依赖治理 | FastAPI+SQLite(WAL)+React+Vite+TS；禁止桌面壳、额外存储/缓存；制品归档在`release/`。 |
| VI 中文单语界面 | 界面全中文，不引入i18n框架。 |
| VII 边界收敛 | 非目标和超范围能力须先改宪法/spec；禁止占位、死代码、隐藏开关提前存在。 |
| VIII 执行主体、职责与凭据 | 主体与凭据分离；受管项目拒绝旧标签回退；同版开发主体不得验收本版；隔离至少核验凭据/进程/数据。 |
| IX 冻结原件、只追加事实 | 每个正式版本最多一份交付；封版事务；封版后原件不可变；只追加事实；失败版不得转绿。 |
| X 必测用户旅程与证据 | 必验用户旅程必须有真实入口实测；空集/跳过/工具模拟/重复跑不能代替；证据定位到断言与交付身份。 |
| XI 写协议不变量 | 稳定操作号与预期修订；未知先对账；跨资源一致性由服务端领域命令保证；三态稳定。 |
| XII 受管新约与旧约并存 | 新约按项目启用；同项目同一交付不能两套资格；旧事实按旧规则读出；受管对象拒绝旧写入口。 |

**宪法非目标**：多用户协作编辑、用户可编辑公式/表达式引擎、跨表任意聚合/任意join、其他视图形态、面向人的字段/行权限矩阵、看板内附件/富文本（看板外本地制品归档已放行）、Electron或桌面壳、移动端适配、从原平台导入存量数据。完整清单与例外以宪法为准。

## 2. 规则索引

按来源完整收录，含别名与待生效条目：规则注册表24条、board@6新约14条、board@5基础72条、protocol@3新约26条、protocol@2旧约46条、待生效待办12条。

| 章节 | 内容 | 适用范围 |
|---|---|---|
| 3 | 规则注册表：需求/变更/阶段/版本/六节点/登记 | 新约与旧项目通用（另有说明除外） |
| 4 | 契约规则：board@6新约增量 + board@5基础规则 | board@6新项目；board@5旧项目及新项目继承 |
| 5 | 协议规则：protocol@3 + protocol@2 | protocol@3新项目；protocol@2旧项目过渡 |
| 6 | 已确认待生效规则（`T-xx`） | 按对应版本落地后生效；当前不得误称已实现 |
| 7 | 旧项目过渡与废止规则 | 旧项目过渡；新项目不得使用 |
| 8 | 维护、来源对照与变更纪律 | 全部 |

## 3. 规则注册表（C/L/S/D/P）

来源：[`backend/src/tableflow/rules.py`](../backend/src/tableflow/rules.py)，当前24条；以下逐条保留编号、判定式、执行方和反例。

| 编号 | 规则 | 判定式 | 执行方 | 实现 | 反例 |
|---|---|---|---|---|---|
| C1 | **独立需求跨版本唯一**：同一独立需求在所有版本的「独立需求管理」中最多出现一次。 | `count({ver \| spec_id ∈ ver.specs}) ≤ 1` | engine | `board_rules._validate_version_row / _check_once` | 026-AR 已属 v0.7.1，再把它加入 v0.8.0 的独立需求管理 |
| C2 | **依赖需求跨版本唯一**：同一依赖需求在所有版本的「依赖需求管理」中最多出现一次。 | `count({ver \| dep_id ∈ ver.changes}) ≤ 1` | engine | `board_rules._validate_version_row / _check_once` | DEP-06-BR 已属 v0.7.3，再把它加入另一个版本 |
| C3 | **依赖需求不早于其独立需求**：依赖需求所在版本不得早于其关联的任一独立需求所在版本；允许同版本。 | `ver(dep) ≥ max(ver(indep) \| indep ∈ dep.specs)` | engine | `board_rules._check_dep_after_spec` | 026-AR 交付于 v0.7.1，把关联它的依赖需求挂到 v0.7.0 |
| C4 | **依赖需求只关联已验收的规格**：依赖需求的前提是目标规格已 accepted；未验收时按 in_place 直接改规格。 | `∀spec ∈ dep.specs: spec.acceptance == accepted` | engine | `spec_lifecycle._validate_dep` | 034-AR 仍是 pending，为它新开一条依赖需求 |
| L1 | **dropped 是终态**：已放弃的独立需求不得改回 pending/accepted/rejected。 | `previous.acceptance == dropped ⇒ merged.acceptance == dropped` | engine | `spec_lifecycle._validate_indep` | 034-AR 已 dropped，再把它改成 accepted |
| L2 | **放弃须写理由与时间**：置 dropped 时必须同时给出放弃理由与放弃时间。 | `merged.acceptance == dropped ⇒ 放弃理由 ≠ '' ∧ 放弃时间 ≠ null` | engine | `spec_lifecycle._validate_indep` | 只把验收状态改成 dropped，不给理由和时间 |
| L3 | **放弃前须摘除版本关联**：仍在某个版本里的独立需求不能直接放弃。 | `merged.acceptance == dropped ⇒ {ver \| spec ∈ ver.specs} == ∅` | engine | `spec_lifecycle._versions_holding` | 034-AR 还挂在 v0.8.0，就直接置 dropped |
| L4 | **已放弃的需求不得挂版本**：dropped 的独立需求不能再加入任何版本。 | `merged.acceptance == dropped ⇒ spec ∉ ver.specs` | engine | `spec_lifecycle._validate_version` | 把已 dropped 的 034-AR 加入 v0.8.0 |
| L5 | **已放弃的规格不得新开依赖需求**：能力未建立时没有可修改的对象，要重做请新建独立需求。 | `∀spec ∈ dep.specs: spec.acceptance ≠ dropped` | engine | `spec_lifecycle._validate_dep` | 为已 dropped 的 034-AR 新建 DEP-09-BR |
| L6 | **拆分只在未验收时允许**：已 accepted 的需求不接受拆分，范围变化走依赖需求。 | `拆分记录 ≠ '' ∧ previous ≠ '' ⇒ merged.acceptance ≠ accepted` | engine | `spec_lifecycle._validate_indep` | 036-AR 已 accepted，还给它写拆分记录 |
| S1 | **阶段置 done 须有证据**：阶段状态从非 done 变为 done 时，阶段证据必须有对应的非空行。 | `merged.stage[k] == done ∧ previous.stage[k] ≠ done ⇒ evidence[k] ≠ ''` | engine | `stage_evidence.validate_row_write` | speckit-plan状态 从 todo 改为 done，阶段证据里没有 plan= 开头的行 |
| S2 | **复用产物的来源版本必须有效**：复用既有产物时，证据必须写明来源版本，且来源版本必须等于当前宪法版本；不存在重新确认豁免。 | `evidence[k].startswith('reused:') ⇒ @<version> == 宪法版本` | engine | `stage_evidence._check_reuse` | 宪法版本已升到 v2，证据仍写 reused:.specify/memory/constitution.md@v1 |
| D1 | **回归置 passed 须完成完整变更**：受影响条款、一致性检查、集成验收三项都必须非空。 | `merged.regress == passed ∧ previous.regress ≠ passed ⇒ 三项均非空` | engine | `change_flow.validate_row_write` | DEP-A 从 doing 改成 passed，三项流程字段全空 |
| D2 | **规格修订 not_needed 须写判定依据**：声明本次改动不产生规格内容变化时，必须写明依据。 | `merged.spec_revision == not_needed ∧ previous ≠ not_needed ⇒ 证据 ≠ ''` | engine | `change_flow.validate_row_write` | 规格修订选 not_needed，证据为空 |
| P1 | **Agent必须有设备归属**：项目层每个Agent必须归属一台存在的设备，不能悬空。 | `∀agent ∈ project.agents: agent.device_id ∈ project.devices` | engine | `init_flow.save_project_init` | 保存 agent-a 时省略 device_id |
| P2 | **受管试点创建阶段不要求项目默认对或联测**：新项目开启受管试点时，不再把项目默认开发/验收对、默认路径联测作为前提；这些条件留给版本层。 | `initialize(managed_pilot=true) ⇒ 不要求 defaults.dev/test ∧ 不要求 acknowledged drill` | engine | `init_flow.save_project_init` | 空项目没有项目默认对和联测记录，开启受管试点被拒 |
| P3 | **新项目onboard必须开启受管试点**：新项目通过onboard初始化团队后，项目必须处于受管试点模式。 | `onboard(project) ⇒ managed_pilot=true` | skill | `tf-init.cmd_onboard` | onboard 创建项目后 managed_pilot=false |
| P4 | **新项目至少一个开发Agent和一个测试Agent**：新项目团队必须同时具备开发角色和测试角色，才能进入后续版本流程。 | `onboard(project) ⇒ count(devAgents) ≥ 1 ∧ count(testAgents) ≥ 1` | skill | `tf-init._onboard_roster` | 名册只有开发Agent，没有测试Agent |
| P5 | **未联测Agent不得创建版本**：受管试点项目的版本创建者必须已有当前有效的Agent到平台连通性证明；旧项目已确认的收发演练按兼容口径视为联测证明。 | `managed_pilot ∧ create_version(agent) ⇒ current_connectivity(agent) ∨ legacy_acknowledged_drill(agent)` | engine | `init_flow.validate_version_write` | 新项目Agent没有连通性记录，直接创建版本 |
| P6 | **联测必须由Agent自己的项目Key发起**：连通性校验由项目Key识别Agent和入口，不能由管理员、另一个Agent或旧X-Agent-Id标签代发。 | `connectivity_check ⇒ key.auth_mode=key ∧ key.project_id=project ∧ key.subject_id ∈ project.agents ∧ entry.credential_ref=key.id` | engine | `init_flow.record_connectivity_check` | 用另一Agent的Key或旧X-Agent-Id标签记录连通性校验 |
| P7 | **需求登记不挂版本**：tf-register只登记独立需求或依赖需求本身；目标版本归属留给开发过程，登记动作不改版本关系。 | `register_requirement ⇒ 不接收版本字段 ∧ 不写 ver` | skill | `tf_register._normalize_item / _requirement_plan` | 登记新需求时给 version 字段或把需求挂到版本 |
| P8 | **登记前先出确认单，确认后写入**：任何登记写入都必须基于用户确认过的确认单；用户修改输入或看板状态变化后必须重新预览。 | `registration_write ⇒ confirmation_id == build_plan(items).confirmation_id` | skill | `tf_register.apply_plan / main` | 不带预览确认号直接 --apply 写入 |
| P9 | **bug登记字段完整且来源只有两值**：新登记bug必须填标题、状态open、严重度、来源、发现版本、证据；来源只能是测试发现(test)或手工登记(manual)。 | `bug.create ⇒ title≠'' ∧ status=open ∧ severity∈枚举 ∧ source∈{test,manual} ∧ found_version存在 ∧ evidence≠''` | skill | `tf_register._bug_plan` | bug缺证据，或来源写成 review |
| P10 | **重复bug只追加证据**：指定已有bug编号时只追加证据和可选关联，不新建行，不改标题、来源、严重度、状态和首次发现版本。 | `append_bug(existing) ⇒ 不创建新行 ∧ found_version 保持不变` | skill | `tf_register._bug_plan` | 用已有bug编号创建新行，或顺手改掉首次发现版本 |

> 过渡说明：`P5`中的“旧项目已确认的收发演练按兼容口径视为联测证明”属于旧项目过渡；按`T-06`删除。`P1-P4`是v1.20.0规则，`P5-P6`是v1.20.1规则，`P7-P10`是v1.20.2规则。

## 4. 契约规则

### 4.1 board@6 新约附加规则

来源：[`specs/019-test-contract/board@6.yaml`](../specs/019-test-contract/board@6.yaml)，`status: approved`。适用新项目；board@6继承board@5六表与基础规则。

| 编号 | 规则 |
|---|---|
| B6-01 `contract_binding` | 每个项目有且只有一套持久契约绑定；新项目默认 board@6/protocol@3，已有项目默认 board@5/protocol@2。 |
| B6-02 `old_project_unchanged` | 未迁移项目继续按 board@5/protocol@2 读、写、验收和发布；新约不得改变其既有行为。 |
| B6-03 `no_dual_authority` | 同一项目、同一交付不能同时依据新旧两套规则取得发布资格。 |
| B6-04 `old_write_rejected` | board@6 项目的受管写必须使用绑定该项目的有效 API Key；旧 X-Agent-Id 回退、无 Key、 未绑定项目或跨项目的 Key 必须被拒绝。通用表/字段/行写、项目删除与初始化要求 scope 含 init（scope 为空表示不受限）；work/delivery 等领域命令沿用其既有范围。 拒绝不得改变业务数据，失败审计可查。项目创建是建立项目的入口，创建后立即受此约束。 |
| B6-05 `release_only_by_domain_command` | 新契约项目的发布状态只有 released 由发布领域命令在事务中写入；planned 初始化与 dropped 放弃继续走现有版本管理入口。通用 PATCH、建行和其他写入口不得直接置 released， 已发布版本不得经通用写降级或改写发布状态。 |
| B6-06 `release_recheck` | 发布前按当前证据重新计算发布条件；过去通过或当前条件为假时必须拒绝；发布的是同一封存原件，发布后回读实际目标。 |
| B6-07 `release_irreversible` | 同一正式版本的封版原件、范围、构建结果和已发布事实不得替换、退回或抹去；变更另立版本。 |
| B6-08 `acceptance_immutable` | 已记录验收结论不可被后续版本改写；当前资格与历史结论分开，读取按当前事实复算。 |
| B6-09 `stage_schema_fail_closed` | 版本表身份由表 id 的 -ver 约定、发布状态字段或至少两个节点候选识别； 节点按契约字段标签或字段 id 的 stage-* 语义段识别。标记为版本表时， 缺少节点、重复节点、类型或值域不符、存在未归属六节点的同值域枚举字段， 一律拒绝节点推进与发布写入。不得按字段数量或同值域枚举数量猜结构。 |
| B6-10 `operation_idempotency` | 受管写带稳定 operation_id、请求指纹与预期修订；同 id 同指纹返回原回执，同 id 异指纹冲突，过期修订拒绝。 |
| B6-11 `command_audit` | 受管领域命令与原通用写共用写服务的事务、业务变更和审计口径；失败审计同样落盘。 |
| B6-12 `migration_freeze` | 项目契约迁移按项目记录 project_migrations；开始后进入 frozen 窗口，服务端在冻结窗口 拒绝该项目的受管写和管理配置写。应用成功才改绑并解除冻结；失败必须中止迁移、保留失败账本。 迁移备份路径、预检快照和操作时间写入账本。 |
| B6-13 `migration_rollback` | board@6 项目的每次成功写入累加 project_contracts.write_epoch。迁移后可回退的前提是 epoch 未变化；有新写入时拒绝回退，只能停写、对账后向前修复。回退保留迁移账本， 不抹去历史备份。 |
| B6-14 `human_readonly` | 人侧业务数据继续只读；078 的项目级配置管理例外不扩展为业务数据写入口。 |

### 4.2 board@5 基础规则

来源：[`specs/019-test-contract/board@5.yaml`](../specs/019-test-contract/board@5.yaml)。旧项目适用；新项目由board@6继承（与4.1冲突时新项目以board@6为准）。本表完整保留72条契约规则。

| 编号 | 规则 |
|---|---|
| B5-01 `spec_done` | spec.acceptance == accepted |
| B5-02 `change_done` | change.regress == passed |
| B5-03 `change_flow` | todo(未合入) → doing(已合入待验) → passed / failed；没有 na |
| B5-04 `change_evidence` | passed 必须能指到证据（提交号/构建/截图/用例号）；确认不受影响也记 passed，理由写进证据 |
| B5-05 `spec_done_precondition` | 只有 implement == done 时才允许置 accepted（写入期校验，后续需求实现） |
| B5-06 `spec_done_frozen` | 置 accepted 后冻结的是该次交付记录（范围、结论、证据不再改写），规格内容不冻结；再改动一律开变更单（dep）并形成新修订，原独立需求不重新打开 |
| B5-07 `spec_delivery_once`（同C1） | C1 写入期校验：同一独立需求在所有版本的独立需求管理中出现次数不得超过 1。违规返回 400，并指出已占用的版本号与该需求编号。 |
| B5-08 `change_delivery_once`（同C2） | C2 写入期校验：同一依赖需求在所有版本的依赖需求管理中出现次数不得超过 1。违规返回 400，并指出已占用的版本号。 |
| B5-09 `change_not_before_spec`（同C3） | C3 写入期校验：依赖需求所在版本不得早于其关联的任一独立需求所在版本；允许同版本。关联多份规格时，以其中最晚交付者作为比较基准。 |
| B5-10 `change_requires_accepted`（同C4） | 依赖需求只能关联已 accepted 的规格；规格尚未 accepted 时按 classify.in_place 直接改规格与其独立需求行，不开依赖需求。 |
| B5-11 `change_flow_full` | 037：依赖需求是一次完整变更，依次具备——增量说明、每份目标规格的基线修订与受影响条款、统一设计与任务、逐份一致性检查、各目标验证与跨规格集成验收、产出新修订。缺项不得置 passed。 |
| B5-12 `change_regress_precondition`（同D1） | 回归状态置 passed 的写入期校验：受影响条款、一致性检查、集成验收三项都必须非空；缺任一项返回 400。补丁不因规模小免除流程，但可复用既有设计与宪法并记录来源。 |
| B5-13 `change_revision_not_needed`（同D2） | 规格修订取 not_needed 时必须同时给出判定依据（证据字段非空），说明为什么本次改动不产生规格内容变化。 |
| B5-14 `change_revision_tag` | 依赖需求产出的规格修订标识 = `<依赖需求编号>@<所在版本>`；规格的当前生效修订据此推导（见 rules.spec_current_revision 与 `GET /api/projects/<项目>/delivery`）。 |
| B5-15 `change_no_increment` | 没有实际增量（无受影响条款）的关联不构成依赖需求；仅仅把几份规格连起来不产生交付工作，应使用规格之间的关联而不是依赖需求。 |
| B5-16 `spec_structure_floor` | 039：每份规格必须具备 User Scenarios & Testing、Functional Requirements、Edge Cases 三个章节，且 User Story ≥2、验收场景 ≥5、功能需求 ≥6、边界情况 ≥3。低于下限或缺章节不得置 speckit-specify状态=done，也不得推进版本需求设计节点。 |
| B5-17 `spec_scenario_form` | 验收场景必须写成 `1. **Given** … **When** … **Then** …` 的可判定形式；缺任一要素的场景不会被派生为用例，属于静默丢失，必须作为缺陷修正，不得忽略。 |
| B5-18 `spec_traceability` | 039：功能需求与验收场景应建立可追溯引用——场景行内标 `（FR-001）`，或需求行列出覆盖它的场景号。存量规格大多未建立引用，当前在结构报告里呈现为缺口而不是门禁；新规格应从正文起就带引用。 |
| B5-19 `stage_artifact_matrix` | 每个阶段的产物与验证方式：constitution→项目宪法（复用则记来源版本）；specify→spec.md（结构下限见 039）；plan→plan.md（回链场景号）；task→tasks.md（回链计划项或场景号）；implement→代码与单测（单测通过）；clarify→spec 的 Clarifications 小节；analyze→一致性检查结论；checklist→检查清单。没有产物的阶段取 na 并写明理由，不得置 done。 |
| B5-20 `stage_done_needs_evidence`（同S1） | 阶段置 done 的写入期校验：`阶段证据` 必须含该阶段对应的 `<阶段>=...>` 行且值非空。只校验状态发生变化的那一刻，历史已 done 的行不因缺证据而被改写（视为「无法证明」，见 rules.stage_unprovable）。 |
| B5-21 `stage_unprovable` | 历史记录中阶段为空、或已 done 但无证据行，一律呈现为「无法证明」；不得批量补写为 done，也不得据此推断已完成或未完成。 |
| B5-22 `stage_backfill` | 事后补做某阶段时必须记录补做时间与操作者，与当时完成区分（写在阶段证据的该行内，格式 `<阶段>=<产物>（补做 <时间> <操作者>）`）。 |
| B5-23 `stage_reuse` | 复用既有产物必须写明来源路径与版本；来源版本已被取代时须重新确认适用性，确认结论写进该证据行。 |
| B5-24 `spec_current_revision` | 规格的当前生效修订 = 最近一条「回归状态=passed 且 规格修订=done」的依赖需求。没有任何此类依赖需求时，当前修订为首次修订，来源指向它的独立需求。 |
| B5-25 `delivery_conclusion_scope` | 原独立需求的验收结论只覆盖它当时交付的范围，不得用于证明后续修订已通过；后续修订的验证结论由产生它的依赖需求自带。 |
| B5-26 `spec_terminal_states` | 独立需求的终态只有两个：accepted（完成）与 dropped（放弃）；pending 与 rejected 都是过程态，不得当作终态使用。 |
| B5-27 `spec_drop` | 放弃（034）：置 dropped 时必须同时给出放弃理由与放弃时间；必须先摘除该需求与所有版本的关联，仍在版本里的需求不得直接放弃；放弃保留当时的阶段状态与未完成结论，不得回写为 accepted。 |
| B5-28 `spec_drop_immutable` | dropped 是终态，不得改回 pending/accepted/rejected；该需求对应的规格不得再新开依赖需求（能力未建立，没有可修改的对象）。 |
| B5-29 `spec_split` | 拆分（034）：仅当独立需求尚未 accepted 时允许。把部分条款或场景移交给一条新建的关联需求，原需求保留其余部分继续交付；原需求必须记录拆分时间、移交条目与承接方编号，承接方必须反向指回原需求。被移交条目从原需求移出，不得两处同时生效。 |
| B5-30 `spec_split_not_terminal` | 拆分不是终态，是范围调整动作；原需求继续存在，最终按其保留范围判定 accepted 或 dropped。 |
| B5-31 `spec_cancel` | 取消的规格从版本关联摘除或删行，不用验收状态表达"不做"，否则就绪被永久卡住 |
| B5-32 `single_source` | 每张表只有一个完成判据字段；不另设"状态"字段，避免同一问题两个真相 |
| B5-33 `empty_set` | 未关联任何行时"就绪"为真，含义是"本版无此类工作"，不是"已验证" |
| B5-34 `empty_set_numbers` | {"count": "空集落库数字0（整数）", "sum": "空集落库0.0（浮点，带decimals的sum按浮点舍入后落库）；不要按整数0比对", "percent": "空集落null（不是0）", "rollup": "空集all/none为真、any为假"} |
| B5-35 `ratio` | 契约只存"总数"与"就绪"；需要分子时再加一个 count 字段（判定已单字段化，可算） |
| B5-36 `case_done` | 用例是否全部执行 = ver.runs 中全部 state == done（rollup all）；空集为真 |
| B5-37 `case_progress_only` | 版本表的用例三字段只管理测试进度（总数/已完成数/是否完成），不展示通过率；质量结论留在 run.result。但「测试验收」节点会读取执行结果（见 rules.test_accept_gate）——两者不矛盾：进度字段不掺质量，质量由节点闸门单独判定。 |
| B5-38 `run_state_result_consistency` | 写入期校验：run.state == todo 时 run.result 必须为空；run.state == done 时 run.result 必须非空。两者不一致返回 400。 |
| B5-39 `bug_done` | bug.status == closed |
| B5-40 `bug_not_done` | bug.status != closed |
| B5-41 `bug_flow` | open(待修) → fixing(修复中) → verifying(已修待验) → closed(已关闭)；closed是唯一终态，没有na |
| B5-42 `bug_closed_evidence` | closed必须满足其一——修复版本有值且证据指向可核验的修复（提交号/构建/用例号）；或证据写明"不修复"的结论与依据，且剩余事项为空。两者都不满足不得置closed（写入期校验，后续需求实现） |
| B5-43 `bug_fix_record` | 修复版本只记录"修在哪一版"，不参与完成判定；不修复时留空 |
| B5-44 `bug_severity_record` | 严重度只记录影响程度，不进任何闸门；发布条件只看六节点与本版发现数，不数未解决数，避免同一问题两个真相 |
| B5-45 `bug_unattributed` | 关联规格为空数组即"暂未归因"，允许存在；归因不改变缺陷状态与任何判定 |
| B5-46 `bug_intake` | 缺陷不走需求分类树，发现即进bug表；缺陷引发的规格改动才按classify走（改已accepted规格→dep） |
| B5-47 `bug_set_meaning` | 068：版本表的 关联的已知bug 集合是"本版本需要清零的既有缺陷"。默认取发现于上一版本的缺陷（bug.found_version 早于本版本），不强求来源；发现版本等于本版本的缺陷不进此集合，它们由 ver.found 表达，避免同一缺陷被两个集合重复计入。判定只看集合内成员的 status。 |
| B5-48 `bug_prev_version` | 版本vX的"上一版本"= 版本号按v<主>.<次>.<修>语义序严格小于vX的最大版本；不看发布时间、不看发布状态；无上一版本或版本号无法解析时集合为空 |
| B5-49 `ver_bug_fields` | 068：版本表的待清缺陷两列由 ver.bug_ratio = ratio(ver.bugs, bug.status == closed) 与 ver.bug_clear = rollup(ver.bugs, bug.status, all == closed) 表达，集合成员限本版需要清零的既有缺陷；不单独存总数与未解决数，避免同一问题两个真相。两者都是展示字段，不直接参与发布条件。 |
| B5-50 `case_projection` | 测试用例是规格验收场景的派生投影，不是真源。一条 Acceptance Scenario 对应一条用例，行 id 即场景号（如 008-US1-AS1）；spec 改动后由同步脚本按场景号幂等更新，禁止在看板上手工改写步骤与预期。真源永远是 specs/<dir>/spec.md。 |
| B5-51 `case_needs_spec` | 058 起用例的归属放宽为「关联独立需求」或「被缺陷引用」二者至少其一，来源规格可为空；创建时即校验归属，不允许先建后补。 |
| B5-52 `case_scope_independent` | 035：交付范围与测试范围分离。版本内的用例可以来自未挂在本版本的独立需求；「独立需求管理」只记录本版新增/修改/补齐的交付工作，不因复测而追加。复测历史能力时只纳入用例（ver.测试用例），不重复挂载需求。055 起复测仍须有一条测试专用需求界定版本范围。 |
| B5-53 `delivery_scope_only` | 版本的两个关联字段各自只表达一件事：独立需求管理与依赖需求管理记录本版交付工作；测试用例记录本版要验证的能力集合。两者不得互相推导。 |
| B5-54 `version_scope_requires_work` | 055：版本范围必须由需求（独立需求或变更单）或缺陷界定，执行记录（ver.runs）不单独构成范围。只为复测而建的版本同样要先建一条测试专用需求并挂到版本，通过需求把用例纳进来。推进第1节点时校验，四项关联里只有需求、变更单、缺陷三项有效。 |
| B5-55 `case_ownership` | 055：用例的归属为「关联独立需求」或「被缺陷的验证用例引用」，二者至少满足其一。用例的「来源规格」不再强制必填，允许先建用例、后补归属；用例进入版本执行清单时必须已满足归属关系。 |
| B5-56 `run_owned_by_version` | 执行记录只由版本表的 runs 持有；run 行不得再有指向版本的字段（引擎禁双向，且会造成两个真相）。 |
| B5-57 `run_needs_case` | 每条执行记录必须指向一条用例（run.case 非空）；未纳入本版本的用例不建记录行。 |
| B5-58 `run_one_per_version_case` | 同一版本内同一用例只允许一条执行记录；重跑就地更新该行（结果/证据/时间/执行人），不新建。 |
| B5-59 `run_result_judgement` | 测试验收以本版本每条执行记录的 执行结果 为准：只有 pass 算通过；fail/blocked/skip 一律视为未通过，必须有放行标记才能推进测试验收。缺陷关闭状态只作旁证，不得替代执行结果。 |
| B5-60 `run_waiver` | 放行标记落在执行行上：waived=waived 时必须同时给出批准人与理由；缺任一视为未放行。执行结果重跑为 pass 后标记失效，不再计入放行清单。 |
| B5-61 `acceptance_conclusion_immutable` | 版本测试验收结论一经记录，不因后续版本修复同一缺陷而改变；重新验收必须在本版本内补齐证据后进行，并保留前后两次结论与证据。 |
| B5-62 `test_accept_gate` | 052：ver.stage.test_accept 置 done 要求本版执行记录全部 执行状态=done，且每条 执行结果=pass 或带有效放行标记。本版变更单与缺陷状态只作旁证，不阻断测试验收（缺陷的验证已由用例承载）。任一执行项不满足返回 400。 |
| B5-63 `version_stage_serial` | 六节点串行推进：ver.stage.plan → ver.stage.test_design → ver.stage.dev → ver.stage.dev_accept → ver.stage.test → ver.stage.test_accept。后一节点不得早于前一节点到达 done（写入期校验）；前一节点处于 failed 时，后一节点不得推进。 |
| B5-64 `version_stage_failure` | 节点置 failed 后必须返工并改回 doing 再重新推进；不提供"跳过"取值。除 048 定义的开发验收回退外，失败影响哪个下游节点由人判断，契约不自动回退其他节点。 |
| B5-65 `version_stage_rollback` | 048：开发验收失败自动回退到开发，一次写入完成联动。第4节点置 failed 且写前第3节点为 done 时，第3节点同时置 doing；回退态「第3节点=doing + 第4节点=failed」是合法组合，不受 version_stage_serial 的跳级限制。第3节点置 done 且写前第4节点为 failed 时，第4节点置 todo，可重新推进验收。调用方显式提交目标字段时不覆盖，已 released 版本不回改。 |
| B5-66 `version_stage_completeness` | 049：开发验收审查 speckit 流程完备，不再只认 implement=done。每份规格八个阶段（constitution/specify/clarify/analyze/checklist/plan/task/implement）状态须为 done 或 na，其中 implement 必须 done；规格目录下 spec.md、plan.md、tasks.md 须存在且非空；tasks.md 未勾选任务为 0；结构满足 039 下限（US≥2、场景≥5、FR≥6、边界≥3）。开发验收不执行任何测试命令，单测证据由开发节点采集。任一不满足返回 400，并逐项指明缺哪个阶段、哪个文件、几条未勾选。 |
| B5-67 `version_stage_gate_consistency` | 写入期校验，防止人工把六节点改成全 done 绕过自动判定：ver.stage.test 置 done 要求 ver.case_done 为真；ver.stage.test_accept 置 done 要求 ver.case_done 为真（v1.1.2 起缺陷与变更单降为旁证，不再要求 bug_clear/change_done）；ver.stage.dev 置 done 要求本版缺陷不得停留在 open、变更单不得停留在 todo/failed（v1.0.2 起）；ver.stage.dev_accept 置 done 要求 ver.spec_done、ver.change_done 与 ver.bug_clear 都为真（v1.0.1 起，开发验收同时覆盖回归与缺陷清零）。任一不满足返回 400。 |
| B5-68 `version_stage_done` | ver.stage_done = 六节点全部 done 之与（闸门字段） |
| B5-69 `release_gate` | 057 起 ver.gate = and(ver.stage_done == true, ver.found_count == 0)；三布尔（spec_done/change_done/bug_clear）自 board@4 起降为展示字段，不再直接参与 gate。found_count 是本版发现缺陷数：只要本版发现了缺陷，本版就不发布，缺陷由后续版本承接。 |
| B5-70 `version_not_shipped` | 允许版本长期停留 planned 或不发布；不发布用 release_status=dropped 表达，不用"六节点未齐"表达"不做了"。057 起本版发现缺陷时本版不发布是常规路径，缺陷移交下一个版本。 |
| B5-71 `bug_columns` | 068：版本表的缺陷在界面上分两列。新增bug = 发现版本等于本版的缺陷（ver.found），由系统按缺陷的发现版本自动维护，不需要人工挂载；关联的已知bug = 人工挂载的待清集合（ver.bugs），只收本版需要清零的既有缺陷，本版发现的缺陷不进这一列。发布条件只由六节点全部完成与本版发现数为 0 决定；挂载缺陷是否全部关闭属测试验收旁证，不单独参与发布条件。 |
| B5-72 `known_bugs_scope` | 068：写入期校验，把缺陷挂入版本表的待清集合（ver.bugs）时，逐条读该缺陷的发现版本；发现版本等于目标版本的一律拒绝并返回 400，说明该缺陷已由本版发现表达。这条防的是同一缺陷在两个集合里重复计入，导致已修复比与是否清空失真。 |

> board@6继承board@5；新旧项目共同的六表、字段、状态、关系与规则以本节为基础。旧项目兼容规则按T-06在新规范迁移后删除。

## 5. 协议规则

### 5.1 protocol@3（新项目）

来源：[`specs/012-protocol/protocol@3.md`](../specs/012-protocol/protocol@3.md)。以下按协议章节整理强制规则；命令清单、路由表和验收重点属于技术定义，不重复列出。

| 编号 | 章节 | 规则 |
|---|---|---|
| P3-01 | §1 | 协议按项目选择：新项目默认`board@6/protocol@3`；未迁移项目继续`protocol@2`，旧路径和旧语义不变。 |
| P3-02 | §1 | 每个受管写命令解析调用者的项目绑定、密钥、职责和当前契约；请求不能自行指定或降级契约。 |
| P3-03 | §1 | 旧客户端、未绑定项目或跨项目密钥不能写新契约的受管对象；拒绝发生在写业务数据和写审计之前，失败审计仍保留。 |
| P3-04 | §1 | `GET /api/agent/v3/projects/{project_id}/capabilities`是协议入口，返回当前契约、协议、契约修订/摘要、项目模式、可用动作和错误码版本；未知契约不得按旧版处理。 |
| P3-05 | §2 | 所有受管命令使用同一外层信封：`result`为`success`/`failed`/`unknown`，并带`data`、`error`、`error_code`、`operation_id`。 |
| P3-06 | §2 | `success`表示事务已提交、仍需回读验证业务事实；`failed`表示明确拒绝或业务规则不成立；`unknown`表示结果不确定。 |
| P3-07 | §2 | 超时、连接失败、存储不可用和未收到回执的5xx统一归为`unknown`；客户端先按同一授权查原操作，再决定是否用同一`operation_id`有限重试。 |
| P3-08 | §2 | 错误码使用协议约定集合（`auth_required`、`forbidden`、`contract_mismatch`、`old_write_rejected`、`invalid_request`、`not_found`、`revision_conflict`、`operation_conflict`、`release_ineligible`、`release_immutable`、`stage_schema_invalid`、`migration_frozen`、`migration_new_writes`、`storage_unavailable`），新错误码先更新协议。 |
| P3-09 | §2 | HTTP状态只表达类别；业务处理只能依赖`result`、`error_code`、`data`，不得依赖`detail`或错误文本；读写都使用稳定信封。 |
| P3-10 | §2 | 错误不得把失败说成成功；失败的发布、验收或资格重算不得留下部分成功事实；同事务回执与审计要么都写入，要么都不写入。 |
| P3-11 | §3 | 受管写携带稳定`operation_id`、请求指纹和适用时的`expected_revision`；同项目同主体同`operation_id`：同指纹返回原回执且不重复写业务变化，异指纹返回`operation_conflict`，过期修订返回`revision_conflict`。 |
| P3-12 | §3 | 领取、交付、发布、验收必须原子推进自身状态和关联对象，不得靠客户端分步拼出通过。 |
| P3-13 | §3 | 证据、尝试、回执、事件等只追加事实不得被重跑覆盖；后一次尝试不得抹去前一次失败。 |
| P3-14 | §3 | 操作查询`GET /api/agent/v3/projects/{project_id}/operations/{operation_id}`必须无副作用，并且可恢复原操作回执。 |
| P3-15 | §4 | 工作状态为`ready`/`claimed`/`waiting_answer`/`blocked`/`done`；读取不认领，领取写入有效期，超时或旧代次提交立即失效。 |
| P3-16 | §4 | 交付状态`sealed`/`released`；尝试`pass`/`fail`；阻塞`open`/`resolved`；后继`bound`/`verified`/`released`。 |
| P3-17 | §4 | `released`只能由发布领域命令`/release`写入；`planned`初始化和`dropped`放弃继续走现有版本管理入口；通用行写、建行、改表、导入和删除不得置`released`，不得改封版原件、清单摘要或已记录结论；已发布版本不得经通用写降级。 |
| P3-18 | §4 | `/release`在同一事务中重算当前资格、验证目标与原件、记录发布授权和实际部署事实并回读；目标漂移或资格不足时拒绝；不得换包、移动基线或退回同版本。 |
| P3-19 | §4 | 环境阻塞不算产品失败，也不能让对应必验项通过。 |
| P3-20 | §4 | 070项目/版本初始化、演练和078项目配置在本轮沿用既有受管路径，仍受项目契约绑定和密钥范围约束；078管理配置例外不作为业务数据写入口。 |
| P3-21 | §5 | `board@6`项目的受管写必须使用绑定该项目的有效API Key；旧`X-Agent-Id`回退、无Key、未绑定项目或跨项目Key一律拒绝；通用表/字段/行写与项目删除要求`scope`含`init`，`scope`为空表示不受范围限制；项目创建是建立契约的入口，创建后立即受此约束。 |
| P3-22 | §5 | 项目契约迁移期间进入frozen窗口，所有项目写（含管理配置写）返回`migration_frozen`；迁移后产生新写入的项目不能回退（`migration_new_writes`）；迁移预检、备份路径、应用和回退结果写入项目迁移账本。 |
| P3-23 | §5 | 新契约项目的受管对象只能经受管命令写；通用`/api/agent/tables/**`行写、字段/表修改、导入、删除必须检查契约与对象归属，命中受管对象返回`old_write_rejected`/`forbidden`，业务不变。 |
| P3-24 | §5 | 版本发布状态不得由通用PATCH写入；发布命令之外对发布状态的写入一律拒绝，即使请求带有效密钥。 |
| P3-25 | §5 | 版本表身份由表id的`-ver`约定、发布状态字段或至少两个节点候选识别；节点按契约字段标签或`stage-*`语义段识别；标记为版本表后，缺失、重复、类型或值域不符、存在未归属六节点的同值域枚举字段时拒绝推进并返回`stage_schema_invalid`；不得按字段数量或“碰巧同为四态”猜结构。 |
| P3-26 | §5 | 历史验收结论按当时规则保留；当前资格按当前证据复算；已发布版本只能追加发布、回滚、风险和后续事实，不能重新构建、换包或改历史决定。 |

### 5.2 protocol@2（旧项目过渡）

来源：[`specs/012-protocol/spec.md`](../specs/012-protocol/spec.md)。以下46条为旧项目协议规则；新项目使用5.1，旧项目迁移完成后本组按T-06清退。P-041审计字段与P-042动作/目标枚举为字段定义，见该文件§9。

| 编号 | 章节 | 规则 |
|---|---|---|
| P2-001 | 1. 版本与兼容 | 协议标识为`protocol@2`，与`board@3`配套；标识写入文档，不通过请求头协商 |
| P2-002 | 1. 版本与兼容 | 兼容规则：只允许新增可选字段/新增路径；删除字段、改变已有字段语义必须新增路径并升协议版本 |
| P2-003 | 1. 版本与兼容 | 写操作必须走`/api/agent/*`；`/api/*`人侧路径只有GET |
| P2-004 | 2. 传输约定 | 请求与响应均为UTF-8 JSON；写请求必须带`Content-Type: application/json` |
| P2-005 | 2. 传输约定 | 服务端时间统一ISO8601、`+08:00`、秒级；客户端不得用本地时钟判断先后 |
| P2-006 | 2. 传输约定 | 所有响应带`Cache-Control: no-store`，读侧不缓存 |
| P2-007 | 2. 传输约定 | 读表一次返回全部字段与行，无分页；变更记录有`limit`（1–200，默认50，按id倒序） |
| P2-008 | 2. 传输约定 | 读接口无鉴权，协议假定可信网络；暴露到不可信网络必须由网关前置鉴权 |
| P2-009 | 3. 身份与来源 | 身份头优先级：有效`X-API-Key`→`agent_id`=key的label、`key_id`=key id；无key→`agent_id`=`X-Agent-Id`、`key_id`为空；两者都无→`400 {"result":"failed"}`且错误含`X-Agent-Id` |
| P2-010 | 3. 身份与来源 | 出示无效或已吊销的key必须`401 failed`，不得回退到`X-Agent-Id` |
| P2-011 | 3. 身份与来源 | `X-Origin`可选，取值`agent`/`human-request`/`seed`，缺省`agent`；非法值`400 failed` |
| P2-012 | 3. 身份与来源 | 审计身份只由服务端解析，客户端不得在请求体中提交`agent_id`/`key_id`/审计行 |
| P2-013 | 3. 身份与来源 | 012与013分工：012定审计字段集合/时机/查询契约与身份头语义；013定key格式、摘要存储、签发吊销、label语义、负责人自动填充 |
| P2-014 | 4. 请求形态 | 行写路径为`/api/agent/tables/{table_id}/rows/{row_id}`；`row_id`是业务编号，匹配`^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`，创建后不可改；`body.id`若给必须与路径一致 |
| P2-015 | 4. 请求形态 | `values`的键必须是该表字段id；未知键`400 failed`；`type=computed`只读；enum字段的值必须在枚举内（错误信息列出合法取值）；relation值为目标行id字符串数组；`null`/`""`/`[]`视为空 |
| P2-016 | 4. 请求形态 | PATCH为合并语义：给出的字段覆盖、未给出的保留；约束在合并后整行校验；值未变化的字段不产生`business_changes` |
| P2-017 | 4. 请求形态 | 覆盖计算字段用`overrides: {field_id: {value, reason}}`；`reason`必填；`gate: true`的字段只能`value: null`清除，设值`400` |
| P2-018 | 4. 请求形态 | 删除为硬删除；表被relation引用时`400`并列出引用字段；删行不级联清理引用方，悬空由计算侧判未就绪 |
| P2-019 | 4. 请求形态 | 不提供批量写；一次请求只写一个资源；**请求体含多余顶层键即`400 failed`，整请求零写入**；跨资源一致性由客户端编排（见P-036） |
| P2-020 | 5. 响应形态与三态判定 | 成功：HTTP 200 + `{"result":"success"}`；写操作返回`{"result":"success","id":"<id>"}`；`recompute`返回`{"result":"success","rows":n,"fields":n,"changed":n}` |
| P2-021 | 5. 响应形态与三态判定 | 失败：HTTP 400/401 + `{"result":"failed","error":"<中文说明>"}` |
| P2-022 | 5. 响应形态与三态判定 | 未知（保留）：HTTP 503 + `{"result":"unknown","error":"..."}`；当前无产生路径（G2） |
| P2-023 | 5. 响应形态与三态判定 | 非信封响应：`404/405/422/503`的`{"detail":...}`不属于三态信封；客户端按状态分类：4xx→`failed`，`503 detail`→`unknown`，其他5xx或非JSON→`unknown` |
| P2-024 | 5. 响应形态与三态判定 | 三态判定按序：①200且`result=success`→success；②400/401/404/405/422→failed；③503且`result=unknown`→unknown；④503且`detail`→unknown；⑤其他5xx/超时/连接错误/非JSON→unknown；⑥其余→failed（未知响应形态保守判失败，不重试） |
| P2-025 | 5. 响应形态与三态判定 | 重试矩阵：`401`重试前先修凭据；`400/404/405/422`不自动重试（修请求或人工核存储状态）；`503`与网络错误按unknown先回读，回读无法定案才用同一幂等键退避重试（100ms起，≤3次），仍不清则报`unknown` |
| P2-026 | 5. 响应形态与三态判定 | 错误文本只供人读；机器判定只用HTTP状态+`result`；服务端未提供`error_code`（G5） |
| P2-027 | 5. 响应形态与三态判定 | 响应不带请求标识；客户端必须把`Idempotency-Key`、时间、路径记入本地日志，作为对账线索（G6） |
| P2-028 | 7. 幂等 | 客户端为每个"意图"生成`Idempotency-Key`（1–64字符，建议UUIDv7/ULID）；同一意图的所有重试复用同一键；不得跨意图复用 |
| P2-029 | 7. 幂等 | 服务端语义（目标）：24小时内同键同请求指纹（method+path+body哈希）返回首次响应（含`id`），不重复写业务数据与`business_changes`；同键异指纹返回`409 failed` |
| P2-030 | 7. 幂等 | 服务端缺口清单：不解析该头、`write_audit`无幂等列、无去重表、无409语义 |
| P2-031 | 7. 幂等 | 过渡配方（建资源）：行id/表id/字段id即业务键；以同一合法请求体重放，收到`400`（错误"…已存在"）→GET回读，内容与意图一致记`success(reconciled)`，不一致记`failed(conflict)`且不覆盖 |
| P2-032 | 7. 幂等 | 过渡配方（改/删/重算）：PATCH同值天然收敛（不新增`business_changes`）；覆盖类会每次新增`override`记录，只重试一次并回读；删除意图以"行最终不存在"为成功；`recompute`可重复调用 |
| P2-033 | 7. 幂等 | 审计需记录幂等键以便对账（目标：`write_audit.idempotency_key`） |
| P2-034 | 7. 幂等 | 幂等键只覆盖逻辑写，不改变资源语义：同一键不得同时用于建行与改行 |
| P2-035 | 8. 并发控制 | 客户端串行化：同一行/同一表/同一字段同一时刻只有一个在途写；版本级动作（挂关联、改发布条件、批量登记）由单一写者执行 |
| P2-036 | 8. 并发控制 | 跨资源写顺序：先建被引用行（`ver`→`indep`/`dep`/`bug`），再写引用该行的relation；每步回读成功后再进行下一步；失败即停并报告已完成步骤 |
| P2-037 | 8. 并发控制 | 读改写必须自检：读到的关键字段（状态/验收状态/回归状态/计数/关联数组）与决策时不一致，放弃提交并重新决策 |
| P2-038 | 8. 并发控制 | 服务端并发现状：WAL单写者、无`busy_timeout`、无行版本/ETag/`If-Match`、无`409`；后写覆盖前写 |
| P2-039 | 8. 并发控制 | 锁冲突处理：锁冲突经HTTP表现为`503 detail`；客户端按可重试未知处理——回读，不能定案则指数退避（100ms起，≤3次）重试同一幂等键，仍不清则报`unknown`并附回读结果；不得因锁冲突判`success`；`400`不作为锁冲突形态，出现时按failed处理 |
| P2-040 | 8. 并发控制 | 禁止多客户端并发发布流程：`发布状态`、`验收状态`、版本关联的写只能由单一写者执行；其他人通过读接口观察 |
| P2-043 | 9. 写入审计口径 | 记的时机与原子性：成功审计与业务数据同事务提交；失败先回滚再单独提交失败审计；鉴权失败也留一条`failed`且`key_id`为空；存储本身不可用（含锁冲突）时失败审计也写不进，此时无审计记录、响应为`503 detail`；未进入写处理器的请求（405/422/路由404）无审计 |
| P2-044 | 9. 写入审计口径 | `payload`不得包含key明文或任何凭据；客户端不得把密钥写进请求体 |
| P2-045 | 9. 写入审计口径 | `business_changes`字段与触发：`occurred_at`/`actor`/`origin`/`table_id`/`row_id`/`field_id`/`field_name`/`old_value`/`new_value`/`change_kind`/`reason`；`change_kind∈create/update/delete/recompute/override`；仅真实变化记录（create只记非空值、update只记变化、delete记非空值、recompute记录计算值变化、override记覆盖）；与写审计同事务；一次PATCH可产生多条 |
| P2-046 | 9. 写入审计口径 | 查询契约：`business_changes`经`GET /api/tables/{table_id}/rows/{row_id}/changes?limit=1..200`（默认50，按id倒序，行不存在404）；`write_audit`无HTTP接口，仅本机`python scripts/tf_keys.py audit --limit N` |
| P2-047 | 9. 写入审计口径 | 审计不可变：只增不改不删，无删除接口；保留期未定义（G9，建议永久保留并按年归档） |
| P2-048 | 9. 写入审计口径 | 与013的字段约定：`agent_id`=key的label（旧调用为`X-Agent-Id`值）、`key_id`=key id（旧调用null）、`origin`由`X-Origin`决定；无效key的失败审计`agent_id`=请求携带的`X-Agent-Id`或`-`、`key_id`为空 |

**P2-041/P2-042 定义（非独立规则条目）**：`write_audit`字段为`id`/`agent_id`/`key_id`/`origin`/`action`/`target`/`payload`/`result`/`error`/`created_at`；`payload`截断至4000字符。`action`/`target`枚举见`specs/012-protocol/spec.md`§9（项目/表/字段/行/凭据签发与吊销）。

## 6. 已确认待生效规则（T）

以下规则已经用户确认，但截至2026-12-17尚未实现；实现前不得把代码旧行为当作标准。它们进入代码/契约后改为现行，并同步移除对应待办。

| 编号 | 规则 |
|---|---|
| T-01 | 版本只能由`tf-dev-plan`创建；`tf-init`只负责项目，不再提供`version`/`project`/`drill`等旧版本/旧配置入口；`tf-init version`及相关旧成对委派入口删除。 |
| T-02 | 版本创建者必须是具有唯一有效受管入口、且已完成连通性校验的开发Agent；创建者即该版本唯一开发责任；一个版本只能有一个开发Agent和一个测试Agent；测试Agent后续再选择版本。 |
| T-03 | 版本号由用户给出；用户未指定时由Agent向用户提问；不自动编号。 |
| T-04 | 允许创建空版本；`tf-dev-plan（版本）`只创建版本并返回；空版本到`tf-test-plan`报错、不能向后推进；`tf-dev-plan（版本，需求/bug列表）`创建版本、挂接并推进第一灯。 |
| T-05 | 创建版本后、`tf-dev-check`通过之前，可以增加需求/bug；加入后退回第一灯，并由同一次`tf-dev-plan`调用重推第一灯，第二灯起重新跑；已有用例保留（未到测试域，没有执行记录）。加bug只把**已登记的、发现版本为历史版本的bug**挂到当前版本的`关联的已知bug`，不新建bug、不改其发现版本/来源/状态；需求的新增也先经`tf-register`登记确认。 |
| T-06 | 删除旧的非受管接口及兼容路径：旧的`tf-init project`/`version`/`drill`、旧`X-Agent-Id`回退、`managed_pilot=false`绕过、通用写接口直接创建版本、旧默认开发/验收对、旧演练证明；`tf-init connect`只允许受管项目；不保留旧项目旧数据兼容。v1.20.3开发完成后各项目重新跑`tf-init`，数据迁移另行讨论。 |
| T-07 | bug未指定发现版本时，默认挂到最新已完成版本（前五灯`done`、最后一灯`done`或`failed`，按版本语义序取最大）；若最后一灯为绿色，登记bug后最后一灯转红、发布条件转否、该版本废弃；已发布版本可以废弃、可以登记bug；已发布版本仍不允许改回`planned`。 |
| T-08 | `tf-dev-implement`写独立需求验收状态、依赖需求回归状态、bug状态；`tf-dev-check`只检查未完成项并发布测试包，不写这些状态；`tf-test-check`只看测试工作与完成未通过用例。 |
| T-09 | `tf-test-check`先写测试验收`failed`，再把完成但未通过的用例交用户确认后由`tf-register`登记（来源`test`）；不再读取变更/缺陷旁证，不再自动登记“变更回归未通过”bug。 |
| T-10 | 所有登记走`tf-register`子函数；`tf-dev-plan`、`tf-test-check`、`tf-lifecycle split`共用；同一需求只审一次。`lifecycle`只有`split`新增承接需求；`split`保留原子性，承接需求登记与拆分记录作为一张确认单。 |
| T-11 | 测试Agent选择版本的条件：版本前四灯完成，且测试Agent已完成联测；归属`test implement`场景。 |
| T-12 | v1.20.3开发完成后迁移到新版本规范，每个项目重新跑`tf-init`；旧项目、旧数据的迁移方案和窗口后续单独讨论；迁移前的旧项目不属于新标准覆盖范围，也不得据此扩展旧接口。 |

## 7. 旧项目过渡与废止规则

### 7.1 仍有效的旧项目过渡

- 迁移前，现有旧项目仍按`board@5/protocol@2`读写；这是现状描述，不是新标准推荐；新项目按`board@6/protocol@3`，同一项目不能同时使用两套资格（宪法XII）。
- `P5`的旧演练兼容、`080/081`的旧项目默认分工/旧演练说明只在旧项目过渡期有效，新项目不得使用；按`T-06`删除。
- 旧项目的数据迁移与重新`tf-init`流程由`T-12`单独讨论；不得据此在新项目中保留旧入口。

### 7.2 已废止、不得再使用

| 废止项 | 替代 |
|---|---|
| 旧`tf-init project`手工配置/默认开发验收对 | 新项目`tf-init onboard`；版本`tf-dev-plan`；见T-01/T-06 |
| 旧`tf-init version`成对版本委派 | 版本由`tf-dev-plan`创建并写开发责任；测试责任后续选择；见T-01/T-02 |
| 旧`tf-init drill` A→B→A演练及旧演练兼容 | Agent自己的`tf-init connect`连通性校验；见T-06 |
| 旧`X-Agent-Id`未受管回退 | 项目绑定API Key；见B6-04/P3-21 |
| `managed_pilot=false`绕过 | 所有新项目受管；旧接口删除；见T-06 |
| 通用写接口直接创建版本/绕过受管对象 | `tf-dev-plan`创建版本；通用写拒绝受管对象；见T-01/T-06 |
| `tf-test-check`自动登记“变更回归未通过”bug | test-check只验测试，未通过用例经`tf-register`登记；见T-08/T-09 |
| `specs/044-auto-bug-registration`的旧自动登记规则 | 由T-08/T-09取代 |
| `specs/019-test-contract/spec.md`（board@4）FR-011旧测试验收规则 | 本文件B5-62及052后的测试验收口径 |
| `specs/025-version-stage/spec.md`旧的测试验收/不自动回退规则 | 以本文件B5规则和T-05/T-07/T-08为准 |
| `AGENTS.md`、`README.md`、`docs/roadmap.md`中的旧阶段/旧契约/旧规则表述 | 以本文件与`docs/v1.20.x`台账为准；待回接 |

## 8. 维护、来源对照与变更纪律

| 来源文件 | 本文件对应 | 当前状态 |
|---|---|---|
| `backend/src/tableflow/rules.py` → `specs/019-test-contract/rules.md` | §3（24条） | 实现的子集；不是全部规则真源 |
| `specs/019-test-contract/board@6.yaml` | §4.1（14条） | 新项目契约，`approved` |
| `specs/019-test-contract/board@5.yaml` | §4.2（72条） | 旧项目与继承基础 |
| `specs/012-protocol/protocol@3.md` | §5.1（26条整理） | 新项目协议 |
| `specs/012-protocol/spec.md` | §5.2（46条） | 旧项目过渡 |
| `docs/v1.20.x/open-issues.md` | §6未决/待生效 | 未决事项不是规则；T项是已确认待实现 |

变更纪律：

1. 任何规则新增、修改或废止，先修改本文件；同时更新对应的实现、契约、协议、技能、测试和台账。
2. 涉及宪法原则、非目标或新增受管边界的，先按宪法流程修订宪法，再改本文件。
3. 禁止在其他文档另建“第二套规则标准”；技术文档只能引用本文件编号，补实现细节。
4. 实现与本文冲突时，按本文修实现；不能反向用实现或旧规格更改本文。
5. 本文未收录的旧规格条款（含`specs/019`、`specs/025`、`specs/044`、`specs/080`、`specs/081`、`specs/082`中的历史表述）只有在本文件明确吸收或仍是待生效规则时才有效；否则以本文件为准。

**相关入口**：[v1.20.x总入口](v1.20.x/README.md) · [14场景台账](v1.20.x/14-scenarios.md) · [遗留问题](v1.20.x/open-issues.md) · [文档审计](v1.20.x/doc-audit.md)

# 看板规则清单

本文件由 `backend/scripts/render_rules.py` 从 `backend/src/tableflow/rules.py` 生成，
**不要手改**。新增或修改规则时改代码，再重新生成本文件；`--check` 会把它纳入回归。

契约 YAML 能表达的（字段类型、枚举取值、计算字段）不在这里；这里只收
**契约写不下、必须在写入期或技能流程里判定的规则**。

- `engine`：写入期拦截，任何写入路径都绕不过
- `skill`：只在技能流程里校验

规则号会出现在所有拒绝信息里，照着规则号就能查到含义、判定式与反例。


共 52 条。

## 需求 033

### C1 独立需求跨版本唯一

- **含义**：同一独立需求在所有版本的「独立需求管理」中最多出现一次。
- **判定式**：`count({ver | spec_id ∈ ver.specs}) ≤ 1`
- **实现位置**：`board_rules._validate_version_row / _check_once`
- **反例**：026-AR 已属 v0.7.1，再把它加入 v0.8.0 的独立需求管理
- **执行方**：engine

### C2 依赖需求跨版本唯一

- **含义**：同一依赖需求在所有版本的「依赖需求管理」中最多出现一次。
- **判定式**：`count({ver | dep_id ∈ ver.changes}) ≤ 1`
- **实现位置**：`board_rules._validate_version_row / _check_once`
- **反例**：DEP-06-BR 已属 v0.7.3，再把它加入另一个版本
- **执行方**：engine

### C3 依赖需求不早于其独立需求

- **含义**：依赖需求所在版本不得早于其关联的任一独立需求所在版本；允许同版本。
- **判定式**：`ver(dep) ≥ max(ver(indep) | indep ∈ dep.specs)`
- **实现位置**：`board_rules._check_dep_after_spec`
- **反例**：026-AR 交付于 v0.7.1，把关联它的依赖需求挂到 v0.7.0
- **执行方**：engine

### C4 依赖需求只关联已验收的规格

- **含义**：依赖需求的前提是目标规格已 accepted；未验收时按 in_place 直接改规格。
- **判定式**：`∀spec ∈ dep.specs: spec.acceptance == accepted`
- **实现位置**：`spec_lifecycle._validate_dep`
- **反例**：034-AR 仍是 pending，为它新开一条依赖需求
- **执行方**：engine

## 需求 034

### L1 dropped 是终态

- **含义**：已放弃的独立需求不得改回 pending/accepted/rejected。
- **判定式**：`previous.acceptance == dropped ⇒ merged.acceptance == dropped`
- **实现位置**：`spec_lifecycle._validate_indep`
- **反例**：034-AR 已 dropped，再把它改成 accepted
- **执行方**：engine

### L2 放弃须写理由与时间

- **含义**：置 dropped 时必须同时给出放弃理由与放弃时间。
- **判定式**：`merged.acceptance == dropped ⇒ 放弃理由 ≠ '' ∧ 放弃时间 ≠ null`
- **实现位置**：`spec_lifecycle._validate_indep`
- **反例**：只把验收状态改成 dropped，不给理由和时间
- **执行方**：engine

### L3 放弃前须摘除版本关联

- **含义**：仍在某个版本里的独立需求不能直接放弃。
- **判定式**：`merged.acceptance == dropped ⇒ {ver | spec ∈ ver.specs} == ∅`
- **实现位置**：`spec_lifecycle._versions_holding`
- **反例**：034-AR 还挂在 v0.8.0，就直接置 dropped
- **执行方**：engine

### L4 已放弃的需求不得挂版本

- **含义**：dropped 的独立需求不能再加入任何版本。
- **判定式**：`merged.acceptance == dropped ⇒ spec ∉ ver.specs`
- **实现位置**：`spec_lifecycle._validate_version`
- **反例**：把已 dropped 的 034-AR 加入 v0.8.0
- **执行方**：engine

### L5 已放弃的规格不得新开依赖需求

- **含义**：能力未建立时没有可修改的对象，要重做请新建独立需求。
- **判定式**：`∀spec ∈ dep.specs: spec.acceptance ≠ dropped`
- **实现位置**：`spec_lifecycle._validate_dep`
- **反例**：为已 dropped 的 034-AR 新建 DEP-09-BR
- **执行方**：engine

### L6 拆分只在未验收时允许

- **含义**：已 accepted 的需求不接受拆分，范围变化走依赖需求。
- **判定式**：`拆分记录 ≠ '' ∧ previous ≠ '' ⇒ merged.acceptance ≠ accepted`
- **实现位置**：`spec_lifecycle._validate_indep`
- **反例**：036-AR 已 accepted，还给它写拆分记录
- **执行方**：engine

## 需求 037

### D1 回归置 passed 须完成完整变更

- **含义**：受影响条款、一致性检查、集成验收三项都必须非空。
- **判定式**：`merged.regress == passed ∧ previous.regress ≠ passed ⇒ 三项均非空`
- **实现位置**：`change_flow.validate_row_write`
- **反例**：DEP-A 从 doing 改成 passed，三项流程字段全空
- **执行方**：engine

### D2 规格修订 not_needed 须写判定依据

- **含义**：声明本次改动不产生规格内容变化时，必须写明依据。
- **判定式**：`merged.spec_revision == not_needed ∧ previous ≠ not_needed ⇒ 证据 ≠ ''`
- **实现位置**：`change_flow.validate_row_write`
- **反例**：规格修订选 not_needed，证据为空
- **执行方**：engine

## 需求 038

### S1 阶段置 done 须有证据

- **含义**：阶段状态从非 done 变为 done 时，阶段证据必须有对应的非空行。
- **判定式**：`merged.stage[k] == done ∧ previous.stage[k] ≠ done ⇒ evidence[k] ≠ ''`
- **实现位置**：`stage_evidence.validate_row_write`
- **反例**：speckit-plan状态 从 todo 改为 done，阶段证据里没有 plan= 开头的行
- **执行方**：engine

### S2 复用产物的来源版本必须有效

- **含义**：复用既有产物时，证据必须写明来源版本，且来源版本必须等于当前宪法版本；不存在重新确认豁免。
- **判定式**：`evidence[k].startswith('reused:') ⇒ @<version> == 宪法版本`
- **实现位置**：`stage_evidence._check_reuse`
- **反例**：宪法版本已升到 v2，证据仍写 reused:.specify/memory/constitution.md@v1
- **执行方**：engine

## 需求 080

### P1 Agent必须有设备归属

- **含义**：项目层每个Agent必须归属一台存在的设备，不能悬空。
- **判定式**：`∀agent ∈ project.agents: agent.device_id ∈ project.devices`
- **实现位置**：`init_flow.save_project_init`
- **反例**：保存 agent-a 时省略 device_id
- **执行方**：engine

### P2 受管试点创建阶段不要求项目默认对或联测

- **含义**：新项目开启受管试点时，不再把项目默认开发/验收对、默认路径联测作为前提；这些条件留给版本层。
- **判定式**：`initialize(managed_pilot=true) ⇒ 不要求 defaults.dev/test ∧ 不要求 acknowledged drill`
- **实现位置**：`init_flow.save_project_init`
- **反例**：空项目没有项目默认对和联测记录，开启受管试点被拒
- **执行方**：engine

### P3 新项目onboard必须开启受管试点

- **含义**：新项目通过onboard初始化团队后，项目必须处于受管试点模式。
- **判定式**：`onboard(project) ⇒ managed_pilot=true`
- **实现位置**：`tf-init.cmd_onboard`
- **反例**：onboard 创建项目后 managed_pilot=false
- **执行方**：skill

### P4 新项目至少一个开发Agent和一个测试Agent

- **含义**：新项目团队必须同时具备开发角色和测试角色，才能进入后续版本流程。
- **判定式**：`onboard(project) ⇒ count(devAgents) ≥ 1 ∧ count(testAgents) ≥ 1`
- **实现位置**：`tf-init._onboard_roster`
- **反例**：名册只有开发Agent，没有测试Agent
- **执行方**：skill

## 需求 081

### P5 未联测Agent不得创建版本

- **含义**：受管项目的版本创建者必须已有当前有效的Agent到平台连通性证明；旧收发演练兼容已清退。
- **判定式**：`managed_pilot ∧ create_version(agent) ⇒ current_connectivity(agent)`
- **实现位置**：`version_create.create_version`
- **反例**：新项目Agent没有连通性记录，直接创建版本
- **执行方**：engine

### P6 联测必须由Agent自己的项目Key发起

- **含义**：连通性校验由项目Key识别Agent和入口，不能由管理员、另一个Agent或旧X-Agent-Id标签代发。
- **判定式**：`connectivity_check ⇒ key.auth_mode=key ∧ key.project_id=project ∧ key.subject_id ∈ project.agents ∧ entry.credential_ref=key.id`
- **实现位置**：`init_flow.record_connectivity_check`
- **反例**：用另一Agent的Key或旧X-Agent-Id标签记录连通性校验
- **执行方**：engine

## 需求 082

### P7 需求登记不挂版本

- **含义**：tf-register只登记独立需求或依赖需求本身；目标版本归属留给开发过程，登记动作不改版本关系。
- **判定式**：`register_requirement ⇒ 不接收版本字段 ∧ 不写 ver`
- **实现位置**：`tf_register._normalize_item / _requirement_plan`
- **反例**：登记新需求时给 version 字段或把需求挂到版本
- **执行方**：skill

### P8 登记前先出确认单，确认后写入

- **含义**：任何登记写入都必须基于用户确认过的确认单；用户修改输入或看板状态变化后必须重新预览。
- **判定式**：`registration_write ⇒ confirmation_id == build_plan(items).confirmation_id`
- **实现位置**：`tf_register.apply_plan / main`
- **反例**：不带预览确认号直接 --apply 写入
- **执行方**：skill

### P9 bug登记字段完整且来源只有两值

- **含义**：新登记bug必须填标题、状态open、严重度、来源、发现版本、证据；来源只能是测试发现(test)或手工登记(manual)。
- **判定式**：`bug.create ⇒ title≠'' ∧ status=open ∧ severity∈枚举 ∧ source∈{test,manual} ∧ found_version存在 ∧ evidence≠''`
- **实现位置**：`tf_register._bug_plan`
- **反例**：bug缺证据，或来源写成 review
- **执行方**：skill

### P10 重复bug只追加证据

- **含义**：指定已有bug编号时只追加证据和可选关联，不新建行，不改标题、来源、严重度、状态和首次发现版本。
- **判定式**：`append_bug(existing) ⇒ 不创建新行 ∧ found_version 保持不变`
- **实现位置**：`tf_register._bug_plan`
- **反例**：用已有bug编号创建新行，或顺手改掉首次发现版本
- **执行方**：skill

## 需求 084

### P11 版本范围追加只允许在测试阶段前

- **含义**：已有版本只在发布状态planned、开发验收未通过、测试/测试验收均为todo且未封版时可以追加需求/历史bug；开发验收failed允许重置。
- **判定式**：`append_scope(version) ⇒ planned ∧ dev_accept∈{todo,doing,failed} ∧ test=todo ∧ test_accept=todo ∧ 未封版`
- **实现位置**：`version_scope.append_scope`
- **反例**：版本已进入测试阶段，或开发验收done/已封版/已发布，仍尝试追加需求/bug
- **执行方**：engine

### P12 追加有新增时退回第一灯并保留用例

- **含义**：追加产生实际新增需求/bug时，版本需求设计、测试设计、开发、开发验收重置为todo，测试用例与run记录保留；同一次tf-dev-plan调用重推第一灯。
- **判定式**：`append_scope(added≠∅) ⇒ 前四灯=todo ∧ 测试用例/run不清空 ∧ 同次tf-dev-plan重推第一灯`
- **实现位置**：`version_scope.append_scope`
- **反例**：追加后不退回第一灯，或清空已有用例/run记录
- **执行方**：engine

### P13 追加bug只允许历史open/fixing缺陷

- **含义**：追加到版本的bug必须已登记、至少有一个发现版本且所有发现版本严格早于目标版本，状态只允许open/fixing；不修改bug任何字段。
- **判定式**：`append_bug ⇒ found_version存在 ∧ found_version<target ∧ bug.status∈{open,fixing} ∧ bug字段不变`
- **实现位置**：`version_scope.append_scope`
- **反例**：把发现版本为目标/未来版本或已关闭的bug挂到当前版本
- **执行方**：engine

## 需求 085

### P14 用例必须有唯一来源且来源存在（用例资产与版本解耦）

- **含义**：create-case创建的每条用例必须且只能带来源独立需求/来源依赖需求/来源bug之一；来源目标行必须存在；不检查来源版本关联、发现版本或第四灯状态。
- **判定式**：`create_case ⇒ source∈{来源独立需求,来源依赖需求,来源bug} ∧ 来源存在`
- **实现位置**：`tf_create_case`
- **反例**：同一用例填多个来源/无来源，或来源行不存在仍创建用例
- **执行方**：skill

### P15 bug用例关联只写bug.关联用例

- **含义**：bug-link-case只把已存在的用例追加到bug.关联用例；支持多个用例、重复幂等、一个用例可挂多个bug；不创建用例、不改用例来源字段、不改bug其他字段。
- **判定式**：`bug_link_case ⇒ 追加 bug.关联用例 ∧ 不创建case ∧ 不改case来源字段 ∧ 不改bug其他字段`
- **实现位置**：`tf_bug_link_case`
- **反例**：通过bug关联流程创建用例，或顺手修改用例来源字段/bug状态
- **执行方**：skill

### P16 用户自建bug验证用例双向写入，复用用例只写bug侧

- **含义**：用户自建bug产生的验证用例：create-case写case.来源bug，bug-link-case写bug.关联用例；test-check发现bug复用已有用例时只写bug.关联用例，不改用例原来的来源独立需求/来源依赖需求。
- **判定式**：`user_bug_case ⇒ case.来源bug=bug ∧ bug.关联用例∋case；reuse_case ⇒ 只写bug.关联用例`
- **实现位置**：`tf_create_case`
- **反例**：复用规格用例时把它的来源改成来源bug，或用户自建bug用例只写单边
- **执行方**：skill

## 需求 086

### P17 bug登记内部调用用例能力，不直接写bug.关联用例

- **含义**：tf-register的bug登记/追加不直接写bug.关联用例；已有cases由内部调用tf-bug-link-case写入；manual来源bug按tf-create-case创建来源bug验证用例后再经tf-bug-link-case关联；test来源bug只复用已有用例、不创建；确认单不展示用例、不新增new_cases输入；不写目标版本。
- **判定式**：`register_bug ⇒ 不直接写bug.关联用例 ∧ 已有用例→bug_link_case ∧ manual→create_case(source=bug)+bug_link_case ∧ test→只bug_link_case ∧ 确认单无cases`
- **实现位置**：`tf_register`
- **反例**：tf-register直接拼写关联用例，或test bug创建新用例，或确认单展示用例/新增new_cases字段
- **执行方**：skill

## 需求 087

### P18 版本用例清单显式承载，第四灯通过即闭合

- **含义**：版本表以`用例清单`(→case)记录设计阶段用例、`测试用例`(→run)记录测试实施；tf-test-plan内部调用tf-create-case并只写`用例清单`，不建run；第四灯`开发验收=done`后拒绝追加，四灯前追加保持第二灯done、第三/四灯退回todo；tf-dev-check第四灯发布测试版本并闭合校验（规格有来源用例、已知bug全部关联用例入清单）。
- **判定式**：`test_plan ⇒ 写ver.用例清单 ∧ 不写run/测试用例 ∧ (dev_accept=done ⇒ 不新增case) ∧ (dev_accept≠done ∧ 新增 ⇒ 测试设计保持done ∧ 开发/开发验收=todo)`
- **实现位置**：`tf_test_plan`
- **反例**：第四灯绿后继续向版本追加用例；或测试设计阶段直接创建run；或版本无显式用例清单
- **执行方**：skill

## 需求 088

### P19 存量用例字段迁移幂等且保留值

- **含义**：存量项目迁移旧来源规格→来源独立需求（合并桥接后移除）、补来源依赖需求/来源bug/版本用例清单；旧清单从run回填且不覆盖已有清单；重复执行无新增动作；支持dry-run/apply/备份。
- **判定式**：`migrate ⇒ 幂等 ∧ 保留旧来源值 ∧ 补依赖/bug/用例清单字段 ∧ 移除来源规格桥接(默认) ∧ 已有用例清单不被覆盖`
- **实现位置**：`migrate_case_fields_088`
- **反例**：重复迁移重复加字段/改桥接值；或run回填覆盖已有用例清单；或丢失旧来源值
- **执行方**：skill

## 需求 089

### P20 三类状态由开发实施写，开发验收只校验并发布测试包

- **含义**：tf-dev-implement开发收口写独立需求验收状态=accepted、依赖需求回归状态=passed、已知bug状态=closed+解决版本号=本版；tf-dev-check只校验不再代写，仍负责发布测试版本并校验/闭合版本用例清单；发布链路不再代关bug。
- **判定式**：`dev_implement收口 ⇒ 验收=accepted ∧ 回归=passed ∧ bug=closed+fixed_version=version；dev_check ⇒ 只校验/发布测试版本/闭合清单 ∧ 不写三类状态；release ↛ 关bug`
- **实现位置**：`tf_dev_implement`
- **反例**：dev-check代写验收状态；发布链路关闭bug；dev-implement不写三类状态
- **执行方**：skill

### P21 tf-dev-plan执行2/4灯内部编排前四灯

- **含义**：tf-dev-plan --to 2在第1灯成功后内部调用tf-test-plan；--to 4依次内部调用tf-test-plan→tf-dev-implement→tf-dev-check；同一开发主体/Key；失败即停；--dry-run不调用；--no-stage拒绝；前四灯归开发主体。
- **判定式**：`dev_plan(has_list/append)成功 ∧ --to=2 ⇒ 内部tf_test_plan；--to=4 ⇒ 再加tf_dev_implement+tf_dev_check；失败即停；no_stage+to>1 ⇒ 拒绝`
- **实现位置**：`tf_dev_plan`
- **反例**：--to 4跳过某灯；或用测试Agent身份/Key执行前四灯；或失败后继续后续灯位
- **执行方**：skill

### P22 开发验收业务失败退回开发且不回滚三类状态

- **含义**：tf-dev-check业务校验不通过时写开发验收=failed，后端联动开发=doing；dry-run/no-stage/已done/非planned/封版预检失败不写failed；不回滚独立需求验收/依赖回归/已知bug状态；--to 4失败即停。
- **判定式**：`dev_check业务失败 ∧ planned ∧ ¬done ∧ ¬dry_run ∧ ¬no_stage ∧ ¬seal_preflight失败 ⇒ dev_accept=failed ∧ dev=doing；三类状态不变`
- **实现位置**：`tf_dev_check`
- **反例**：dev-check失败只报错不写failed；或把验收/回归/bug状态一起回滚；或封版预检失败也写failed
- **执行方**：skill

## 需求 090

### P23 测试Agent选版建立唯一测试责任，不封版不写节点

- **含义**：tf-test-implement --select由测试Agent选版：前四灯done、版本planned、尚未选测试Agent、测试Agent有效入口+联测通过、非开发主体/贡献者；只写测试责任委派，不写节点、不封版、不改测试版本号；同一Agent幂等，换人拒绝。
- **判定式**：`select_test_agent ⇒ caller.role=test ∧ connectivity ∧ version.planned ∧ 前四灯done ∧ 未封存 ∧ 无既有test_agent；只写委派`
- **实现位置**：`tf_test_implement`
- **反例**：开发Agent选版；测试Agent参与开发后自测；选版时改节点/封版/改测试版本号；换人覆盖测试责任
- **执行方**：skill

### P24 测试实施从闭合用例清单生成run，不封版

- **含义**：受管版本测试实施前由已选测试Agent调用test-runs从闭合版本.用例清单补齐run（<版本>--<用例>，todo）并追加版本.测试用例；幂等；不派生case、不改清单；测试实施不封版。未选测试Agent拒绝。
- **判定式**：`test_implement执行 ⇒ 已选测试Agent ∧ test_runs从ver.用例清单补齐run ∧ 幂等 ∧ 不封版；未选⇒拒绝`
- **实现位置**：`tf_test_implement`
- **反例**：未选测试Agent就生成run/执行；测试阶段从spec派生case；测试实施自动封版；重复生成重复run
- **执行方**：skill

## 需求 091

### P25 测试验收只看测试；失败先写failed，失败run经确认后由tf-register登记

- **含义**：tf-test-check只读ver/run/case，不读依赖需求/缺陷旁证，不自动登记变更回归bug；通过条件为run全done且每条pass或有效放行；不通过先写测试验收=failed，再按完成但未通过的run逐条生成bug候选经tf-register出确认单（不写）；用户确认后带--confirm由tf-register写入，来源test，一条失败run一条bug。
- **判定式**：`test_check ⇒ 只读ver/run/case ∧ (不通过⇒先failed∧未确认不写bug) ∧ (确认⇒tf_register按confirmation_id写)；不再读dep/bug旁证`
- **实现位置**：`tf_test_check`
- **反例**：test-check自动写bug/登记变更回归bug/读缺陷或依赖阻断验收；未确认就写bug；把待执行run当bug候选
- **执行方**：skill

### P26 tf-test-implement --to 2 两灯编排

- **含义**：tf-test-implement默认--to 1只做测试实施；--to 2（--execute-until 2）在第5灯done后内部调用tf-test-check完成测试验收；测试验收失败时停止并返回失败用例bug确认信息（不写bug）；测试灯未done不调用测试验收；dry-run不调用；--select不与--to 2同用。
- **判定式**：`test_implement(--to=2) ∧ 测试灯done ⇒ 内部tf_test_check；失败⇒停并带bug_confirmation；测试未done⇒不调用；dry_run⇒不调用`
- **实现位置**：`tf_test_implement`
- **反例**：测试实施未done仍推进测试验收；两灯失败自动登记bug；dry-run调用测试验收；--select与--to 2同用
- **执行方**：skill

## 需求 092

### P27 发布产git tag+GitHub Release，关闭过程稿置dropped并留关闭理由/时间

- **含义**：tf-release发布条件不变（六节点全done+本版发现数=0）；缺本版发现数字段直接拒绝发布（097起不退化只看六节点）；--apply打git tag、推送、创建GitHub Release、经发布领域命令写released/发布时间，不构建软件包/镜像、不部署；发布成功自动关闭版本号更低、其它planned未封版过程稿。关闭=发布状态dropped+关闭理由+关闭时间，不删行不改六灯；released/已封版不可关闭；--close/--close-drafts需--apply和--reason。
- **判定式**：`release_apply ⇒ gate ∧ 本版发现数可读 ∧ 版本号一致 ∧ 干净树 ∧ git tag+push ∧ GitHub Release ∧ released ∧ 自动关闭更低planned未封版过程稿；缺字段⇒拒绝；close ⇒ planned ∧ 未封版 ∧ dropped+关闭理由+关闭时间`
- **实现位置**：`tf_release`
- **反例**：发布仍构建镜像/软件包；关闭已发布或已封版版本；关闭无理由/时间；不清理更低过程稿；发布旧版本过程稿
- **执行方**：skill

## 需求 093

### P28 范围调整退回第2灯且保留用例与状态

- **含义**：tf-lifecycle unlink/split/drop只对活动未封版版本退第2灯：重置测试设计/开发/开发验收/测试/测试验收为todo，版本需求设计保持done；允许窗口planned、未封版、测试/测试验收todo、开发验收非done；保留用例/用例清单/run/测试版本号/缺陷关联；不回滚三类状态；cleanup不退灯；已发布/已封版/测试已开始/开发验收done拒绝。
- **判定式**：`unlink/split/drop(活动版本) ⇒ 灯2-6=todo ∧ 灯1=done ∧ 保留用例/清单/run/测试版本号/缺陷 ∧ 状态不回滚；cleanup ⇏ 退灯；ineligible ⇒ 拒绝零写入`
- **实现位置**：`tf_lifecycle`
- **反例**：退回第1灯；退灯时删用例/run/测试版本号；回滚验收accepted/bug closed；已封版或测试已开始仍退灯；cleanup退灯
- **执行方**：skill

### P29 split承接需求经tf-register预览确认并原子写入

- **含义**：tf-lifecycle split用tf-register.build_plan校验承接需求并生成确认单（含承接需求+拆分记录）；--apply必须带匹配--confirm；确认后由后端一次事务创建承接需求+写拆分记录+活动版本退第2灯，失败整批回滚；split不改版本关联。
- **判定式**：`split_apply ⇒ 确认单含承接需求+拆分记录 ∧ confirm匹配 ∧ 后端原子(split+rollback)；不匹配/缺confirm⇒零写入`
- **实现位置**：`tf_lifecycle`
- **反例**：split绕过tf-register/确认单直接写；两段写入非原子；确认号不匹配仍写；split自动改版本关联
- **执行方**：skill

## 需求 094

### P30 bug默认发现版本、最后一灯绿转红并废弃版本

- **含义**：tf-register新bug未指定发现版本时取最新已完成版本（前五灯done、最后一灯done/failed，不按发布状态过滤，版本号最大；无候选拒绝）；确认单展示found_version_source与version_effect；发现版本最后一灯done时，登记后测试验收=failed、发布状态=dropped并写关闭理由/时间（含封版/已发布），由tf-register内部调用tf-release --drop-for-bug执行；最后一灯failed只登记；released→planned仍禁止；只改上述字段保留其余数据。
- **判定式**：`register_new_bug ∧ found_version缺省 ⇒ 最新已完成版本；last_light=done ⇒ 确认后 测试验收=failed ∧ 发布状态=dropped ∧ 关闭理由/时间（tf-release drop-for-bug）；released→planned禁止`
- **实现位置**：`tf_register`
- **反例**：默认发现版本取错/过滤released；最后一灯done登记bug后仍绿；封版或已发布版本不转红不废弃；直接PATCH版本绕过tf-release；released改回planned；回滚其他节点/范围/用例
- **执行方**：skill

## 需求 095

### P31 发布写released必须经发布领域命令；封版查询认交付对象

- **含义**：board@6项目的发布状态=released只能由后端发布领域命令POST /api/agent/projects/{p}/versions/{v}/release写入；tf-release --apply校验门禁/版本号/干净树并打tag/推送/创建GitHub Release后调用该命令；发布命令/封版发布必须按computed_values有效值（override优先）并同时检查本版发现关系，本版发现数非0或关系非空则拒绝；查询deliveries/by-version的HTTP200裸交付对象即视为已封版，404为未封版；通用行写仍不得置released，released→planned仍禁止。
- **判定式**：`tf_release_apply ⇒ git tag+push+GitHub Release ∧ POST version/release(领域命令) ∧ 六灯done ∧ 有效发现数=0 ∧ 本版发现空 ⇒ released；sealed探查=HTTP200交付对象；generic write released ⇒ 拒绝`
- **实现位置**：`version_release`
- **反例**：tf-release通用PATCH写released被拒/绕过发布命令；只读row_records导致发现数校验失效；把200裸交付当failed导致封版跳过/拒绝失效；released改回planned
- **执行方**：engine

## 需求 097

### P32 ③开发闸门closed/passed、⑤⑥空清单限制与发布缺字段fail-closed

- **含义**：开发节点置done时本版缺陷必须全部closed、变更单必须全部passed（097收紧，不再接受fixing/verifying/doing）；测试/测试验收置done时，若本版独立需求管理或关联的已知bug非空且无run执行记录则拒绝，仅无独立规格且无已知缺陷（如纯变更/回归）允许空清单；未封版版本⑥按run判据、已封版版本仍校验必测用户旅程；tf-release缺本版发现数字段直接拒绝发布，不退化只看六节点。
- **判定式**：`dev.done ⇒ bug全部closed ∧ dep全部passed；test/test_accept.done ∧ 空run ∧ (有规格∨有已知bug) ⇒ 拒绝；缺found_count ⇒ release拒绝；未封版⑥ ⇒ 不要求journey；封版⑥ ⇒ journey门禁`
- **实现位置**：`version_stage`
- **反例**：fixing/verifying/doing时③点绿；有规格或已知bug但空清单把⑤⑥点绿；缺本版发现数字段仍发布；未封版版本被误要求journey或封版版本跳过journey
- **执行方**：engine

## 需求 098

### P33 用户旅程失败只返回缺陷候选与确认信息，不自动登记/否决/继任

- **含义**：旅程尝试outcome=fail时只记录失败尝试、run失败事实、attempt事件与revision递增，不自动创建缺陷、派修待办、继任版本/链接或delivery_vetoes；响应含defect_candidate（type=bug、标题/严重度/来源/发现版本/证据/用例/requires_confirmation/next_step）与requires_confirmation=true，defect_id/fix_work_id/successor为null、vetoed=false；登记须用户经tf-register确认单+确认号后续执行；同操作重放返回同一尝试/候选；重复失败只追加尝试；失败尝试继续阻断⑥；历史veto与后继只读接口兼容。
- **判定式**：`journey_fail ⇒ 记录attempt ∧ 返回defect_candidate ∧ requires_confirmation；不写bug/work/successor/veto；重放同回执；⑥遇failed attempt拒绝；用户确认后tf_register登记`
- **实现位置**：`journey_flow`
- **反例**：旅程失败自动建bug/派修/继任/永久否决；无确认号自动登记；失败后pass改判⑥通过；重放重复写；删除历史veto兼容读取
- **执行方**：engine

## 需求 099

### P34 项目配置仅管理口令；Agent Key显式scope且不能改项目名册

- **含义**：项目配置（名册/设备/入口/隔离/受管开关）写入仅接受管理口令/管理会话：/init/project只认有效X-Admin-Token，内部管理路由以admin身份调用save_project_init；任意Agent API Key（含scope含init或scope=None）一律403且零写入；未配置管理口令fail-closed 503、错误口令401；create_agent签发Agent Key显式scope=[init,work,delivery]，不再产生scope=None新Key；配置写权限不由Agent scope授予；tf-init onboard保存配置使用管理口令。
- **判定式**：`POST /init/project ⇒ 有效X-Admin-Token ∧ caller.auth_mode=admin；AgentKey ⇒ 403零写入；create_agent.key.scope≠None ∧ ⊇{init,work,delivery}；onboard.save ⇒ admin_token`
- **实现位置**：`init_flow`
- **反例**：Agent Key改名册/隔离；scope=None或scope=init越权写配置；create_agent签发scope=None；onboard拿Agent Key保存配置；无/错管理口令放行
- **执行方**：engine

## 需求 100

### P35 交付资格统一、发现数fail-closed、⑤⑥设计覆盖与④清单冻结

- **含义**：封版交付资格由同一只读函数判定并被⑥、交付发布、版本发布共用：检查历史否决、未解除阻塞、全部失败尝试（含无case_id独立反例与⑥后新失败）、必测覆盖与有效通过证据、封版清单摘要、归档原件摘要；封版版本经版本发布命令同时写版本与交付released。发现数字段缺失、无有效计算值、非整数、负值或发现关系非空一律拒绝发布；tf-release在标签/GitHub Release前调用后端只读预检，记账后刷新回读状态/时间，不一致或未知时不关闭过程稿。⑤⑥在用例清单非空时逐条核对本版本执行记录覆盖、前缀/用例号/用例关联一致、无重复错链，清单外记录报告拒绝；④核对清单（缺失/重复/引用不存在拒绝，有范围且无run时不能为空），④后或封版后通用写不得改用例清单/测试用例（103修复：仅授权测试执行命令version.test_runs.materialize可据闭合设计清单追加run并窄放行更新版本.测试用例），已发布冻结含用例清单；封版manifest优先取设计清单用例与最低验收项。
- **判定式**：`⑥/交付发布/版本发布 ⇒ 同一delivery_eligibility_problems；封版版本发布 ⇒ version+delivery同事务released；缺/无效found_count或关系非空 ⇒ release拒绝；tf-release预检后tag+Release+回读一致才清理；⑤⑥覆盖清单；④后用例清单冻结；封版cases取设计清单`
- **实现位置**：`journey_flow`
- **反例**：独立反例失败仍⑥done；⑥后失败仍发布；两个发布入口分叉；缺发现数字段发布；设计清单2例只执行1例仍⑤done；④后改清单；封版按run而非设计清单
- **执行方**：engine

## 需求 101

### P36 等待确认即停、确认单绑定行基线、同批同目标不重复、混合版逐项证据预检

- **含义**：tf-dev-plan新需求预览等待用户确认时明确awaiting_confirmation并立即结束，--to 2/4不得执行内部技能或改灯位/清单；--new-requirement只接受需求类型，bug输入拒绝并提示--bug/tf-register。tf-register对in_place需求与追加bug把预览时目标行原值摘要写入确认单，目标行变化或确认号不匹配时旧确认失效、保留中间值；同一批多次更新同一目标在预览预检拒绝并零写入。tf-dev-plan对所有含缺陷的版本逐条查复现证据；tf-dev-implement在写三类状态前统一收集缺陷/变更缺项（单测fail、na无剩余事项依据、剩余事项未清、变更未passed/缺回归证据）并零写失败；有依据的na保留理由关闭；④旧约verifying例外仅限旧契约。
- **判定式**：`dev_plan预览等待 ⇒ awaiting_confirmation ∧ 不执行--to内部技能；new_requirement.type=bug ⇒ 拒绝；register.update基线变化 ⇒ 拒绝 ∧ 中间值保留；同批同目标重复 ⇒ 预览拒绝零写入；混合版缺缺陷证据 ⇒ ①拒绝；dev_implement缺项 ⇒ 零写状态；旧约verifying例外 ⇏ board@6`
- **实现位置**：`tf_dev_plan`
- **反例**：预览后--to 2继续推进②；--new-requirement塞bug；旧确认覆盖已改条款；同批追加同bug丢A；混合版跳过缺陷证据；项目级测试成功覆盖bug fail清剩余事项
- **执行方**：skill

## 需求 102

### P37 配置拒绝留审计/隔离声明白名单/凭据不落报告/受管run角色与批写归属/scope矩阵

- **含义**：R08：/init/project拒绝路径（Agent Key 403/AdminDisabled 503/AdminError 401）写脱敏失败审计；成功路径做冻结检查与写入代次；管理写isolation只接受entry_id/credential/process/data/basis声明字段，拒绝unknown与verified结论，independent_proven只由联测/实测计算；defaults非空拒绝且管理写不覆盖既有分工；tf-init onboard报告/stdout/错误/审计不含API Key明文，明文只写0600一次性凭据文件，报告仅主体/凭据引用/文件路径。R09：受管项目run写入（非internal）仅本版最新有效测试责任Agent且版本测试验收=todo可写，撤权/重派/退灯/开发贡献冲突按最新事实判定；节点failed迁移与doing/done同等角色校验；批写先统一核对目标表同项目且与凭据项目一致，跨项目整批零写入；board@6动作scope矩阵补version.*需init/work/delivery之一。
- **判定式**：`/init/project拒绝 ⇒ 1条脱敏write_audit；isolation管理写 ⇒ 白名单∧非verified；onboard明文 ⇏ stdout/report/audit ∧ 0600文件；受管run写 ⇒ 最新effective test_agent=subject ∧ ⑥=todo ∧ 非internal；节点failed ⇒ 角色校验；batch ⇒ 同项目∧匹配key项目；version.* ⇒ scope∈{init,work,delivery}`
- **实现位置**：`init_flow`
- **反例**：配置403无审计；管理口令写verified隔离结论/independent_proven；onboard报告打印API Key；开发Key改run/置⑥failed；批写跨项目；无scope Key调用version动作
- **执行方**：engine

## 需求 104

### P38 版本号比较统一与历史缺陷校验；①②当前范围/覆盖服务端门禁

- **含义**：R11：版本创建、追加、默认发现版、关闭与发布共用同一版本号定义：支持v主.次.修、四段数字与-/+后缀，按数字段元组比较；版本创建必须为可解析版本号；历史缺陷必须存在、状态open/fixing、发现版本号非空且每个发现版本存在于版本表并严格早于目标版本；创建与追加共用同一校验，失败零写入、已挂缺陷重复追加幂等；tf-register默认发现版与tf-release关闭/--before同序。R14：API Key/受管写路径在①置done前校验当前独立需求/依赖需求/已知缺陷范围非空且本版缺陷有复现证据；②置done前重查范围非空，若有用例清单字段核对每个独立需求至少一条来源用例、每个已知缺陷有关联用例且全部纳入清单；退灯/拆分/实际追加后按当前范围重判，①done不豁免②；纯变更且范围非空允许空清单；无变化重放不触发；旧X-Agent-Id兼容路径与缺清单字段旧契约保持旧行为。
- **判定式**：`version_key(supports v?d+(.d+){2,}([-+]suffix)?)；create/append history_bug ⇒ exists∧open/fixing∧found exists∧key(found)<key(target)；plan done(key路径) ⇒ range≠∅∧bug evidence；test_design done(key路径) ⇒ range≠∅∧spec covered∧bug cases⊆manifest；replay unchanged ⇒ no revalidate；legacy X-Agent-Id ⇒ 旧行为`
- **实现位置**：`version_stage`
- **反例**：未来/同版/已关闭/未知发现版缺陷可挂入版本；1.10.0被当成小于1.9.0；空版本或退灯后空范围直接推进①②；缺来源用例/缺缺陷关联用例仍完成②；无变化重放被新校验误拦
- **执行方**：engine

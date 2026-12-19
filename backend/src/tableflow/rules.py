"""看板规则清单（040）：契约 YAML 表达不了的规则，在这里编号、说明、指向实现。

这是**唯一来源**。引擎按这些规则判定，文档 `specs/019-test-contract/rules.md` 由
`backend/scripts/render_rules.py` 从本文件生成，技能只转述引擎返回的规则号，不复制判定。

每条规则四个要素（040 FR-002）：

- ``id``          规则号，出现在所有拒绝信息里；
- ``meaning``     一句话含义；
- ``expr``        判定式，能照着写测试；
- ``impl``        实现位置（模块.函数）；
- ``counterexample`` 一个应被拒绝的具体输入，便于人工与自动化回归。

``enforced`` 说明由谁执行：``engine`` 表示写入期拦截（任何路径都绕不过），
``skill`` 表示只在技能流程里校验。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    meaning: str
    expr: str
    impl: str
    counterexample: str
    enforced: str
    since: str


RULES: tuple[Rule, ...] = (
    # ---------- 交付唯一性与先后（033） ----------
    Rule(
        id="C1",
        title="独立需求跨版本唯一",
        meaning="同一独立需求在所有版本的「独立需求管理」中最多出现一次。",
        expr="count({ver | spec_id ∈ ver.specs}) ≤ 1",
        impl="board_rules._validate_version_row / _check_once",
        counterexample="026-AR 已属 v0.7.1，再把它加入 v0.8.0 的独立需求管理",
        enforced="engine",
        since="033",
    ),
    Rule(
        id="C2",
        title="依赖需求跨版本唯一",
        meaning="同一依赖需求在所有版本的「依赖需求管理」中最多出现一次。",
        expr="count({ver | dep_id ∈ ver.changes}) ≤ 1",
        impl="board_rules._validate_version_row / _check_once",
        counterexample="DEP-06-BR 已属 v0.7.3，再把它加入另一个版本",
        enforced="engine",
        since="033",
    ),
    Rule(
        id="C3",
        title="依赖需求不早于其独立需求",
        meaning="依赖需求所在版本不得早于其关联的任一独立需求所在版本；允许同版本。",
        expr="ver(dep) ≥ max(ver(indep) | indep ∈ dep.specs)",
        impl="board_rules._check_dep_after_spec",
        counterexample="026-AR 交付于 v0.7.1，把关联它的依赖需求挂到 v0.7.0",
        enforced="engine",
        since="033",
    ),
    Rule(
        id="C4",
        title="依赖需求只关联已验收的规格",
        meaning="依赖需求的前提是目标规格已 accepted；未验收时按 in_place 直接改规格。",
        expr="∀spec ∈ dep.specs: spec.acceptance == accepted",
        impl="spec_lifecycle._validate_dep",
        counterexample="034-AR 仍是 pending，为它新开一条依赖需求",
        enforced="engine",
        since="033",
    ),
    # ---------- 独立需求生命周期（034） ----------
    Rule(
        id="L1",
        title="dropped 是终态",
        meaning="已放弃的独立需求不得改回 pending/accepted/rejected。",
        expr="previous.acceptance == dropped ⇒ merged.acceptance == dropped",
        impl="spec_lifecycle._validate_indep",
        counterexample="034-AR 已 dropped，再把它改成 accepted",
        enforced="engine",
        since="034",
    ),
    Rule(
        id="L2",
        title="放弃须写理由与时间",
        meaning="置 dropped 时必须同时给出放弃理由与放弃时间。",
        expr="merged.acceptance == dropped ⇒ 放弃理由 ≠ '' ∧ 放弃时间 ≠ null",
        impl="spec_lifecycle._validate_indep",
        counterexample="只把验收状态改成 dropped，不给理由和时间",
        enforced="engine",
        since="034",
    ),
    Rule(
        id="L3",
        title="放弃前须摘除版本关联",
        meaning="仍在某个版本里的独立需求不能直接放弃。",
        expr="merged.acceptance == dropped ⇒ {ver | spec ∈ ver.specs} == ∅",
        impl="spec_lifecycle._versions_holding",
        counterexample="034-AR 还挂在 v0.8.0，就直接置 dropped",
        enforced="engine",
        since="034",
    ),
    Rule(
        id="L4",
        title="已放弃的需求不得挂版本",
        meaning="dropped 的独立需求不能再加入任何版本。",
        expr="merged.acceptance == dropped ⇒ spec ∉ ver.specs",
        impl="spec_lifecycle._validate_version",
        counterexample="把已 dropped 的 034-AR 加入 v0.8.0",
        enforced="engine",
        since="034",
    ),
    Rule(
        id="L5",
        title="已放弃的规格不得新开依赖需求",
        meaning="能力未建立时没有可修改的对象，要重做请新建独立需求。",
        expr="∀spec ∈ dep.specs: spec.acceptance ≠ dropped",
        impl="spec_lifecycle._validate_dep",
        counterexample="为已 dropped 的 034-AR 新建 DEP-09-BR",
        enforced="engine",
        since="034",
    ),
    Rule(
        id="L6",
        title="拆分只在未验收时允许",
        meaning="已 accepted 的需求不接受拆分，范围变化走依赖需求。",
        expr="拆分记录 ≠ '' ∧ previous ≠ '' ⇒ merged.acceptance ≠ accepted",
        impl="spec_lifecycle._validate_indep",
        counterexample="036-AR 已 accepted，还给它写拆分记录",
        enforced="engine",
        since="034",
    ),
    # ---------- 阶段证据（038） ----------
    Rule(
        id="S1",
        title="阶段置 done 须有证据",
        meaning="阶段状态从非 done 变为 done 时，阶段证据必须有对应的非空行。",
        expr="merged.stage[k] == done ∧ previous.stage[k] ≠ done ⇒ evidence[k] ≠ ''",
        impl="stage_evidence.validate_row_write",
        counterexample="speckit-plan状态 从 todo 改为 done，阶段证据里没有 plan= 开头的行",
        enforced="engine",
        since="038",
    ),
    Rule(
        id="S2",
        title="复用产物的来源版本必须有效",
        meaning="复用既有产物时，证据必须写明来源版本，且来源版本必须等于当前宪法版本；不存在重新确认豁免。",
        expr="evidence[k].startswith('reused:') ⇒ @<version> == 宪法版本",
        impl="stage_evidence._check_reuse",
        counterexample="宪法版本已升到 v2，证据仍写 reused:.specify/memory/constitution.md@v1",
        enforced="engine",
        since="038",
    ),
    # ---------- 依赖需求变更流（037） ----------
    Rule(
        id="D1",
        title="回归置 passed 须完成完整变更",
        meaning="受影响条款、一致性检查、集成验收三项都必须非空。",
        expr="merged.regress == passed ∧ previous.regress ≠ passed ⇒ 三项均非空",
        impl="change_flow.validate_row_write",
        counterexample="DEP-A 从 doing 改成 passed，三项流程字段全空",
        enforced="engine",
        since="037",
    ),
    Rule(
        id="D2",
        title="规格修订 not_needed 须写判定依据",
        meaning="声明本次改动不产生规格内容变化时，必须写明依据。",
        expr="merged.spec_revision == not_needed ∧ previous ≠ not_needed ⇒ 证据 ≠ ''",
        impl="change_flow.validate_row_write",
        counterexample="规格修订选 not_needed，证据为空",
        enforced="engine",
        since="037",
    ),
    # ---------- 项目层团队（080） ----------
    Rule(
        id="P1",
        title="Agent必须有设备归属",
        meaning="项目层每个Agent必须归属一台存在的设备，不能悬空。",
        expr="∀agent ∈ project.agents: agent.device_id ∈ project.devices",
        impl="init_flow.save_project_init",
        counterexample="保存 agent-a 时省略 device_id",
        enforced="engine",
        since="080",
    ),
    Rule(
        id="P2",
        title="受管试点创建阶段不要求项目默认对或联测",
        meaning="新项目开启受管试点时，不再把项目默认开发/验收对、默认路径联测作为前提；这些条件留给版本层。",
        expr="initialize(managed_pilot=true) ⇒ 不要求 defaults.dev/test ∧ 不要求 acknowledged drill",
        impl="init_flow.save_project_init",
        counterexample="空项目没有项目默认对和联测记录，开启受管试点被拒",
        enforced="engine",
        since="080",
    ),
    Rule(
        id="P3",
        title="新项目onboard必须开启受管试点",
        meaning="新项目通过onboard初始化团队后，项目必须处于受管试点模式。",
        expr="onboard(project) ⇒ managed_pilot=true",
        impl="tf-init.cmd_onboard",
        counterexample="onboard 创建项目后 managed_pilot=false",
        enforced="skill",
        since="080",
    ),
    Rule(
        id="P4",
        title="新项目至少一个开发Agent和一个测试Agent",
        meaning="新项目团队必须同时具备开发角色和测试角色，才能进入后续版本流程。",
        expr="onboard(project) ⇒ count(devAgents) ≥ 1 ∧ count(testAgents) ≥ 1",
        impl="tf-init._onboard_roster",
        counterexample="名册只有开发Agent，没有测试Agent",
        enforced="skill",
        since="080",
    ),
    # ---------- Agent连通性校验（081） ----------
    Rule(
        id="P5",
        title="未联测Agent不得创建版本",
        meaning="受管项目的版本创建者必须已有当前有效的Agent到平台连通性证明；旧收发演练兼容已清退。",
        expr="managed_pilot ∧ create_version(agent) ⇒ current_connectivity(agent)",
        impl="version_create.create_version",
        counterexample="新项目Agent没有连通性记录，直接创建版本",
        enforced="engine",
        since="081",
    ),
    Rule(
        id="P6",
        title="联测必须由Agent自己的项目Key发起",
        meaning="连通性校验由项目Key识别Agent和入口，不能由管理员、另一个Agent或旧X-Agent-Id标签代发。",
        expr="connectivity_check ⇒ key.auth_mode=key ∧ key.project_id=project ∧ key.subject_id ∈ project.agents ∧ entry.credential_ref=key.id",
        impl="init_flow.record_connectivity_check",
        counterexample="用另一Agent的Key或旧X-Agent-Id标签记录连通性校验",
        enforced="engine",
        since="081",
    ),
    # ---------- 需求与bug统一登记（082） ----------
    Rule(
        id="P7",
        title="需求登记不挂版本",
        meaning="tf-register只登记独立需求或依赖需求本身；目标版本归属留给开发过程，登记动作不改版本关系。",
        expr="register_requirement ⇒ 不接收版本字段 ∧ 不写 ver",
        impl="tf_register._normalize_item / _requirement_plan",
        counterexample="登记新需求时给 version 字段或把需求挂到版本",
        enforced="skill",
        since="082",
    ),
    Rule(
        id="P8",
        title="登记前先出确认单，确认后写入",
        meaning="任何登记写入都必须基于用户确认过的确认单；用户修改输入或看板状态变化后必须重新预览。",
        expr="registration_write ⇒ confirmation_id == build_plan(items).confirmation_id",
        impl="tf_register.apply_plan / main",
        counterexample="不带预览确认号直接 --apply 写入",
        enforced="skill",
        since="082",
    ),
    Rule(
        id="P9",
        title="bug登记字段完整且来源只有两值",
        meaning="新登记bug必须填标题、状态open、严重度、来源、发现版本、证据；来源只能是测试发现(test)或手工登记(manual)。",
        expr="bug.create ⇒ title≠'' ∧ status=open ∧ severity∈枚举 ∧ source∈{test,manual} ∧ found_version存在 ∧ evidence≠''",
        impl="tf_register._bug_plan",
        counterexample="bug缺证据，或来源写成 review",
        enforced="skill",
        since="082",
    ),
    Rule(
        id="P10",
        title="重复bug只追加证据",
        meaning="指定已有bug编号时只追加证据和可选关联，不新建行，不改标题、来源、严重度、状态和首次发现版本。",
        expr="append_bug(existing) ⇒ 不创建新行 ∧ found_version 保持不变",
        impl="tf_register._bug_plan",
        counterexample="用已有bug编号创建新行，或顺手改掉首次发现版本",
        enforced="skill",
        since="082",
    ),
    # ---------- 版本范围追加（084） ----------
    Rule(
        id="P11",
        title="版本范围追加只允许在测试阶段前",
        meaning="已有版本只在发布状态planned、开发验收未通过、测试/测试验收均为todo且未封版时可以追加需求/历史bug；开发验收failed允许重置。",
        expr="append_scope(version) ⇒ planned ∧ dev_accept∈{todo,doing,failed} ∧ test=todo ∧ test_accept=todo ∧ 未封版",
        impl="version_scope.append_scope",
        counterexample="版本已进入测试阶段，或开发验收done/已封版/已发布，仍尝试追加需求/bug",
        enforced="engine",
        since="084",
    ),
    Rule(
        id="P12",
        title="追加有新增时退回第一灯并保留用例",
        meaning="追加产生实际新增需求/bug时，版本需求设计、测试设计、开发、开发验收重置为todo，测试用例与run记录保留；同一次tf-dev-plan调用重推第一灯。",
        expr="append_scope(added≠∅) ⇒ 前四灯=todo ∧ 测试用例/run不清空 ∧ 同次tf-dev-plan重推第一灯",
        impl="version_scope.append_scope",
        counterexample="追加后不退回第一灯，或清空已有用例/run记录",
        enforced="engine",
        since="084",
    ),
    Rule(
        id="P13",
        title="追加bug只允许历史open/fixing缺陷",
        meaning="追加到版本的bug必须已登记、至少有一个发现版本且所有发现版本严格早于目标版本，状态只允许open/fixing；不修改bug任何字段。",
        expr="append_bug ⇒ found_version存在 ∧ found_version<target ∧ bug.status∈{open,fixing} ∧ bug字段不变",
        impl="version_scope.append_scope",
        counterexample="把发现版本为目标/未来版本或已关闭的bug挂到当前版本",
        enforced="engine",
        since="084",
    ),
    # ---------- 用例创建与bug用例关联（085） ----------
    Rule(
        id="P14",
        title="用例必须有唯一来源且来源存在（用例资产与版本解耦）",
        meaning="create-case创建的每条用例必须且只能带来源独立需求/来源依赖需求/来源bug之一；来源目标行必须存在；不检查来源版本关联、发现版本或第四灯状态。",
        expr="create_case ⇒ source∈{来源独立需求,来源依赖需求,来源bug} ∧ 来源存在",
        impl="tf_create_case",
        counterexample="同一用例填多个来源/无来源，或来源行不存在仍创建用例",
        enforced="skill",
        since="085",
    ),
    Rule(
        id="P15",
        title="bug用例关联只写bug.关联用例",
        meaning="bug-link-case只把已存在的用例追加到bug.关联用例；支持多个用例、重复幂等、一个用例可挂多个bug；不创建用例、不改用例来源字段、不改bug其他字段。",
        expr="bug_link_case ⇒ 追加 bug.关联用例 ∧ 不创建case ∧ 不改case来源字段 ∧ 不改bug其他字段",
        impl="tf_bug_link_case",
        counterexample="通过bug关联流程创建用例，或顺手修改用例来源字段/bug状态",
        enforced="skill",
        since="085",
    ),
    Rule(
        id="P16",
        title="用户自建bug验证用例双向写入，复用用例只写bug侧",
        meaning="用户自建bug产生的验证用例：create-case写case.来源bug，bug-link-case写bug.关联用例；test-check发现bug复用已有用例时只写bug.关联用例，不改用例原来的来源独立需求/来源依赖需求。",
        expr="user_bug_case ⇒ case.来源bug=bug ∧ bug.关联用例∋case；reuse_case ⇒ 只写bug.关联用例",
        impl="tf_create_case",
        counterexample="复用规格用例时把它的来源改成来源bug，或用户自建bug用例只写单边",
        enforced="skill",
        since="085",
    ),
    Rule(
        id="P17",
        title="bug登记内部调用用例能力，不直接写bug.关联用例",
        meaning="tf-register的bug登记/追加不直接写bug.关联用例；已有cases由内部调用tf-bug-link-case写入；manual来源bug按tf-create-case创建来源bug验证用例后再经tf-bug-link-case关联；test来源bug只复用已有用例、不创建；确认单不展示用例、不新增new_cases输入；不写目标版本。",
        expr="register_bug ⇒ 不直接写bug.关联用例 ∧ 已有用例→bug_link_case ∧ manual→create_case(source=bug)+bug_link_case ∧ test→只bug_link_case ∧ 确认单无cases",
        impl="tf_register",
        counterexample="tf-register直接拼写关联用例，或test bug创建新用例，或确认单展示用例/新增new_cases字段",
        enforced="skill",
        since="086",
    ),
    # ---------- 版本用例清单与第四灯闭合（087） ----------
    Rule(
        id="P18",
        title="版本用例清单显式承载，第四灯通过即闭合",
        meaning="版本表以`用例清单`(→case)记录设计阶段用例、`测试用例`(→run)记录测试实施；tf-test-plan内部调用tf-create-case并只写`用例清单`，不建run；第四灯`开发验收=done`后拒绝追加，四灯前追加保持第二灯done、第三/四灯退回todo；tf-dev-check第四灯发布测试版本并闭合校验（规格有来源用例、已知bug全部关联用例入清单）。",
        expr="test_plan ⇒ 写ver.用例清单 ∧ 不写run/测试用例 ∧ (dev_accept=done ⇒ 不新增case) ∧ (dev_accept≠done ∧ 新增 ⇒ 测试设计保持done ∧ 开发/开发验收=todo)",
        impl="tf_test_plan",
        counterexample="第四灯绿后继续向版本追加用例；或测试设计阶段直接创建run；或版本无显式用例清单",
        enforced="skill",
        since="087",
    ),
    # ---------- 存量字段迁移（088） ----------
    Rule(
        id="P19",
        title="存量用例字段迁移幂等且保留值",
        meaning="存量项目迁移旧来源规格→来源独立需求（合并桥接后移除）、补来源依赖需求/来源bug/版本用例清单；旧清单从run回填且不覆盖已有清单；重复执行无新增动作；支持dry-run/apply/备份。",
        expr="migrate ⇒ 幂等 ∧ 保留旧来源值 ∧ 补依赖/bug/用例清单字段 ∧ 移除来源规格桥接(默认) ∧ 已有用例清单不被覆盖",
        impl="migrate_case_fields_088",
        counterexample="重复迁移重复加字段/改桥接值；或run回填覆盖已有用例清单；或丢失旧来源值",
        enforced="skill",
        since="088",
    ),
    # ---------- 状态写入职责与快捷编排（089） ----------
    Rule(
        id="P20",
        title="三类状态由开发实施写，开发验收只校验并发布测试包",
        meaning="tf-dev-implement开发收口写独立需求验收状态=accepted、依赖需求回归状态=passed、已知bug状态=closed+解决版本号=本版；tf-dev-check只校验不再代写，仍负责发布测试版本并校验/闭合版本用例清单；发布链路不再代关bug。",
        expr="dev_implement收口 ⇒ 验收=accepted ∧ 回归=passed ∧ bug=closed+fixed_version=version；dev_check ⇒ 只校验/发布测试版本/闭合清单 ∧ 不写三类状态；release ↛ 关bug",
        impl="tf_dev_implement",
        counterexample="dev-check代写验收状态；发布链路关闭bug；dev-implement不写三类状态",
        enforced="skill",
        since="089",
    ),
    Rule(
        id="P21",
        title="tf-dev-plan执行2/4灯内部编排前四灯",
        meaning="tf-dev-plan --to 2在第1灯成功后内部调用tf-test-plan；--to 4依次内部调用tf-test-plan→tf-dev-implement→tf-dev-check；同一开发主体/Key；失败即停；--dry-run不调用；--no-stage拒绝；前四灯归开发主体。",
        expr="dev_plan(has_list/append)成功 ∧ --to=2 ⇒ 内部tf_test_plan；--to=4 ⇒ 再加tf_dev_implement+tf_dev_check；失败即停；no_stage+to>1 ⇒ 拒绝",
        impl="tf_dev_plan",
        counterexample="--to 4跳过某灯；或用测试Agent身份/Key执行前四灯；或失败后继续后续灯位",
        enforced="skill",
        since="089",
    ),
    Rule(
        id="P22",
        title="开发验收业务失败退回开发且不回滚三类状态",
        meaning="tf-dev-check业务校验不通过时写开发验收=failed，后端联动开发=doing；dry-run/no-stage/已done/非planned/封版预检失败不写failed；不回滚独立需求验收/依赖回归/已知bug状态；--to 4失败即停。",
        expr="dev_check业务失败 ∧ planned ∧ ¬done ∧ ¬dry_run ∧ ¬no_stage ∧ ¬seal_preflight失败 ⇒ dev_accept=failed ∧ dev=doing；三类状态不变",
        impl="tf_dev_check",
        counterexample="dev-check失败只报错不写failed；或把验收/回归/bug状态一起回滚；或封版预检失败也写failed",
        enforced="skill",
        since="089",
    ),
    # ---------- 测试Agent选版与测试实施（090） ----------
    Rule(
        id="P23",
        title="测试Agent选版建立唯一测试责任，不封版不写节点",
        meaning="tf-test-implement --select由测试Agent选版：前四灯done、版本planned、尚未选测试Agent、测试Agent有效入口+联测通过、非开发主体/贡献者；只写测试责任委派，不写节点、不封版、不改测试版本号；同一Agent幂等，换人拒绝。",
        expr="select_test_agent ⇒ caller.role=test ∧ connectivity ∧ version.planned ∧ 前四灯done ∧ 未封存 ∧ 无既有test_agent；只写委派",
        impl="tf_test_implement",
        counterexample="开发Agent选版；测试Agent参与开发后自测；选版时改节点/封版/改测试版本号；换人覆盖测试责任",
        enforced="skill",
        since="090",
    ),
    Rule(
        id="P24",
        title="测试实施从闭合用例清单生成run，不封版",
        meaning="受管版本测试实施前由已选测试Agent调用test-runs从闭合版本.用例清单补齐run（<版本>--<用例>，todo）并追加版本.测试用例；幂等；不派生case、不改清单；测试实施不封版。未选测试Agent拒绝。",
        expr="test_implement执行 ⇒ 已选测试Agent ∧ test_runs从ver.用例清单补齐run ∧ 幂等 ∧ 不封版；未选⇒拒绝",
        impl="tf_test_implement",
        counterexample="未选测试Agent就生成run/执行；测试阶段从spec派生case；测试实施自动封版；重复生成重复run",
        enforced="skill",
        since="090",
    ),
    # ---------- 测试验收与两灯（091） ----------
    Rule(
        id="P25",
        title="测试验收只看测试；失败先写failed，失败run经确认后由tf-register登记",
        meaning="tf-test-check只读ver/run/case，不读依赖需求/缺陷旁证，不自动登记变更回归bug；通过条件为run全done且每条pass或有效放行；不通过先写测试验收=failed，再按完成但未通过的run逐条生成bug候选经tf-register出确认单（不写）；用户确认后带--confirm由tf-register写入，来源test，一条失败run一条bug。",
        expr="test_check ⇒ 只读ver/run/case ∧ (不通过⇒先failed∧未确认不写bug) ∧ (确认⇒tf_register按confirmation_id写)；不再读dep/bug旁证",
        impl="tf_test_check",
        counterexample="test-check自动写bug/登记变更回归bug/读缺陷或依赖阻断验收；未确认就写bug；把待执行run当bug候选",
        enforced="skill",
        since="091",
    ),
    Rule(
        id="P26",
        title="tf-test-implement --to 2 两灯编排",
        meaning="tf-test-implement默认--to 1只做测试实施；--to 2（--execute-until 2）在第5灯done后内部调用tf-test-check完成测试验收；测试验收失败时停止并返回失败用例bug确认信息（不写bug）；测试灯未done不调用测试验收；dry-run不调用；--select不与--to 2同用。",
        expr="test_implement(--to=2) ∧ 测试灯done ⇒ 内部tf_test_check；失败⇒停并带bug_confirmation；测试未done⇒不调用；dry_run⇒不调用",
        impl="tf_test_implement",
        counterexample="测试实施未done仍推进测试验收；两灯失败自动登记bug；dry-run调用测试验收；--select与--to 2同用",
        enforced="skill",
        since="091",
    ),
    # ---------- 发布/关闭过程稿（092） ----------
    Rule(
        id="P27",
        title="发布产git tag+GitHub Release，关闭过程稿置dropped并留关闭理由/时间",
        meaning="tf-release发布条件不变（六节点全done+本版发现数=0）；缺本版发现数字段直接拒绝发布（097起不退化只看六节点）；--apply打git tag、推送、创建GitHub Release、经发布领域命令写released/发布时间，不构建软件包/镜像、不部署；发布成功自动关闭版本号更低、其它planned未封版过程稿。关闭=发布状态dropped+关闭理由+关闭时间，不删行不改六灯；released/已封版不可关闭；--close/--close-drafts需--apply和--reason。",
        expr="release_apply ⇒ gate ∧ 本版发现数可读 ∧ 版本号一致 ∧ 干净树 ∧ git tag+push ∧ GitHub Release ∧ released ∧ 自动关闭更低planned未封版过程稿；缺字段⇒拒绝；close ⇒ planned ∧ 未封版 ∧ dropped+关闭理由+关闭时间",
        impl="tf_release",
        counterexample="发布仍构建镜像/软件包；关闭已发布或已封版版本；关闭无理由/时间；不清理更低过程稿；发布旧版本过程稿",
        enforced="skill",
        since="092",
    ),
    # ---------- 解除关联/拆分/退回第2灯（093） ----------
    Rule(
        id="P28",
        title="范围调整退回第2灯且保留用例与状态",
        meaning="tf-lifecycle unlink/split/drop只对活动未封版版本退第2灯：重置测试设计/开发/开发验收/测试/测试验收为todo，版本需求设计保持done；允许窗口planned、未封版、测试/测试验收todo、开发验收非done；保留用例/用例清单/run/测试版本号/缺陷关联；不回滚三类状态；cleanup不退灯；已发布/已封版/测试已开始/开发验收done拒绝。",
        expr="unlink/split/drop(活动版本) ⇒ 灯2-6=todo ∧ 灯1=done ∧ 保留用例/清单/run/测试版本号/缺陷 ∧ 状态不回滚；cleanup ⇏ 退灯；ineligible ⇒ 拒绝零写入",
        impl="tf_lifecycle",
        counterexample="退回第1灯；退灯时删用例/run/测试版本号；回滚验收accepted/bug closed；已封版或测试已开始仍退灯；cleanup退灯",
        enforced="skill",
        since="093",
    ),
    Rule(
        id="P29",
        title="split承接需求经tf-register预览确认并原子写入",
        meaning="tf-lifecycle split用tf-register.build_plan校验承接需求并生成确认单（含承接需求+拆分记录）；--apply必须带匹配--confirm；确认后由后端一次事务创建承接需求+写拆分记录+活动版本退第2灯，失败整批回滚；split不改版本关联。",
        expr="split_apply ⇒ 确认单含承接需求+拆分记录 ∧ confirm匹配 ∧ 后端原子(split+rollback)；不匹配/缺confirm⇒零写入",
        impl="tf_lifecycle",
        counterexample="split绕过tf-register/确认单直接写；两段写入非原子；确认号不匹配仍写；split自动改版本关联",
        enforced="skill",
        since="093",
    ),
    # ---------- bug默认发现版本与版本转红/废弃（094） ----------
    Rule(
        id="P30",
        title="bug默认发现版本、最后一灯绿转红并废弃版本",
        meaning="tf-register新bug未指定发现版本时取最新已完成版本（前五灯done、最后一灯done/failed，不按发布状态过滤，版本号最大；无候选拒绝）；确认单展示found_version_source与version_effect；发现版本最后一灯done时，登记后测试验收=failed、发布状态=dropped并写关闭理由/时间（含封版/已发布），由tf-register内部调用tf-release --drop-for-bug执行；最后一灯failed只登记；released→planned仍禁止；只改上述字段保留其余数据。",
        expr="register_new_bug ∧ found_version缺省 ⇒ 最新已完成版本；last_light=done ⇒ 确认后 测试验收=failed ∧ 发布状态=dropped ∧ 关闭理由/时间（tf-release drop-for-bug）；released→planned禁止",
        impl="tf_register",
        counterexample="默认发现版本取错/过滤released；最后一灯done登记bug后仍绿；封版或已发布版本不转红不废弃；直接PATCH版本绕过tf-release；released改回planned；回滚其他节点/范围/用例",
        enforced="skill",
        since="094",
    ),
    Rule(
        id="P31",
        title="发布写released必须经发布领域命令；封版查询认交付对象",
        meaning="board@6项目的发布状态=released只能由后端发布领域命令POST /api/agent/projects/{p}/versions/{v}/release写入；tf-release --apply校验门禁/版本号/干净树并打tag/推送/创建GitHub Release后调用该命令；发布命令/封版发布必须按computed_values有效值（override优先）并同时检查本版发现关系，本版发现数非0或关系非空则拒绝；查询deliveries/by-version的HTTP200裸交付对象即视为已封版，404为未封版；通用行写仍不得置released，released→planned仍禁止。",
        expr="tf_release_apply ⇒ git tag+push+GitHub Release ∧ POST version/release(领域命令) ∧ 六灯done ∧ 有效发现数=0 ∧ 本版发现空 ⇒ released；sealed探查=HTTP200交付对象；generic write released ⇒ 拒绝",
        impl="version_release",
        counterexample="tf-release通用PATCH写released被拒/绕过发布命令；只读row_records导致发现数校验失效；把200裸交付当failed导致封版跳过/拒绝失效；released改回planned",
        enforced="engine",
        since="095",
    ),
    Rule(
        id="P32",
        title="③开发闸门closed/passed、⑤⑥空清单限制与发布缺字段fail-closed",
        meaning="开发节点置done时本版缺陷必须全部closed、变更单必须全部passed（097收紧，不再接受fixing/verifying/doing）；测试/测试验收置done时，若本版独立需求管理或关联的已知bug非空且无run执行记录则拒绝，仅无独立规格且无已知缺陷（如纯变更/回归）允许空清单；未封版版本⑥按run判据、已封版版本仍校验必测用户旅程；tf-release缺本版发现数字段直接拒绝发布，不退化只看六节点。",
        expr="dev.done ⇒ bug全部closed ∧ dep全部passed；test/test_accept.done ∧ 空run ∧ (有规格∨有已知bug) ⇒ 拒绝；缺found_count ⇒ release拒绝；未封版⑥ ⇒ 不要求journey；封版⑥ ⇒ journey门禁",
        impl="version_stage",
        counterexample="fixing/verifying/doing时③点绿；有规格或已知bug但空清单把⑤⑥点绿；缺本版发现数字段仍发布；未封版版本被误要求journey或封版版本跳过journey",
        enforced="engine",
        since="097",
    ),
    Rule(
        id="P33",
        title="用户旅程失败只返回缺陷候选与确认信息，不自动登记/否决/继任",
        meaning="旅程尝试outcome=fail时只记录失败尝试、run失败事实、attempt事件与revision递增，不自动创建缺陷、派修待办、继任版本/链接或delivery_vetoes；响应含defect_candidate（type=bug、标题/严重度/来源/发现版本/证据/用例/requires_confirmation/next_step）与requires_confirmation=true，defect_id/fix_work_id/successor为null、vetoed=false；登记须用户经tf-register确认单+确认号后续执行；同操作重放返回同一尝试/候选；重复失败只追加尝试；失败尝试继续阻断⑥；历史veto与后继只读接口兼容。",
        expr="journey_fail ⇒ 记录attempt ∧ 返回defect_candidate ∧ requires_confirmation；不写bug/work/successor/veto；重放同回执；⑥遇failed attempt拒绝；用户确认后tf_register登记",
        impl="journey_flow",
        counterexample="旅程失败自动建bug/派修/继任/永久否决；无确认号自动登记；失败后pass改判⑥通过；重放重复写；删除历史veto兼容读取",
        enforced="engine",
        since="098",
    ),
    Rule(
        id="P34",
        title="项目配置仅管理口令；Agent Key显式scope且不能改项目名册",
        meaning="项目配置（名册/设备/入口/隔离/受管开关）写入仅接受管理口令/管理会话：/init/project只认有效X-Admin-Token，内部管理路由以admin身份调用save_project_init；任意Agent API Key（含scope含init或scope=None）一律403且零写入；未配置管理口令fail-closed 503、错误口令401；create_agent签发Agent Key显式scope=[init,work,delivery]，不再产生scope=None新Key；配置写权限不由Agent scope授予；tf-init onboard保存配置使用管理口令。",
        expr="POST /init/project ⇒ 有效X-Admin-Token ∧ caller.auth_mode=admin；AgentKey ⇒ 403零写入；create_agent.key.scope≠None ∧ ⊇{init,work,delivery}；onboard.save ⇒ admin_token",
        impl="init_flow",
        counterexample="Agent Key改名册/隔离；scope=None或scope=init越权写配置；create_agent签发scope=None；onboard拿Agent Key保存配置；无/错管理口令放行",
        enforced="engine",
        since="099",
    ),
    Rule(
        id="P35",
        title="交付资格统一、发现数fail-closed、⑤⑥设计覆盖与④清单冻结",
        meaning="封版交付资格由同一只读函数判定并被⑥、交付发布、版本发布共用：检查历史否决、未解除阻塞、全部失败尝试（含无case_id独立反例与⑥后新失败）、必测覆盖与有效通过证据、封版清单摘要、归档原件摘要；封版版本经版本发布命令同时写版本与交付released。发现数字段缺失、无有效计算值、非整数、负值或发现关系非空一律拒绝发布；tf-release在标签/GitHub Release前调用后端只读预检，记账后刷新回读状态/时间，不一致或未知时不关闭过程稿。⑤⑥在用例清单非空时逐条核对本版本执行记录覆盖、前缀/用例号/用例关联一致、无重复错链，清单外记录报告拒绝；④核对清单（缺失/重复/引用不存在拒绝，有范围且无run时不能为空），④后或封版后通用写不得改用例清单/测试用例（103修复：仅授权测试执行命令version.test_runs.materialize可据闭合设计清单追加run并窄放行更新版本.测试用例），已发布冻结含用例清单；封版manifest优先取设计清单用例与最低验收项。",
        expr="⑥/交付发布/版本发布 ⇒ 同一delivery_eligibility_problems；封版版本发布 ⇒ version+delivery同事务released；缺/无效found_count或关系非空 ⇒ release拒绝；tf-release预检后tag+Release+回读一致才清理；⑤⑥覆盖清单；④后用例清单冻结；封版cases取设计清单",
        impl="journey_flow",
        counterexample="独立反例失败仍⑥done；⑥后失败仍发布；两个发布入口分叉；缺发现数字段发布；设计清单2例只执行1例仍⑤done；④后改清单；封版按run而非设计清单",
        enforced="engine",
        since="100",
    ),
    Rule(
        id="P36",
        title="等待确认即停、确认单绑定行基线、同批同目标不重复、混合版逐项证据预检",
        meaning="tf-dev-plan新需求预览等待用户确认时明确awaiting_confirmation并立即结束，--to 2/4不得执行内部技能或改灯位/清单；--new-requirement只接受需求类型，bug输入拒绝并提示--bug/tf-register。tf-register对in_place需求与追加bug把预览时目标行原值摘要写入确认单，目标行变化或确认号不匹配时旧确认失效、保留中间值；同一批多次更新同一目标在预览预检拒绝并零写入。tf-dev-plan对所有含缺陷的版本逐条查复现证据；tf-dev-implement在写三类状态前统一收集缺陷/变更缺项（单测fail、na无剩余事项依据、剩余事项未清、变更未passed/缺回归证据）并零写失败；有依据的na保留理由关闭；④旧约verifying例外仅限旧契约。",
        expr="dev_plan预览等待 ⇒ awaiting_confirmation ∧ 不执行--to内部技能；new_requirement.type=bug ⇒ 拒绝；register.update基线变化 ⇒ 拒绝 ∧ 中间值保留；同批同目标重复 ⇒ 预览拒绝零写入；混合版缺缺陷证据 ⇒ ①拒绝；dev_implement缺项 ⇒ 零写状态；旧约verifying例外 ⇏ board@6",
        impl="tf_dev_plan",
        counterexample="预览后--to 2继续推进②；--new-requirement塞bug；旧确认覆盖已改条款；同批追加同bug丢A；混合版跳过缺陷证据；项目级测试成功覆盖bug fail清剩余事项",
        enforced="skill",
        since="101",
    ),
    Rule(
        id="P37",
        title="配置拒绝留审计/隔离声明白名单/凭据不落报告/受管run角色与批写归属/scope矩阵",
        meaning="R08：/init/project拒绝路径（Agent Key 403/AdminDisabled 503/AdminError 401）写脱敏失败审计；成功路径做冻结检查与写入代次；管理写isolation只接受entry_id/credential/process/data/basis声明字段，拒绝unknown与verified结论，independent_proven只由联测/实测计算；defaults非空拒绝且管理写不覆盖既有分工；tf-init onboard报告/stdout/错误/审计不含API Key明文，明文只写0600一次性凭据文件，报告仅主体/凭据引用/文件路径。R09：受管项目run写入（非internal）仅本版最新有效测试责任Agent且版本测试验收=todo可写，撤权/重派/退灯/开发贡献冲突按最新事实判定；节点failed迁移与doing/done同等角色校验；批写先统一核对目标表同项目且与凭据项目一致，跨项目整批零写入；board@6动作scope矩阵补version.*需init/work/delivery之一。",
        expr="/init/project拒绝 ⇒ 1条脱敏write_audit；isolation管理写 ⇒ 白名单∧非verified；onboard明文 ⇏ stdout/report/audit ∧ 0600文件；受管run写 ⇒ 最新effective test_agent=subject ∧ ⑥=todo ∧ 非internal；节点failed ⇒ 角色校验；batch ⇒ 同项目∧匹配key项目；version.* ⇒ scope∈{init,work,delivery}",
        impl="init_flow",
        counterexample="配置403无审计；管理口令写verified隔离结论/independent_proven；onboard报告打印API Key；开发Key改run/置⑥failed；批写跨项目；无scope Key调用version动作",
        enforced="engine",
        since="102",
    ),
    Rule(
        id="P38",
        title="版本号比较统一与历史缺陷校验；①②当前范围/覆盖服务端门禁",
        meaning="R11：版本创建、追加、默认发现版、关闭与发布共用同一版本号定义：支持v主.次.修、四段数字与-/+后缀，按数字段元组比较；版本创建必须为可解析版本号；历史缺陷必须存在、状态open/fixing、发现版本号非空且每个发现版本存在于版本表并严格早于目标版本；创建与追加共用同一校验，失败零写入、已挂缺陷重复追加幂等；tf-register默认发现版与tf-release关闭/--before同序。R14：API Key/受管写路径在①置done前校验当前独立需求/依赖需求/已知缺陷范围非空且本版缺陷有复现证据；②置done前重查范围非空，若有用例清单字段核对每个独立需求至少一条来源用例、每个已知缺陷有关联用例且全部纳入清单；退灯/拆分/实际追加后按当前范围重判，①done不豁免②；纯变更且范围非空允许空清单；无变化重放不触发；旧X-Agent-Id兼容路径与缺清单字段旧契约保持旧行为。",
        expr="version_key(supports v?d+(.d+){2,}([-+]suffix)?)；create/append history_bug ⇒ exists∧open/fixing∧found exists∧key(found)<key(target)；plan done(key路径) ⇒ range≠∅∧bug evidence；test_design done(key路径) ⇒ range≠∅∧spec covered∧bug cases⊆manifest；replay unchanged ⇒ no revalidate；legacy X-Agent-Id ⇒ 旧行为",
        impl="version_stage",
        counterexample="未来/同版/已关闭/未知发现版缺陷可挂入版本；1.10.0被当成小于1.9.0；空版本或退灯后空范围直接推进①②；缺来源用例/缺缺陷关联用例仍完成②；无变化重放被新校验误拦",
        enforced="engine",
        since="104",
    ),
)

BY_ID: dict[str, Rule] = {rule.id: rule for rule in RULES}


def get(rule_id: str) -> Rule | None:
    return BY_ID.get(rule_id)


def as_dicts(prefix: str | None = None) -> list[dict[str, object]]:
    """列出规则；``prefix`` 可按规则号前缀过滤（如 ``C`` 只看交付唯一性）。"""
    items = RULES if not prefix else tuple(r for r in RULES if r.id.startswith(prefix))
    return [asdict(rule) for rule in items]

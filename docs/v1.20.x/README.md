# TableFlow v1.20.x 总入口

> 本文件是 v1.20.x 系列的资料导航入口：14个场景台账、遗留问题、各版规格和文档审计从这里进入。**所有规则的唯一标准已统一到 [`docs/RULES.md`](../RULES.md)**；其他文件只作实现、历史或待清理材料。

**更新时间**：2026-12-17

## 一页看现状

| 版本 | 需求 | 内容 | 当前状态 |
|---|---|---|---|
| v1.20.0 | 080-AR | 项目层团队初始化；项目与版本解耦 | 六灯完成，发布状态`planned` |
| v1.20.1 | 081-AR | Agent自助连通性校验；未联测Agent不得创建版本 | 六灯完成，发布状态`planned` |
| v1.20.2 | 082-AR | `tf-register`统一登记需求与bug、确认单、重复追加 | A侧前四灯完成；B测试完成，测试验收`failed`；本版发现2个open bug（`BUG-v1.20.2-01`、`BUG-v1.20.2-02`）；待修复重验；测试版本`v1.20.2test` |
| v1.20.3 | 无新需求（修复版） | 修复`v1.20.2`的`BUG-v1.20.2-01`、`BUG-v1.20.2-02` | 前四灯`done`；两bug已`closed`；测试版本`v1.20.3test`；2条缺陷用例执行记录`todo`，待B复验；8091已部署`tableflow:1.20.3`（提交`d3f3169`）；原“版本创建”场景延后另行排期 |
| v1.20.4 | 083-AR | `tf-dev-plan`创建版本、开发责任、挂接需求/历史bug、旧接口清退 | 规格/计划/任务、代码与旧接口清退完成，后端/前端回归通过；8090已部署`tableflow:1.20.4`；新项目`tableflow2`承载`v1.20.4`，挂`083-AR`，前四灯`done`（`版本需求设计/测试设计/开发/开发验收`），`083-AR`验收`accepted`，`测试版本号=v1.20.4test`；第5、6灯`todo`，等测试Agent选择（不在本版）；未封版；旧`tableflow`保留未迁移 |
| v1.20.5 | 084-AR | 向已有版本追加需求/历史bug、退回第一灯并同次重推 | 规格/计划/任务、受管追加命令、`tf-dev-plan`追加模式、退灯/用例保留/幂等/失败回归完成，后端全量/前端测试与构建通过；`084-AR`已登记到`tableflow2`；`v1.20.5`已建版并推进前四灯`done`（`084-AR`验收`accepted`，`测试版本号=v1.20.5test`）；尚未部署（8090仍为`tableflow:1.20.4`）、未封版；第5/6灯待测试能力；测试Agent选择、测试阶段后回退与旧数据迁移不在本版 |
| v1.20.6 | 085-AR | 用例创建与bug用例关联：`tf-create-case`、`tf-bug-link-case`；用例三来源字段 | 规格/计划/任务、两个独立skill、用例三来源字段、bug.关联用例保留与归属/契约/模板同步完成，后端全量/前端测试与构建通过；`085-AR`已登记`tableflow2`；`v1.20.6`已建版、挂`085-AR`、第一灯`done`；用例资产与版本解耦（create-case不检查来源版本/第四灯）；未接`tf-register`/`tf-test-plan`、未做版本用例关联、未部署；`tableflow2`用例字段尚未迁移到三来源字段，第二灯前需迁移/部署 |
| v1.20.7 | 086-AR | tf-register修bug登记：内部调用tf-create-case/tf-bug-link-case；确认单不展示用例 | 规格/计划/任务完成；`tf-register`不再直接写`bug.关联用例`，已有cases内部调用bug-link-case；manual bug按技能说明内部走create-case+bug-link-case；test bug只复用不创建；不新增new_cases/目标版本；后端全量/前端测试构建通过；`086-AR`已登记`tableflow2`（确认号`9dafe0b0e95f`），`v1.20.7`已建版、挂`086-AR`，前四灯`done`、`测试版本号=v1.20.7test`；未封版、未部署，`tableflow2`用例字段待迁移 |
| v1.20.8 | 087-AR | 版本用例清单与第四灯闭合：`版本.用例清单`→case、`测试用例`→run；`tf-test-plan`内部调用create-case、不建run；第四灯done闭合 | 规格/计划/任务、字段/模板/契约、test-plan重写、dev-check闭合、P18规则与测试完成；后端全量`738 passed`；`087-AR`已登记`tableflow2`，`v1.20.8`前四灯`done`、`测试版本号=v1.20.8test`、`用例清单=16`、run=0；未部署；`tableflow2`三来源字段部分迁移（缺`来源bug`、保留旧`来源规格`桥接字段）；测试阶段run生成、正式迁移列后续 |
| v1.20.9 | 088-AR | 字段迁移：旧来源规格→来源独立需求/桥接合并移除、补来源依赖需求/来源bug/版本用例清单、旧版本从run回填 | 迁移脚本+回归测试+P19规则完成；8090已备份并迁移tableflow2（来源bug补齐、桥接移除、16条case合并、4个旧版本清单回填、v1.20.8清单16保留、幂等通过）；`088-AR`已登记、`v1.20.9`前四灯`done`、`测试版本号=v1.20.9test`、`用例清单=10`、run=0；迁移后已移除临时桥接、三来源字段齐全；未部署；旧后端写case需等新后端部署 |
| v1.20.10 | 089-AR | 场景6/7/8：dev-implement写三类状态；dev-check只校验+发布测试版本/闭合清单；dev-plan --to 2/4内部编排 | 规格/计划/任务、状态迁移、快捷编排、P20/P21、测试完成；后端全量`746 passed`；`089-AR`已登记（确认号`684af9f427ef`），`v1.20.10`前四灯`done`、`测试版本号=v1.20.10test`、`用例清单=17`、run=0；迁移桥接已移除；未部署；旧后端写case需部署新后端 |
| v1.20.11 | 090-AR | 场景9：`tf-test-implement --select`测试Agent选版；测试实施从闭合`版本.用例清单`补齐run并推进第5灯；不封版 | 后端选版/test-runs领域命令、技能改造、P23/P24、规格/计划/任务、测试完成；`090-AR`已登记（确认号`ecb0e4395e96`），`v1.20.11`前四灯`done`、`测试版本号=v1.20.11test`、`用例清单=12`、run=0；迁移桥接已移除；后端全量`758 passed`；`tf-coord`已部署`tableflow:1.20.20`（8090 healthy，commit `d0b7f287cc87378caed06bf305076f473668023f`）；8091当前`tableflow:1.20.14` |
| v1.20.12 | 091-AR | 场景10+11：`tf-test-check`只验测试、失败先failed、失败run确认后经tf-register登记bug；`tf-test-implement --to 2`执行两灯 | `tf-test-check`重写、两灯编排、P25/P26、规格/计划/任务、测试更新；`091-AR`已登记（确认号`3c32c5232744`），`v1.20.12`前四灯`done`、`测试版本号=v1.20.12test`、`用例清单=14`、run=0；新后端直接建用例无需桥接；后端全量`763 passed`；不部署 |
| v1.20.13 | 092-AR | 场景12：`tf-release`发布=git tag+GitHub Release（不构建软件包/镜像、不部署）；关闭过程稿=dropped+关闭理由/时间；发布成功自动清空更低planned未封版过程稿；`--close`/`--close-drafts` | 关闭字段模板/契约/迁移092/后端校验、tf-release改造、P27、规格/计划/任务、测试；`092-AR`已登记（确认号`1351a6132bee`），`v1.20.13`前四灯`done`、`测试版本号=v1.20.13test`、`用例清单=11`、run=0；tableflow2关闭字段已迁移；后端全量`771 passed`；未部署 |
| v1.20.14 | 093-AR | 场景13：`tf-lifecycle`新增`unlink`；`split`经tf-register校验/预览确认后原子写入（承接需求+拆分记录+退第2灯）；`drop`活动版本退灯、`cleanup`不退灯；保留用例/run等、不回滚三类状态 | 后端回退/unlink/split原子/drop退灯、tf-lifecycle技能、P28/P29、规格/计划/任务、测试；`093-AR`已登记（确认号`2e184741dd06`），`v1.20.14`前四灯`done`、`测试版本号=v1.20.14test`、`用例清单=13`、run=0；后端全量`780 passed`；`tf-coord`已部署`tableflow:1.20.14`（8090 healthy，commit `5ff7cb1`） |
| v1.20.15 | 094-AR | 场景2遗留项：`tf-register`bug发现版本缺省取最新已完成版本；最后一灯done时转红+版本dropped（含封版/已发布），由`tf-register`调用`tf-release --drop-for-bug`执行；确认单展示版本影响 | 后端bug-found动作、tf-release drop-for-bug、tf-register默认发现版本与影响、P30、规格/计划/任务、测试；`094-AR`已登记（确认号`8becb968d279`），`v1.20.15`前四灯`done`、`测试版本号=v1.20.15test`、`用例清单=12`、run=0；后端全量`787 passed`；`tf-coord`已部署`tableflow:1.20.20`（8090 healthy，commit `d0b7f287cc87378caed06bf305076f473668023f`） |
| v1.20.16 | 缺陷修复（无需求） | 修复9个open bug：发布领域命令、封版查询响应、dev-plan预览确认单、重复输入拒绝、manual bug内部建验证用例 | 纯缺陷修复版（不挂需求，挂9条bug）；9个bug closed+解决版本号v1.20.16+单测pass；2个旧口径bug（BUG-v1.20.6-01/02）已按不修/过时关闭，tableflow2 open bug=0；`v1.20.16`前四灯done、测试版本`v1.20.16test`、清单9、run0；规则P31；后端全量`791 passed`；8090尚未部署本次后端修复 |
| v1.20.17 | 095-AR | 页面小需求：版本管理页“范围”列增加“关联的bug”项（Bug已修复/总数，参考155关联已知的bug） | 需求095-AR登记（确认号`68d9032298fb`）、规格/计划/任务、先红后绿前端回归（`version-range.ts`/`VersionManagement.tsx`）、5条用例；`v1.20.17`前四灯`done`、`测试版本号=v1.20.17test`、`用例清单=5`、run=0；`npm test`36 passed、`npm run build`通过；后端全量`792 passed`；提交`5c3a630`/`55d0791`；8090已部署`tableflow:1.20.17`（commit `55d0791`，healthy，范围列改动已生效） |
| v1.20.18 | 096-AR | RULES_v2审计P0第一批：修复发布命令/交付发布的本版发现数校验（读computed_values有效值+本版发现关系）；安装脚本补齐13技能、重装已安装技能层并核对manifest | 需求096-AR登记（确认号`84db51b01c4e`）、规格/计划/任务、7条用例；`version_stage.found_bug_problem`；先红后绿A1与installer回归；`~/.minimax/skills`13技能+manifest核对通过；`v1.20.18`前四灯`done`、`测试版本号=v1.20.18test`、`用例清单=7`、run=0；后端全量`798 passed`；`~/.minimax/skills`已重装13技能并核对manifest；8090已部署`tableflow:1.20.18`（commit `ffbe7f5`，healthy） |
| v1.20.19 | 097-AR | 审计P0第二批：③开发闸门收紧到bug closed/变更单passed；⑤⑥空清单仅允许无规格无已知bug；未封版按run/封版才journey；tf-release缺本版发现数拒绝；release-process/AGENTS/RULES口径同步（B9-C，不改RULES_v2评审稿） | 需求097-AR登记（确认号`a040b52d8c11`）、规格/计划/任务、8条用例；先红后绿回归；P32规则；`v1.20.19`前四灯`done`、`测试版本号=v1.20.19test`、`用例清单=8`、run=0；后端全量`803 passed`；P32规则（总数46）；8090已部署`tableflow:1.20.19`（commit `5f59364`，healthy） |
| v1.20.20 | 098-AR | 审计A7方案A：用户旅程失败只返回缺陷候选/确认信息，不自动登记缺陷/派修/继任版本/永久否决；失败尝试保留并阻断⑥；同步075/076/技能/P33 | 需求098-AR登记（确认号`0d3250d23599`）、规格/计划/任务、6条用例；先红后绿回归；P33规则（总数47）；`v1.20.20`前四灯`done`、`测试版本号=v1.20.20test`、`用例清单=6`、run=0；后端全量`802 passed`；8090已部署`tableflow:1.20.20`（commit `d0b7f28`，healthy） |
| v1.20.21 | 099-AR | 审计A4方案A：`/init/project`仅管理口令/管理会话，Agent Key（含scope=None）不能改项目名册；`create_agent`签发显式scope；`tf-init onboard`改用管理口令保存配置 | 需求099-AR登记（确认号`5677acbf38dd`）、规格/计划/任务、6条用例；先红后绿回归；P34规则（总数48）；`v1.20.21`前四灯`done`、`测试版本号=v1.20.21test`、`用例清单=6`、run=0；后端全量`808 passed`；8090已部署`tableflow:1.20.21`（commit `6e52c22`，healthy；线上验证Agent Key写`/init/project`=403） |
| v1.20.22 | 100-AR | 复评P0第一批：R01统一交付资格与两发布入口同判；R02发现数fail-closed与tf-release预检/回读；R03⑤⑥设计清单覆盖；R06④清单闭合/冻结/封版取设计清单 | 需求100-AR登记（确认号`7774a57558fa`）、规格/计划/任务、12条用例；先红后绿回归（T01–T04/T10）；P35规则（总数49）；`v1.20.22`前四灯`done`、`测试版本号=v1.20.22test`、`用例清单=12`、run=0；后端全量`821 passed`；P35规则（总数49）；复评T01–T04/T10两绑定共10项转绿；8090已部署`tableflow:1.20.22`（commit `596296b`，healthy） |
| v1.20.23 | 101-AR | 复评P0并行批：R04等待确认即停/新需求类型限定；R05确认单行基线/旧确认失效/同批同目标预检；R07混合版逐项缺陷证据与单测/变更预检 | 需求101-AR登记（确认号`901a2fcb216c`）、规格/计划/任务、9条用例；先红后绿回归（T06–T09）；P36规则（总数50）；`v1.20.23`前四灯`done`、`测试版本号=v1.20.23test`、`用例清单=9`、run=0；后端全量`828 passed`；P36规则（总数50）；复评T06–T09两绑定共8项转绿；8090已部署`tableflow:1.20.23`（commit `0e2f9b1`，healthy） |
| v1.20.24 | 102-AR | 复评P0收口：R08配置拒绝审计/隔离声明白名单/onboard凭据文件与无明文报告；R09受管run/⑥failed角色校验、批写项目归属与version scope矩阵 | 需求102-AR登记（确认号`ecec5a45f656`）、规格/计划/任务、7条用例；先红后绿回归（T05+补充矩阵）；P37规则（总数51）；`v1.20.24`前四灯`done`、`测试版本号=v1.20.24test`、`用例清单=7`、run=0；后端全量`835 passed`；P37规则（总数51）；复评20项全部转绿；8090已部署`tableflow:1.20.24`（commit `c68ec37`，healthy） |
| v1.20.25 | BUG-fix | 缺陷修复版：挂载`BUG-v1.20.22-01`；修复R06封版后`version_test.materialize_test_runs`更新版本`测试用例`被冻结409的问题（仅授权测试执行命令窄放行）；新增`test_bugfix_103.py`先红后绿；后端全量`836 passed`；`BUG-v1.20.22-01`已closed（解决版本`v1.20.25`）；前四灯done/`v1.20.25test`/清单1条；8090已部署`tableflow:1.20.25`（commit `0541816`，healthy） |
| v1.20.26 | 104-AR | 复评P1批次A：R11统一版本号定义与历史缺陷校验（创建/追加/默认发现版/关闭发布）；R14服务端①②范围与用例/缺陷覆盖门禁（退灯后重查、旧X-Agent-Id兼容） | 需求104-AR登记（确认号`756f9b87fd4e`）、规格/计划/任务、8条用例；先红后绿回归；P38规则（总数52）；`v1.20.26`前四灯`done`、`测试版本号=v1.20.26test`、`用例清单=8`、run=0；后端全量`847 passed`；8090已部署`tableflow:1.20.26`（commit `88c4b4d`，healthy） |

部署/迁移状态见[遗留问题O-016](open-issues.md)；8090协调端已切到`tableflow:1.20.11`（commit `2a8279f`，healthy），8091仍为`v1.20.3`；新项目`tableflow2`已建立并承载`v1.20.4`（第一灯`done`），之后版本在`tableflow2`开展；旧`tableflow`保留历史、迁移另行讨论。

## 三个入口

### 1. 规则唯一标准在哪里

[`docs/RULES.md`](../RULES.md)

所有规则（规则注册表C/L/S/D/P、board@6新约、board@5基础、protocol@3、protocol@2旧项目过渡、已确认待生效规则）都汇集在`docs/RULES.md`。它是除宪法外的唯一标准；其他文件中的规则条款与本文件冲突时以本文件为准。

当前`rules.py`/`rules.md`、`board@5/6`、`protocol@2/3`仍保留机器可读定义，需继续与`RULES.md`回接；`AGENTS.md`、`README.md`等旧文档中的规则表述已不再具有独立标准地位，待清理项见[O-018](open-issues.md)和[文档审计](doc-audit.md)。

### 2. 14个场景在哪里

[`docs/v1.20.x/14-scenarios.md`](14-scenarios.md)

保留用户确认的14条原始场景，逐条记录当前状态、已确认口径、对应规格和遗留问题。场景按v1.20.x系列逐个确认、逐个开发；不要一次性实现后续场景。

### 3. 遗留问题在哪里

[`docs/v1.20.x/open-issues.md`](open-issues.md)

收录：初始14场景评审发现的8个问题、后续讨论中已定但未实现的规则、尚未讨论清楚的问题、环境/部署待办。每条都有编号、状态和下一步。

## 场景与规格索引

| 场景 | 规格 | 版本 | 状态 |
|---|---|---|---|
| 1 项目初始化（创建+联测） | [`080-project-team-init`](../../specs/080-project-team-init/spec.md)、[`081-agent-connectivity`](../../specs/081-agent-connectivity/spec.md) | v1.20.0、v1.20.1 | 已实现并完成B测试 |
| 2 需求/bug登记 | [`082-unified-registration`](../../specs/082-unified-registration/spec.md) / [`086-register-bug-case`](../../specs/086-register-bug-case/spec.md) | v1.20.2 / v1.20.7 | 082 A侧完成，默认发现版本/转红/废弃延后；086修bug登记内部调用create-case/bug-link-case，确认单不展示用例；已登记`086-AR`、建版`v1.20.7`并完成前四灯；未封版、未部署，用例字段待迁移 |
| 3/4 创建版本、挂需求/bug | [`083-version-creation`](../../specs/083-version-creation/spec.md)、[`084-version-scope-append`](../../specs/084-version-scope-append/spec.md) | v1.20.4（083-AR）、v1.20.5（084-AR） | 场景3实现完成；场景4代码/测试完成，`v1.20.5`前四灯`done`，待部署/测试 |
| 5 新增用例 | [`085-test-case-authoring`](../../specs/085-test-case-authoring/spec.md) / [`087-version-case-manifest`](../../specs/087-version-case-manifest/spec.md) | v1.20.6 / v1.20.8 | 085两skill与三来源字段、086 tf-register内部调用、087版本用例清单与第四灯闭合已实现；v1.20.6/7/8/9/10/11 前四灯done（测试版本`v1.20.6test`/`v1.20.7test`/`v1.20.8test`/`v1.20.9test`/`v1.20.10test`/`v1.20.11test`）；v1.20.8清单16条、v1.20.9清单10条、v1.20.10清单17条、v1.20.11清单12条、v1.20.12清单14条；tableflow2字段已迁移；`tf-coord`已部署`tableflow:1.20.20`（8090 healthy，commit `d0b7f287cc87378caed06bf305076f473668023f`）；8091当前`tableflow:1.20.14` |
| 6-14 其余场景 | 待逐场景确认 | 后续版本 | 见台账与遗留问题 |

## 更新纪律

每过完一个场景，按顺序更新：

1. 在本目录的14场景台账写清已确认口径和状态；
2. 把新规则编号写进`rules.py`、执行代码和测试，重生成`rules.md`；
3. 规格/计划/任务落到`specs/<编号>-.../`；
4. 关闭或新增`open-issues.md`条目；
5. 在本文件更新版本状态；需要流程图时再更新图示。

不要把已确认但未实现的口径只留在聊天里；不要在`rules.md`之外另维护一套“规则表”。

## 文档一致性

当前顶层文档的冲突、过期和待修项见[`docs/v1.20.x/doc-audit.md`](doc-audit.md)。`AGENTS.md`、`README.md`、`docs/roadmap.md`、旧合同注释和旧规格尚未自动修完；审计列出了建议归属和优先级。

## 历史资料

- 最初14个场景的原文：2026-12-16 会话用户消息（已摘录进[14场景台账](14-scenarios.md)）。
- 080/081流程图草稿：`docs/v1.20.x-flow-080-081.html`（当前是本地未跟踪文件，暂未纳入本索引的稳定链接）。
- 070-078产品计划：`docs/product/next/README.md`（v2.0.0路线；与v1.20.x分开）。

# v1.20.x 文档一致性审计

**审计日期**：2026-12-17
**审计范围**：根`AGENTS.md`、`README.md`、`docs/roadmap.md`、`docs/product/next/`、v1.20.x总入口、`specs/019-test-contract/`、`specs/012-protocol/`、080/081/082规格、规则注册表和当前看板状态。
**原则**：只按“当前仓库事实”和“用户已确认口径”判断；历史规格单独标注，不把历史文档当成当前真源。

**2026-12-17更新**：已创建[`docs/RULES.md`](../RULES.md)作为所有规则的唯一标准；下文D-01“规则未统一”的标准问题已解决，但源文件/旧文档回接仍待完成（见O-018）。

## 结论

存在冲突，而且最关键的一条正是“统一管理”本身：

1. **规则并没有统一到一个真源。** `rules.py`/`rules.md`只有24条跨行/流程规则；契约规则另有`board@6`14条、`board@5`72条；`protocol@3`还有独立协议规则。
2. **当前契约和阶段说明过期。** `AGENTS.md`、`README.md`、`docs/product/next/`仍把`board@6`/`protocol@3`说成“拟议/尚未建立”，但`board@6.yaml`已是`approved`，代码中新项目默认`board@6/protocol@3`。
3. **`board@5`内部自相矛盾。** 052之后的`test_accept_gate`只以执行结果为准，但同文件字段note和规则说明仍写“缺陷清零且变更回归通过”。
4. **看板状态已变，台账没跟上。** `v1.20.2`的B测试已完成、测试验收`failed`，本版发现2个open bug；审计前新台账误写为“B待做”。
5. **旧规格/旧规则与新方向冲突。** 080/081和`rules.py`P5保留旧项目/旧演练兼容；新方向是不保留旧非受管接口、不做兼容。

## 冲突清单

| 编号 | 级别 | 冲突/不一致 | 证据 |
|---|---|---|---|
| D-01 | P0→已建标准 | **规则未统一**：审计时`rules.py`只收040的“YAML表达不了的规则”，不是全部受管规则的唯一来源；现已建`docs/RULES.md`作为唯一标准，源文件/旧文档回接待完成 | `backend/src/tableflow/rules.py:1-3`；`specs/019-test-contract/rules.md`（24条）；`specs/019-test-contract/board@6.yaml:118`（14条规则）；`board@5.yaml:106`（72条规则）；`specs/012-protocol/protocol@3.md` |
| D-02 | P0 | **当前契约说法互相冲突**：AGENTS说当前只有board@5、board@6/protocol@3尚未建立；README说唯一来源是board@5；产品计划说board@6/protocol@3为拟议；实际board@6已`approved`，新项目默认board@6/protocol@3 | `AGENTS.md:8`；`README.md:159-161`；`docs/product/next/README.md:74`；`specs/019-test-contract/board@6.yaml:3-5`；`backend/src/tableflow/contract_binding.py:3,15-20`；`backend/src/tableflow/db.py:36-37` |
| D-03 | P0 | **阶段/统计过期**：AGENTS当前阶段写v1.12/v1.13；README写639条后端测试；路线图写线上v1.5.8、67份规格、9个技能、543条测试；实际看板已到v1.20.2（测试验收failed）、仓库88个specs、11个skills、700条后端测试 | `AGENTS.md:3,10`；`README.md:16`；`docs/roadmap.md:5-9`；`docs/product/next/README.md:7-9` |
| D-04 | P1 | **行为约定与现行规则冲突**：AGENTS说“技能没有覆盖的动作（如缺陷、用例登记）按现行写接口执行”；但P7-P10已经把bug登记收进`tf-register`，测试用例真源是`spec.md`；AGENTS还说“已发布版本只追加事实”，与用户决定的“已发布版本可废弃、可登记bug”（尚未实现）冲突 | `AGENTS.md:15,26`；`rules.md`P7-P10；`specs/082-unified-registration/spec.md`；`docs/v1.20.x/open-issues.md`O-002 |
| D-05 | P0 | **board@5内部口径冲突**：`test_accept_gate`（052）只要求执行结果；同文件字段note和规则摘要仍写“缺陷清零且变更回归通过”；旧规格`019`/`025`也保留更早的board@4/缺陷清零口径 | `board@5.yaml:172` vs `board@5.yaml:281,871`；`board@5.yaml:874`旧“默认来源上一版本”；`specs/019-test-contract/spec.md:140`；`specs/025-version-stage/spec.md:27,143` |
| D-06 | P1 | **新台账状态曾写错**：审计前写“v1.20.2 B测试/测试验收待做”；实际看板：测试`done`、测试验收`failed`、本版发现2个open bug（`BUG-v1.20.2-01`/`02`），且这两个bug是真实缺陷（`new_spec`必填字段被拒、批写入非原子） | 看板`tf-ver/v1.20.2`、`tf-bug`中的`BUG-v1.20.2-01`、`BUG-v1.20.2-02`；已更新`docs/v1.20.x/README.md`和`14-scenarios.md`，缺陷见[O-019](open-issues.md) |
| D-07 | P1 | **旧兼容口径与新决定冲突**：080/081及`rules.py`P5允许旧项目/旧演练兼容；用户已定不保留旧非受管接口、不做旧项目旧数据兼容（后续实现） | `specs/080-project-team-init/spec.md:13,32,45`；`specs/081-agent-connectivity/spec.md:34,48,66`；`rules.py`P5；[O-012](open-issues.md) |
| D-08 | P1 | **旧技能职责与新决定冲突**：`specs/044-auto-bug-registration`和当前`tf-test-check`仍自动登记变更回归bug；用户已定test-check只验测试、不再自动登记 | `specs/044-auto-bug-registration/`；`skills/tf-test-check/scripts/tf_test_check.py`；[O-010](open-issues.md) |
| D-09 | P1 | **旧版回退语义与新决定冲突**：`025`明确不自动回退下游节点、测试验收看缺陷/变更；场景13/14和新版需求要求退回重跑；用户已确认加需求/bug退第一灯，其余场景未定 | `specs/025-version-stage/spec.md:26-28,138-143`；[O-005](open-issues.md)；`docs/v1.20.x/14-scenarios.md`场景13/14 |
| D-10 | P1 | **编号冲突隐患**：`specs/083-test-visibility.md`是v0.8.3旧文档，占用了`083`前缀；下一需求拟用`083-AR`，虽然没有登记冲突，但会造成文件名/目录混淆 | `specs/083-test-visibility.md`；`docs/v1.20.x/README.md`（已改成“拟083-AR，待登记”）；当前看板无083需求 |
| D-11 | P2 | **流程图滞后**：`docs/v1.20.x-flow-080-081.html`只画080/081，仍写“下一步尚未实现”，没有082/083；并且“场景2”标签出现两次；该文件目前未跟踪 | `docs/v1.20.x-flow-080-081.html:238,301,413`；`git status` |
| D-12 | P2 | **README“人只读”范围**：README说界面没有编辑入口、人只读，未提宪法8.1允许的项目级配置管理页例外；本地默认legacy认证回退也与“全部受管、删旧入口”的目标冲突 | `README.md:26,157`；`AGENTS.md:7`；`.specify/memory/constitution.md:70`；[O-012](open-issues.md) |
| D-13 | P2 | **产品计划与当前线脱节**：`docs/product/next/README.md`仍是2026-12-15的2.0计划，当前进度写v1.12/1.13，未提v1.20.x；容易让读者误以为v1.20.x不存在 | `docs/product/next/README.md:3,7-9,74` |
| D-14 | P2 | **board@6说明文字滞后**：`board@6`已`approved`且在新项目默认生效，但文件note仍写“转入 specs 时形成完整可执行契约” | `specs/019-test-contract/board@6.yaml:27` |
| D-15 | P2 | **总入口未接入根文档**：新建的`docs/v1.20.x/README.md`是资料入口，但`AGENTS.md`/`README.md`/`docs/roadmap.md`都没有链接到它；同时`AGENTS.md`仍以旧状态作为运行约定 | `AGENTS.md:3,8,10`；`README.md`；`docs/roadmap.md` |

## 已做的修正

- 修正新总入口中“`rules.py`是唯一真源”的错误声明，改成“规则尚未统一”，并把规则真实分散位置列清。
- 修正新总入口、14场景台账、open-issues中`v1.20.2`的B测试状态为“测试完成、测试验收failed、2个open bug”。
- 把下一需求的“083”改为“拟083-AR，待登记”，并记录与`specs/083-test-visibility.md`的编号隐患。
- 新增[O-018](open-issues.md)（规则统一管理未闭合）和[O-019](open-issues.md)（v1.20.2两个B缺陷）。

## 建议修复顺序（待你确认后执行）

1. **先定规则统一方案**：  
   - 方案A：扩展规则注册表，建立覆盖契约/协议/跨行规则的总表与统一生成清单；  
   - 方案B：保留`rules.py`仅收YAML表达不了的规则，但明确规定它是子集，由总入口索引各契约/协议规则，不再写“唯一来源”。  
   你之前的要求偏向“一个统一的地方”，需要你定采用哪种，再动`rules.py`、`board@5/6`、`protocol@3`和测试。
2. **修运行约定与当前状态**：更新`AGENTS.md`（v1.20.x状态、board@6、登记走tf-register、链接总入口）、`README.md`（测试总数、管理员配置例外、board@6/5）、`docs/roadmap.md`。
3. **修合同/旧规格表述**：  
   - `board@5`的note/规则摘要按052收口（涉及契约修订）；  
   - `019`/`025`等旧规格标“历史/已被052等取代”或补注；  
   - 080/081的旧兼容与本轮“全删旧接口”决定冲突，按v1.20.3计划统一改；  
   - `specs/083-test-visibility.md`先归档/改名，再登记083-AR。
4. **流程图/产品计划**：更新`docs/v1.20.x-flow-080-081.html`（未跟踪用户文件，先不动）或等v1.20.x流程稳定后重画；给`docs/product/next/README.md`加历史说明并指向`docs/v1.20.x/README.md`。
5. **v1.20.2修复**：先修`new_spec`必填字段校验遗漏和批写入非原子问题，重跑B并复验；否则v1.20.2仍为failed，发布条件不成立。

## 本次未改的文件

- 根`AGENTS.md`、`README.md`、`docs/roadmap.md`、`docs/product/next/README.md`：涉及项目级运行约定/产品计划，等确认后修改。
- `specs/019-test-contract/board@5.yaml`、`board@6.yaml`、`specs/012-protocol/protocol@3.md`：涉及契约修订和版本边界，不擅自改。
- `specs/019-test-contract/spec.md`、`specs/025-version-stage/spec.md`、`specs/044-auto-bug-registration/`：历史规格是否标历史/重写需确认。
- `docs/v1.20.x-flow-080-081.html`：本地未跟踪用户文件，未动。

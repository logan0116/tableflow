---
name: tf-test-plan
description: "场景5（087/089/170）：推进版本第 2 节点「测试设计」（身份模型项目由测试 Agent 执行；①③④归开发、②⑤⑥归测试，开发只读；旧契约保留兼容）。tf-test-plan内部调用/包含tf-create-case；把已有用例写入显式版本设计清单`版本.用例清单`（→case），不派生case、不创建run（run只属于测试阶段）。BUG-v1.23.39-01：需求对象不再设测试状态，不因需求状态自动全量纳入来源用例；仅按需纳入显式--link-case、--reuse-from源版本清单与版本关联的已知bug的全部关联用例；第四灯开发验收done后拒绝追加；四灯前追加时第二灯保持done、第三/四灯退回todo。170-AR 新增只读风险驱动覆盖矩阵/缺口报告、第二灯设计评审三类分层（不新增强制阻断）与变化后受影响设计重分析/复用建议，沿用现有字段/规则/规格/清单，不新增第二数据源或 test-plan.md。触发词：tf-test-plan、测试设计、版本用例清单、关联用例、第四灯门禁、第2节点、覆盖矩阵、缺口报告、设计评审、受影响重分析。"
---

# tf-test-plan：版本用例清单（测试设计；测试 Agent）

087 起，本技能负责**版本与用例的关联**，用例设计归 `tf-create-case`（本技能内部调用/包含）。run 只属于测试阶段，本技能不创建 run、不写`版本.测试用例`。

## 关键约束

- **内部调用 tf-create-case**：Agent 在 `tf-test-plan` 流程内部按 `tf-create-case` 说明，为版本关联规格/场景设计并记录用例；不再从`spec.md`直接派生case；BUG-v1.23.39-01 起需求来源用例不自动全量纳入，也不因无来源用例阻断②；仅按需显式选例/复用/缺陷关联用例。
- **显式清单**：版本的用例设计清单是`版本.用例清单`（relation→case）；`版本.测试用例`（relation→run）只用于测试阶段实施。
- **纳入范围（BUG-v1.23.39-01：不按需求状态全量重复纳入来源用例）**：
  - 显式`--link-case`指定的本次变更/回归所需已有case（可来自未挂本版本的独立需求，B5-52）；
  - `--reuse-from`源版本用例清单（可用`--case`过滤；源版清单为空时按 R-STAGE-018 回退读取源版`测试用例`执行编号提取用例号，只复用清单不带结果/证据）；
  - 版本`关联的已知bug`的全部`bug.关联用例`（bug登记必有全部关联用例；缺用例视为数据损坏并拒绝）；
  - 不再自动纳入版本独立需求/依赖需求来源的全部case，也不因需求历史测试状态非 passed 自动编排全量重测；未显式选例时可按需保留空清单推进②（④/⑤有范围时的清单非空校验另行执行）；
  - 不自动纳入无关case。
- **第四灯门禁**：只看`版本.开发验收=done`：
  - `done`后拒绝向版本追加新case（测试版本清单已闭合）；
  - 其他状态允许追加；有新增时第二灯保持`done`，第三/四灯退回`todo`；
  - 身份模型项目（`board@8/protocol@5`）由服务端按清单实际集合变化同事务自动退回开发/开发验收，技能不再提交开发灯字段；测试 Agent 直接改开发灯仍被拒绝，重复/无变化追加不退灯。
- **不建run**：不写`run`表、不改`版本.测试用例`；测试阶段从闭合清单生成run。
- **不修改spec**；不新增`new_cases`字段；无确认单；`--dry-run`只读预览；`--no-stage`只写清单不推进第二灯。


## 170-AR 风险驱动覆盖分析与第二灯设计评审（只读）

- **只读入口**（与 `--select/--link-case/--reuse-from/--case` 互斥，不写业务/清单/灯位/审计）：
  - `python3 scripts/tf_test_plan.py --version <v> --coverage-analysis --dry-run --repo-root .`（别名 `--analyze/--analysis/--coverage-report/--report`）：输出风险分级、覆盖维度适用性、覆盖矩阵、缺口报告与评审提示；
  - `--design-review`（别名 `--review`）：输出第二灯设计评审三类清单；
  - `--reanalyze --change <变化说明>`（别名 `--reanalysis/--impact-analysis`，变化可重复/逗号分隔，也可 `--change` 单独触发）：输出受影响规格/规则/维度/已有用例/缺口与复用建议。
- **数据源/字段边界**：只用现有规格、规则源、独立需求/依赖需求/缺陷条款、用例库与版本 `用例清单`；**不强制新增第二套数据源、`test-plan.md` 或新业务字段**，不修改规格/规则/用例/清单/契约；不写 `writes`、不自动改清单、不绕过第四灯冻结；历史/旧契约 `board@5/6/7` 只读兼容，不静默迁移/补写。
- **风险分级与深度**：高风险域=发布/关闭、缺陷处置、六灯推进、清单冻结/调整、测试结论与责任归属、数据迁移恢复、历史事实保留、跨版本顺延/重挂；每个高风险域重点核对合法成功、非法拒绝、临界状态、历史一致、失败恢复、下游判定六方向并给风险提示与定位；普通查询/提示文案/低风险界面按实际风险匹配深度，保留必要基本验收与可观察结果，不机械套用高风险深度、不把不适用维度误报为缺口。
- **覆盖维度（10 类）与三态**：业务规则、验收条件、异常分支、边界、状态组合、生命周期、跨对象/跨版本、历史数据、失败恢复、界面实际可用性；每维明确 `covered`/`gap`/`insufficient_evidence`/`not_applicable` 与理由/定位/建议；适用且有具体断言的可核对用例才算已覆盖，空泛/仅路径关联按证据不足，不适用不列缺口；不以用例数量或覆盖百分比作唯一质量门禁。
- **覆盖矩阵与缺口报告**：矩阵行回链风险/维度/规格或规则/验收条件/已有用例/证据/定位；缺口报告明细列出缺覆盖、证据不足、重复/近似用例、无效/断链引用、适用范围不明并给建议动作；同一用例多引用标注主来源/关系；不自动改写/创建/删除用例，不伪造覆盖，不自动改写规则追踪映射。
- **第二灯设计评审三类分层**：`deterministic_errors`（仅既有已确认的格式/来源/清单/引用一致性错误等；保留 `blocking_write=true` 表示既有校验，`new_gate=false`）、`agent_review_risks`（高风险覆盖薄弱、证据可判定性不足、重复/近似、规则证据弱等，需 Agent/人工复核，`blocking=false`）、`user_decisions`（口径冲突/待确认/取舍/是否接受风险，列出候选/影响/需拍板点，需用户决定，`blocking=false`），互不混淆。
- **第一阶段不新增强制阻断**：覆盖缺口与风险提示仅报告/评审提示，不阻断清单写入或第二灯推进；既有已确认校验（唯一来源、已知缺陷全部关联用例纳入、第四灯 done 冻结/授权调整等）保持不变；BUG-v1.23.39-01 起不再要求每份独立规格来源用例入清单，不自动全量纳入需求来源用例；未来若新增阻断须另提具体规则、影响与回退方案并经用户确认。
- **变化后重分析/复用**：覆盖新增需求、需求变更、历史缺陷、拆分、解除关联、范围调整、用例新增/修改/失效、测试责任变化、规则更新、清单变化；输出受影响规格/规则/维度/已有用例/新缺口与复用建议，优先复用已有具体可判定用例并保留来源关系，不强制重复新建、不自动改清单；冻结版本仅报告并沿用既有授权 `manifest/adjust` 的权限/预期修订/原因/审计/历史语义。
- **职责边界与报告示例**：Agent/人工负责业务理解、风险分级、维度适用性、方法选择、设计质量与用户决策；脚本只做既有数据上的确定性统计/矩阵/定位/提示/既有规格结构前置校验与报告；帮助/docstring/提示词一致；完整方法、报告 JSON 示例与旧契约兼容说明见 [references/risk-coverage-guide.md](references/risk-coverage-guide.md)，测试 Agent 提示词见 [references/test-agent-test-plan-prompt.md](references/test-agent-test-plan-prompt.md)；59 条 `path_only` 治理评估及另立规则覆盖质量提升专项的建议见 `docs/proposals/rule-test-traceability-path-only-assessment.md`。
- **报告核心字段**（JSON 输出）：`data_sources`、`risk_levels`、`risk_analysis`、`high_risk_domains`、`risk_tips`、`coverage_dimensions`、`dimension_applicability`、`coverage_matrix`、`gap_report`、`duplicate_cases`、`invalid_references`、`review_checklist`、`deterministic_errors`、`agent_review_risks`、`user_decisions`、`reanalysis`（含 `reuse_suggestions`）、`non_blocking`、`new_blocking_gate`、`responsibility_boundary`、`writes=[]`、`errors=[]`；分析入口可重复运行、只读、不产生 `test-plan.md`/新字段。

## 命令

```bash
export TF_BASE=http://localhost:8090 TF_PROJECT=tableflow2 TF_API_KEY=...
# 预览
python3 scripts/tf_test_plan.py --version v1.20.8 --dry-run
# 关联（显式link-case + 已知缺陷用例 + 复用；不自动全量纳入需求来源用例）
python3 scripts/tf_test_plan.py --version v1.20.8 --link-case 087-US1-AS1 --apply
python3 scripts/tf_test_plan.py --version v1.20.8 --reuse-from v1.20.7 --apply
```

回执为 JSON；退出码 0=success、1=failed、2=unknown。


## 115-AR 角色与编排口径

- 仅测试 Agent Key 可执行②与维护版本用例清单（身份模型项目；旧契约按原权限兼容）；开发 Agent 对用例库/清单只读。
- 身份模型项目仅有一个 active 测试 Agent 时建版默认绑定 `test_agent`/`test_entry=None`/`status=effective`，可直接推进②；多个 active 测试 Agent 时建版不随便绑定（`test_agent` 空、`status=dev_ready`），必须使用 `--select` 显式选版建立唯一测试责任，未建立有效测试责任不得推进②；同一测试 Agent 重复 select 幂等（不重复写委派/审计、不退灯）。
- ②完成后由测试 Agent 维护清单，④开发验收通过后清单闭合冻结；范围退回时由测试 Agent 重做②并保留历史。


## ⑤漏测处置

- ④开发验收通过后版本用例清单已冻结，②与通用写均不得修改清单。
- ⑤发现漏测时：改用探索性测试单独记录验证，或创建新版本，或按显式变更流程补设计与清单；原清单与执行证据保留，不静默覆盖。


## 120-AR 收口口径

- 新身份模型项目契约 `board@8/protocol@5`：项目双 Agent 独立 Key、六灯按开发/测试分段；双状态对象使用开发状态/测试状态。
- 未闭环对象跨版本需显式顺延并留目标/原因；旧契约 `board@5/6/7` 保持只读兼容与显式迁移。
- 130-AR：测试 Agent 在④闭前实际追加用例时，由服务端依据清单实际变化同事务自动退开发/开发验收并保留原清单与证据；直接提交开发灯或开发 Key 改清单仍拒绝。


## 146-AR 清单安全追加与授权调整边界

- ④前普通追加（`--link-case`/`--reuse-from`/已知缺陷关联用例）只做新增：服务端在写事务内基于最新清单安全合并旧快照，保留原有成员顺序并把新增项按提交顺序追加到末尾；不得整单覆盖丢失已加入成员。
- 删除/重排/替换现有成员或旧快照尝试删除会被普通入口拒绝（409 `manifest_append_only`）且零写入；重复追加/无实际新增重放幂等成功且不产生业务变更、写审计、退灯或代次变化。
- 仅实际新增时由服务端同事务退回「开发」「开发验收」为 `todo` 一次，`测试设计` 保持 `done`；拒绝/冲突不退灯。
- ④开发验收 `done` 或已封版后普通追加一律拒绝（含新成员/重复/空新增/旧快照），原清单与证据保留；显式变更必须走独立授权清单调整受管命令 `POST /api/agent/projects/{project}/versions/{version}/manifest/adjust`（action `version.manifest.adjust`）：仅当前测试责任的测试 Agent、非空 `reason`、整数 `expected_revision`（当前清单业务变更修订，冲突返回 409 `revision_conflict`）、`cases` 完整目标清单（可增删改序），独立审计/历史；冻结后授权调整会重新退回③④待复核。


## 148-AR 选版预览失败语义与零副作用

- `tf-test-plan --select --dry-run` 严格读取能力查询：缺凭据/401/403/无效或撤销身份、角色不符返回 `failed`；5xx/超时/网络异常/畸形响应/缺字段类型异常返回 `unknown`；不得包装成 `result=success, errors=[]`，同条件正式选版一致失败且零半成品。
- 预览使用 `X-Preview-ReadOnly` 只读能力校验路径，不记录联测、不新增/修改委派与 revision、不改灯位/清单、不写 `write_audit`、不递增写入代次；首次/重复预览与 `--apply --dry-run`/`--dry-run --apply` 均以 dry-run 优先且全程零业务副作用。
- 正式 `--select --apply`（不带 dry-run）在有效测试身份下按契约分支校验：旧契约保留既有委派/联测/入口语义；`board@8/protocol@5` 身份模型仅按有效测试 Agent Key+角色+能力/身份委派建立，不读取旧 `project_inits` 设备/入口/联测作为阻断（身份连通性检查留痕不替代角色/Key/委派判定）；缺少凭据、无效身份、角色不符或能力失败时拒绝且不产生半成品。

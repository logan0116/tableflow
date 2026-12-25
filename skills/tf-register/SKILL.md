---
name: tf-register
description: "需求与bug的统一登记入口（082/086/094/DEP-25-BR/155/156/157）：需求登记不挂版本，保留 in_place/change/cross/new_spec/out_of_board 分派；bug登记要求标题/状态/严重度/来源/发现版本/证据，来源只有 test（测试发现）/manual（手工登记），支持按已有bug编号追加证据；未指定发现版本时按 P30 取最新已完成版本，新 bug 使发现版本「本版发现」非空且关系/计数一致时确认后触发⑥failed+发布状态dropped+关闭理由/时间；新契约字段存在但空/计数0视为无发现不误关版，关系与计数不一致按数据异常拒绝零写入，仅旧契约缺字段按兼容语义；追加已有bug不重选发现版本、不触发处置，但确认单与 apply 回执必须通过 next_steps/steps 给出后续收口指引（缺陷测试结论由测试主体经受管 tf-test-check 失败结论入口登记 failed/passed、版本测试验收结论与必要版本处置、责任角色/条件/恢复入口，区分当前主体能否完成），追加本身不自动改测试状态/版本结论；登记前先输出确认单供用户修改，确认后 --apply 一次写入一批；bug用例内部调用 tf-create-case/tf-bug-link-case，确认单不展示用例。156-AR 预览明确后续步骤角色/凭据/条件，恢复先回读只补未完成步骤，不重复缺陷/用例、必需步骤未完成不报整体成功；157-AR 确认号绑定内容/目标/版本基线/步骤/操作摘要，服务端同事务复验，冲突整批零写入留脱敏失败审计，旧确认永久失效。触发词：tf-register、登记需求、登记bug、开变更单、classify、确认单、追加bug证据、后续收口、缺陷测试结论、版本验收收口、发现版本、手工缺陷恢复、基线冲突。"
---

# tf-register：需求与bug统一登记

登记入口（需求与 bug 的统一登记）。

## 关键约束

- **需求登记不挂版本**：不再接受版本参数，不修改任何版本关系；需求进哪个版本留给`dev-plan`及以后。
- **bug 必填**：标题、状态（新登记为`open`）、严重度、来源、发现版本、证据。来源只允许`test`（测试发现）/`manual`（手工登记）。
- **发现版本与版本处置**：未显式给出 `--found-version` 时按 094/P30 取最新已完成版本（前五灯 done、最后一灯 done/failed，按语义版本最大，不按发布状态过滤）；显式值优先，不存在即停止。新 bug 使发现版本「本版发现」非空时按下文 094+DEP-25-BR 触发版本处置；追加已有 bug 不重选发现版本、不触发处置。
- **先确认后写**：默认只输出确认单和`confirmation_id`；用户可修改输入后重跑；带`--apply --confirm <confirmation_id>`才写入。一批只确认一次。
- **重复bug**：用`existing_bug_id`追加证据（可选关联规格/用例），不新建行、不改首次发现版本和其余字段；回执给出测试主体后续收口指引（缺陷测试结论、版本测试验收/必要版本处置、责任角色与恢复入口），追加本身不自动改测试状态或版本结论。
- **不重复实现**：`build_plan(client, items)` / `apply_plan(client, plan, report)` 是登记子函数，其他技能后续直接导入调用。
- **确认单不展示用例**：bug登记确认单只包含登记字段，不展示`cases`/新用例；`--apply`后由内部调用完成用例创建/关联，不走二次确认。
- **不直接写`bug.关联用例`**：该字段统一由`tf-bug-link-case`写；`tf-register`内部调用它，不自己拼关联字段。

## 分派规则（仅需求）

| 判定 | 条件 | 动作 |
|---|---|---|
| `in_place` | 给一份尚未 accepted 的规格 | 不新建行，只更新该独立需求的条款 |
| `change` | 给一份已 accepted 的规格 | 依赖需求表建行，关联该规格 |
| `cross` | 给多份已 accepted 的规格 | 依赖需求表建一行，关联多份规格 |
| `new_spec` | 没给规格 | 独立需求表建行 |
| `out_of_board` | 显式指定 | 不进看板，确认单里注明不写 |

`--kind`/`kind` 可强制指定；变更单必须给`impact`、`affected`和`id`；新独立需求必须给`id`。

## bug登记与用例（内部调用）

`tf-register`把`tf-create-case`、`tf-bug-link-case`当作可内部调用的skill：

- **用户自建bug（`source=manual`）**：
  1. 按原流程登记bug（确认单只展示bug字段，不展示用例）；
  2. 按`tf-create-case`说明为这个bug设计并记录验证用例（`来源bug`指向该bug）；
  3. 用`tf-bug-link-case`把该用例挂到`bug.关联用例`。
  - 不新增`new_cases`输入字段；新用例的具体内容由`tf-create-case`技能说明定义和记录，不进入登记确认单。
- **test-check发现bug（`source=test`）**：
  - 不创建用例；复用已有用例，内部调用`tf-bug-link-case`只写`bug.关联用例`；
  - 用例原`来源独立需求`/`来源依赖需求`保持不变。
- **已有bug追加**：`evidence`/`specs`按原方式写入；`cases`（已有用例编号）由`tf-register`内部调用`tf-bug-link-case`写入。预览/apply 的 `next_steps`/`steps` 还包含两条仅测试主体可完成的**后续收口**步骤（标记 `advisory=true`、不阻断本次追加成功）：`record_defect_test_conclusion`（缺陷测试结论：由测试主体用 `tf-test-check --failure-reason/--failure-evidence/--defect-result BUG=failed|passed --apply [--confirm]` 或正常 run 结果路径登记原缺陷失败/通过；不得通用行 PATCH）与 `close_version_acceptance`（版本测试验收结论/必要版本处置：测试主体用 `tf-test-check` 写⑥failed/done；本版发现非空时经受管 `tf-release --drop-for-bug` 处置，不得手工改版本行）；每步带 `required_roles`/`required_role`/`condition`/`recovery`/`entry` 与当前主体 `caller.can_complete_all_required_steps`/`pending_role_requirements`。apply 回执的步骤项带 `followup_pending=true`/`closure_complete=false` 与顶层 `followup_required=true`，明确追加成功不等于整体收口完成。
- **`cases`/`--case`**：只接受已存在用例编号；它不是新用例输入，且不进入确认单摘要。脚本在bug批写并回读后自动内部调用`tf-bug-link-case`；重复关联幂等。
- **失败语义**：`cases`存在性、`关联用例`字段和`tf-bug-link-case`技能可用性在预览阶段预检；bug写入后内部关联失败时，报告会注明bug已写入但关联失败，需按回执核对补链。

## 用法

```bash
export TF_BASE=http://localhost:8090 TF_PROJECT=tableflow TF_AGENT=agent-tf-role

# 1) 先出确认单（默认只读，不写）
python3 scripts/tf_register.py --clause "..." --id 083-AR --dir specs/083-xxx/

# 2) 用户确认（可先改参数/JSON）后，带预览返回的 confirmation_id 写入
python3 scripts/tf_register.py --clause "..." --id 083-AR --dir specs/083-xxx/ \
  --apply --confirm <confirmation_id>

# 3) 一批混合项：预览 → 用户修改 → 确认后 --apply
python3 scripts/tf_register.py --payload items.json
python3 scripts/tf_register.py --payload items.json --apply --confirm <confirmation_id>

# 4) 单条bug（发现版本必须显式给出）
python3 scripts/tf_register.py --bug --title "..." --severity major \
  --source manual --found-version v1.20.1 --evidence "复现/期望/实际" \
  --apply --confirm <confirmation_id>

# 5) 已有bug追加证据
python3 scripts/tf_register.py --bug --existing-bug-id BUG-v1.20.1-01 \
  --evidence "补充复现环境..." --apply --confirm <confirmation_id>
```

`--payload` / `--json` 是 `items` 数组或 `{"items":[...]}`，项格式：

```json
{"type": "requirement", "clause": "…", "specs": ["082-AR"],
 "id": "DEP-01-BR", "impact": "…", "affected": "…"}
{"type": "bug", "title": "…", "severity": "major", "source": "manual",
 "found_version": "v1.20.1", "evidence": "…", "cases": ["已有用例号"], "specs": []}
```

`build_plan` 返回 `confirmation_id`；确认单不展示用例；用户修改登记字段或看板状态变化后需重新预览，旧确认号失效。

## 规则预检

发请求前查明显冲突（规格不存在、未验收却登记依赖需求、行已存在、发现版本不存在、字段缺失）；
最终判定仍由引擎执行，技能只转述引擎返回的规则号。

## 不做

- 不绑版本：需求登记不写`ver`、不把需求加入版本；新 bug 登记只通过受管版本处置动作影响发现版本，不直接 PATCH 版本行。
- 不绕过版本处置：发现版本处置必须内部调用 `tf-release --drop-for-bug`，不得直接改节点/发布状态。
- 155 口径：仅旧契约缺少「本版发现」/「本版发现数」字段按旧兼容；新契约字段存在但空/无值/计数 0 视为无发现，处置不得关版；本版发现关系非空时普通关闭/批量关闭/发布全部拒绝；关系与计数不一致按数据异常报告并零写入，不擅自清空关系或改计数；缺陷测试 passed/closed 后关系与计数历史事实保留，不能删除关系或改挂已知bug 绕过。
- 不直接推进或改写版本节点、跑测或验收灯位；新 bug 的发现版本处置只能按 094+DEP-25-BR 内部调用 `tf-release --drop-for-bug`，由后端受管动作在同一事务处理⑥failed/发布状态dropped/关闭字段，不直接 PATCH 版本行。
- 不清理或重写已有bug的历史来源；来源迁移由迁移脚本处理。
- 不直接写`bug.关联用例`；不创建test来源bug的用例；不新增`new_cases`字段；确认单不展示用例。
- 不检查/不新增bug的“目标版本”；bug登记只写`发现版本号`。


## 094 + DEP-25-BR：bug默认发现版本与版本处置

- 未显式给`--found-version`时：候选=前五灯`done`且最后一灯`done`或`failed`的版本（不按发布状态过滤），按版本号语义序取最大；没有候选时拒绝并要求显式给；显式值优先。
- 确认单新增：
  - `found_version_source`：`explicit`或`default_latest_completed`；
  - `version_effect`：版本表存在「本版发现」或（旧契约）发现版本最后一灯为`done`时为`{version,test_accept:"failed",release_status:"dropped"}`，否则`null`；确认号同时绑定该影响与版本行基线，预览后版本变化旧确认号失效。
- `--apply`确认后：
  - 新bug写入并内部完成用例关联；
  - 若`version_effect`存在，`tf-register`按发现版本聚合、内部调用独立skill`tf-release --drop-for-bug --apply --reason ...`，同批多 bug 同版只调用一次；由后端在同一事务复核本版发现非空并成套写入⑥`测试验收=failed`、`发布状态=dropped`、`关闭理由`/`关闭时间`（缺字段安全跳过）、`alive=false`；
  - **无论登记前⑥为 `done`/`todo`/`doing`/`failed`**，只要本版发现变为非空都按上述口径处置；适用`planned`/封版`sealed`/`released`/已`dropped`版本（已发布也改状态；`released→planned`仍禁止）；
  - 已`dropped`但⑥仍`done`：只补⑥`failed`及缺失关闭字段；已存在关闭理由/时间不重复改写；重复重放幂等，分步失败按回执只补未完成步骤；
  - 只改上述版本字段，保留其余节点、范围、用例清单、run、测试版本号、缺陷关联、发布时间与交付记录；
  - 追加已有 bug 证据/关联不重选发现版本、不触发版本处置；新契约字段存在但空/计数 0 视为无发现，缺陷处置不关版；关系/计数异常按数据异常拒绝并报告，不擅自清空；旧契约缺「本版发现」字段时保留仅⑥=`done`兼容语义，缺关闭字段安全跳过。
- `tf-test-check` 仍显式传当前版本且失败先写 `测试验收=failed`；失败用例确认登记新 bug 后同样由版本处置转 `dropped` 并补关闭理由/时间，不覆盖首次失败 run/历史；本版发现非空时 `tf-test-check` 与后端门禁均拒绝把⑥写为 `done`。

## 156-AR + 157-AR：预览步骤、失败恢复与确认单基线原子校验

- **预览必须展示后续步骤条件**：手工/测试来源缺陷的确认单与预览回执含 `next_steps`（`register_bug` → `dispose_version` → `create_validation_case` → `link_validation_case` 等，按实际来源/影响裁剪；已有缺陷追加为 `update_bug` → 可选 `link_validation_case` → `record_defect_test_conclusion` → `close_version_acceptance`），每步给出 `required_roles` / `required_role`、`required_credential`、`condition`、`recovery`、`status`、`order`（追加后续收口步额外带 `advisory=true` 与 `entry`，不要求本次追加完成）；顶层回执还提供 `next_steps`、`version_baselines`。`caller` 标明当前主体角色（身份模型项目经只读 capabilities 校验；旧契约标明未核实角色）、`can_complete_all_required_steps` 与缺失角色要求。创建来源bug验证用例、由 `tf-bug-link-case` 关联验证用例以及追加后的缺陷/版本收口必须由**测试主体**使用测试角色与自身项目 API Key（测试凭据）执行，开发主体不能替代；确认单仍不展示用例、不新增 `new_cases`、不改变用例确认范围。
- **确认单绑定与冲突**：确认号覆盖登记内容、目标/编号、发现版本/来源、`version_effect`、受影响版本基线快照与 `expected_revision`、后续步骤条件/调用主体以及批写操作摘要；`target_baseline`/`version_baseline` 含目标存在性/字段快照（如版本发布状态、⑥、本版发现关系/计数、发布条件、关闭理由/时间等）。任何内容/目标/发现版本/步骤条件或看板业务状态变化，旧确认号失效，必须重新读取、重新预览、重新确认。
- **服务端写事务内校验**：`--apply --confirm` 将确认绑定随 `/api/agent/tables/batch` 提交；服务端先取得写事务锁，重新读取当前目标行与版本行，与确认单绑定快照逐字段校验并核对操作摘要，再执行批写；无新建/更新的恢复路径同样走服务端基线校验。冲突/目标缺失/版本不存在整批零业务写入，返回具体对象、字段、预期/实际基线差异与重新预览要求，并保留脱敏失败审计（不含 API Key/口令）。失败/冲突过的旧确认号即使业务状态恢复原值也永久失效；已成功确认单的同主体同操作重放只读幂等返回。
- **分步失败恢复（R-REL-010）**：`--apply` 按“缺陷批写 → 版本处置对账/只补未完成处置 → 按回读补建/关联验证用例”执行；任一必需步骤失败/权限不足/冲突时继续保留已成功缺陷、版本处置、已创建用例与已有关联事实，不撤销、不重复登记缺陷/不重复建第二条用例/不重复关联、不覆盖首次关闭理由/时间；整体结果不得为 `success`，回执含 `steps`、`completed_steps`、`pending_steps`、`recovery` 与缺失角色/凭据/恢复入口。
- **恢复先回读只补缺项**：原开发主体不带测试凭据重试仍会明确失败于建例/关联角色限制，不假成功、不重复版本处置；测试主体重新预览并确认后，只为已存在缺陷创建恰一条来源bug验证用例并经 `tf-bug-link-case` 关联，再回读两侧一致；缺陷尚不存在的中断按正常新登记补齐全部步骤；同主体/测试主体重复恢复幂等。
- **版本处置对账**：版本已一致处置（⑥`failed`、发布状态`dropped`、关闭理由/时间、`alive=false`、本版发现关系/计数一致、发布条件`false`）跳过重复处置、返回 `changed=false`；仅缺关闭字段/`alive`等安全缺失时内部调用 `tf-release --drop-for-bug` 补齐并保留首次关闭理由/时间；本版发现关系/计数与回执不一致或处置后仍不一致时停止该缺陷后续建例/关联并报告具体冲突，不擅自重写历史/关系、不报告整体成功。旧契约缺字段按既有兼容语义对账。
- **角色隔离与旧契约**：身份模型与旧契约/未迁移项目下缺陷「关联用例」仅测试主体可维护，其他角色 PATCH/批量写返回 403、零写入并留脱敏失败审计（旧契约未配置角色的历史兼容键保持原行为）；身份模型项目开发主体写入用例表被拒绝、缺陷关联用例仅测试主体可维护；旧契约沿用既有权限/字段/来源/确认语义，不新增业务表/必填字段/契约，不静默迁移或破坏历史。新增/更新实现须同步回归并覆盖 `R-REG-002/003/004/005`、`R-REL-010`、`DEP-25-BR`、155 与旧契约。

## BUG-v1.23.39-01/02 职责边界（v1.23.40）

- 独立需求/依赖需求不再设测试状态与不适用裁决；需求历史测试状态只读保留，写入拒绝，不参与完成率、进度或⑥/发布门禁。进度/完成率/原计划快照/有效范围由开发状态 done 与缺陷测试状态共同决定；测试结论只落在用例/缺陷。
- 本技能**只登记**需求/缺陷；不代写、不自动推进对象测试状态。缺陷测试状态由 `tf-test-check` 按测试执行结果登记：失败用例来源为已有缺陷时登记原缺陷 failed 并复用（不新建/不关闭原缺陷，不进入本技能确认单）；通过时登记原缺陷 passed；仅无来源的新失败生成缺陷候选，经用户确认后交本技能登记。
- 来源缺陷悬空/关联异常由 `tf-test-check` 拒绝零写入并定位用例与缺失缺陷编号，不得由本技能兜底猜测或静默按无来源新失败登记；新缺陷登记后仍按 DEP-25-BR 执行版本处置。

## 120-AR 收口口径

- 新身份模型项目契约 `board@8/protocol@5`：项目双 Agent 独立 Key、六灯按开发/测试分段；双状态对象使用开发状态/测试状态（BUG-v1.23.39-01：需求对象测试状态已停用只读，仅缺陷使用测试状态）。
- 未闭环对象跨版本需显式顺延并留目标/原因；旧契约 `board@5/6/7` 保持只读兼容与显式迁移。


## 121-AR 双状态契约自适应

- 技能脚本按表实际字段自适应旧契约与 board@8 双状态项目（开发状态/测试状态），不再硬编码旧字段或旧状态值。
- 开发技能只写开发侧状态；检查技能按开发状态判据且不要求测试状态闭环；生命周期/登记技能兼容双状态并保留旧契约行为。

## 并发确认与恢复（v1.23.31 / FIX-156-002·003、FIX-157-001~003）

- 同一确认单同主体同内容并发或重试 `--apply --confirm <id>`：服务端在写事务串行校验，已成功确认单只读幂等重放（不再写业务、不递增 write_epoch、不新增成功批写审计）；技能按既有写审计返回一致的成功步骤/目标摘要，不把并发自写基线变化误判为旧确认失效。
- 外部主体修改版本基线/冲突重放/旧确认仍整批拒绝零写入、零写代次、零成功审计并永久失效，需重新读取最新状态、重新预览确认；`confirmation_status` 只读查询不新增表/字段/契约，旧契约保持既有确认单失效兼容。

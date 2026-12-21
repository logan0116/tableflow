---
name: tf-register
description: "需求与bug的统一登记入口（082/086/094/DEP-25-BR）：需求登记不挂版本，保留 in_place/change/cross/new_spec/out_of_board 分派；bug登记要求标题/状态/严重度/来源/发现版本/证据，来源只有 test（测试发现）/manual（手工登记），支持按已有bug编号追加证据；未指定发现版本时按 P30 取最新已完成版本，新 bug 使发现版本「本版发现」非空时确认后触发⑥failed+发布状态dropped+关闭理由/时间（旧契约缺字段按兼容语义），追加已有bug不重选发现版本、不触发处置；登记前先输出确认单供用户修改，确认后 --apply 一次写入一批；bug用例内部调用 tf-create-case/tf-bug-link-case，确认单不展示用例。触发词：tf-register、登记需求、登记bug、开变更单、classify、确认单、追加bug证据、发现版本。"
---

# tf-register：需求与bug统一登记

登记入口。取代 `tf-update`。

## 关键约束

- **需求登记不挂版本**：不再接受版本参数，不修改任何版本关系；需求进哪个版本留给`dev-plan`及以后。
- **bug 必填**：标题、状态（新登记为`open`）、严重度、来源、发现版本、证据。来源只允许`test`（测试发现）/`manual`（手工登记）。
- **发现版本与版本处置**：未显式给出 `--found-version` 时按 094/P30 取最新已完成版本（前五灯 done、最后一灯 done/failed，按语义版本最大，不按发布状态过滤）；显式值优先，不存在即停止。新 bug 使发现版本「本版发现」非空时按下文 094+DEP-25-BR 触发版本处置；追加已有 bug 不重选发现版本、不触发处置。
- **先确认后写**：默认只输出确认单和`confirmation_id`；用户可修改输入后重跑；带`--apply --confirm <confirmation_id>`才写入。一批只确认一次。
- **重复bug**：用`existing_bug_id`追加证据（可选关联规格/用例），不新建行、不改首次发现版本和其余字段。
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
- **已有bug追加**：`evidence`/`specs`按原方式写入；`cases`（已有用例编号）由`tf-register`内部调用`tf-bug-link-case`写入。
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
  - 追加已有 bug 证据/关联不重选发现版本、不触发版本处置；旧契约缺「本版发现」字段时保留仅⑥=`done`兼容语义，缺关闭字段安全跳过。
- `tf-test-check` 仍显式传当前版本且失败先写 `测试验收=failed`；失败用例确认登记新 bug 后同样由版本处置转 `dropped` 并补关闭理由/时间，不覆盖首次失败 run/历史；本版发现非空时 `tf-test-check` 与后端门禁均拒绝把⑥写为 `done`。


## 120-AR 收口口径

- 新身份模型项目契约 `board@8/protocol@5`：项目双 Agent 独立 Key、六灯按开发/测试分段；双状态对象使用开发状态/测试状态。
- 未闭环对象跨版本需显式顺延并留目标/原因；旧契约 `board@5/6/7` 保持只读兼容与显式迁移。


## 121-AR 双状态契约自适应

- 技能脚本按表实际字段自适应旧契约与 board@8 双状态项目（开发状态/测试状态），不再硬编码旧字段或旧状态值。
- 开发技能只写开发侧状态；检查技能按开发状态判据且不要求测试状态闭环；生命周期/登记技能兼容双状态并保留旧契约行为。

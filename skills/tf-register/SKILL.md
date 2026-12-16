---
name: tf-register
description: "需求与bug的统一登记入口（082）：需求登记不挂版本，保留 in_place/change/cross/new_spec/out_of_board 分派；bug登记要求标题/状态/严重度/来源/发现版本/证据，来源只有 test（测试发现）/manual（手工登记），支持按已有bug编号追加证据；登记前先输出确认单供用户修改，确认后 --apply 一次写入一批；核心 build_plan/apply_plan 可作子函数被其他技能调用。触发词：tf-register、登记需求、登记bug、开变更单、classify、确认单、追加bug证据。"
---

# tf-register：需求与bug统一登记

登记入口。取代 `tf-update`。

## 关键约束

- **需求登记不挂版本**：不再接受版本参数，不修改任何版本关系；需求进哪个版本留给`dev-plan`及以后。
- **bug 必填**：标题、状态（新登记为`open`）、严重度、来源、发现版本、证据。来源只允许`test`（测试发现）/`manual`（手工登记）。
- **发现版本显式给出**：本版不做默认归属到最新已完成版本，也不改版本的测试验收/发布状态；这些在后续版本实现。
- **先确认后写**：默认只输出确认单和`confirmation_id`；用户可修改输入后重跑；带`--apply --confirm <confirmation_id>`才写入。一批只确认一次。
- **重复bug**：用`existing_bug_id`追加证据（可选关联用例/规格），不新建行、不改首次发现版本和其余字段。
- **不重复实现**：`build_plan(client, items)` / `apply_plan(client, plan, report)` 是登记子函数，其他技能后续直接导入调用。

## 分派规则（仅需求）

| 判定 | 条件 | 动作 |
|---|---|---|
| `in_place` | 给一份尚未 accepted 的规格 | 不新建行，只更新该独立需求的条款 |
| `change` | 给一份已 accepted 的规格 | 依赖需求表建行，关联该规格 |
| `cross` | 给多份已 accepted 的规格 | 依赖需求表建一行，关联多份规格 |
| `new_spec` | 没给规格 | 独立需求表建行 |
| `out_of_board` | 显式指定 | 不进看板，确认单里注明不写 |

`--kind`/`kind` 可强制指定；变更单必须给`impact`、`affected`和`id`；新独立需求必须给`id`。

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
 "found_version": "v1.20.1", "evidence": "…", "cases": [], "specs": []}
```

`build_plan` 返回 `confirmation_id`；用户修改任何输入或看板状态变化后需重新预览，旧确认号失效。

## 规则预检

发请求前查明显冲突（规格不存在、未验收却登记依赖需求、行已存在、发现版本不存在、字段缺失）；
最终判定仍由引擎执行，技能只转述引擎返回的规则号。

## 不做

- 不绑版本：不写`ver`、不把需求加入版本、不改版本节点或发布状态。
- 不做发现版本默认归属、转红、废弃、已发布版本可废弃（后续版本）。
- 不推进任何版本节点，不改`跑测`/`验收`状态。
- 不清理或重写已有bug的历史来源；来源迁移由迁移脚本处理。

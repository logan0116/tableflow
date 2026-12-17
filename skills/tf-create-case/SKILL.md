---
name: tf-create-case
description: "场景5：Agent分析spec设计/用户故事/应用场景，设计具体场景下的用例，并用脚本记录到看板。必须且只能带一个来源（来源独立需求/来源依赖需求/来源bug）；来源没有关联版本或关联版本第四灯（开发验收）已绿时拒绝；不修改spec、不写版本关联、不建run、不走确认单。触发词：tf-create-case、创建用例、新增场景用例、新增bug验证用例、设计用例。"
---

# tf-create-case：按 spec 场景设计并记录用例

这个技能负责**创建用例**这一阶段：Agent 读 spec，分析设计、用户故事和应用场景，设计出具体场景下可执行的用例，再用脚本把用例记录到看板。

它**不改 `spec.md`**：方向只有 spec → 用例。用例来源必须正好是三者之一：

- `来源独立需求` → `独立规格需求`
- `来源依赖需求` → `依赖变更需求`
- `来源bug` → `缺陷`（用户自己创建bug时产生的验证用例）

## 何时用

- 用户要求“给某个spec/场景新增/补充测试用例”。
- 用户发现/提出一个新场景，需要针对该场景设计可执行用例。
- 用户自己创建了bug，需要给它建一条验证用例（先确保该bug已挂到目标版本的`关联的已知bug`）。
- 需要按 spec 的设计/用户故事/验收场景重新设计并记录一批用例。

## 何时不用

- 把已有用例关联到版本/建run → 1.20.8 的`tf-test-plan`（本版不做）。
- 把已有用例关联到bug → `tf-bug-link-case`。
- 登记需求或bug → `tf-register`。
- 修改规格文件 → 本技能明确禁止；如场景缺失，先由用户/规格流程修改 spec，再创建用例。
- 从已有用例派生/同步 → 后续`tf-test-plan`。

## Agent 的设计步骤

1. 读目标 spec（`specs/<dir>/spec.md`），以及来源需求/缺陷的上下文；重点看 User Stories、Independent Test、Acceptance Scenarios、FR 与 Edge Cases。
2. 明确应用场景：用户/系统在什么前置条件下执行什么操作、期望什么可观察结果。
3. 为每个具体场景设计一条用例：
   - `用例名`：能一眼看出场景/验证点；
   - `前置条件`：Given；
   - `操作步骤`：When，可多步换行；
   - `预期结果`：Then，必须可判定；
   - `优先级`：`P0`/`P1`/`P2`，默认`P1`。
4. 给每条用例选**唯一来源**：
   - 面向独立需求/规格：`source=indep`，`source_id=<独立需求编号>`；
   - 面向依赖变更单：`source=dep`，`source_id=<依赖需求编号>`；
   - 用户自建bug的验证用例：`source=bug`，`source_id=<bug编号>`。
5. 用脚本记录；先 `--dry-run` 看计划，再实际写入。

## 关键门禁

- **来源唯一**：每条用例必须且只能带一个来源；三个来源字段不允许同时填。
- **来源必须已关联版本**：
  - 独立需求查 `版本.独立需求管理`；
  - 依赖需求查 `版本.依赖需求管理`；
  - bug查 `版本.关联的已知bug`（**不是**bug的`发现版本号`）。
- 来源没有关联任何版本 → 拒绝，不写。
- 来源关联的所有版本都已`开发验收=done`（第四灯绿）→ 拒绝，不写。
- 来源关联多个版本时，至少一个版本第四灯未绿即允许；本技能不写版本关系。
- 项目仍是旧`来源规格`字段（缺少085三来源字段）→ 拒绝并提示升级；不静默回退。
- **本技能只写 `case` 行**：不写`bug.关联用例`、`版本.测试用例`、run行；不修改`spec.md`。

## 命令

```bash
export TF_BASE=http://localhost:8090
export TF_PROJECT=tableflow2
export TF_API_KEY=...
```

用例 payload 示例（数组或 `{"items":[...]}`）：

```json
{
  "items": [
    {
      "case_id": "084-AR-C01",
      "name": "创建版本后需求挂接并推进第一灯",
      "source": "indep",
      "source_id": "084-AR",
      "precondition": "版本v1.20.5已存在且第一灯为todo",
      "steps": "执行tf-dev-plan --version v1.20.5 --requirement 084-AR --apply",
      "expect": "需求进入独立需求管理，第一灯为done",
      "priority": "P1"
    }
  ]
}
```

```bash
# 预览（不写）
python3 scripts/tf_create_case.py --payload cases.json --dry-run

# 写入
python3 scripts/tf_create_case.py --payload cases.json --apply
```

- `case_id`/`用例号` 可省略：自动生成 `<来源编号>-Cnn`（如 `084-AR-C01`、`BUG-v1.20.4-01-C01`）；显式给了就用显式编号。
- 同编号、同来源重复提交：幂等更新该用例的内容；同编号但来源不同：拒绝。
- 一批里任一项校验失败：整批零写入（走后端批写事务）。
- 没有确认单；`--dry-run`只读预览。`--apply`是显式写入别名，默认也写。

回执为 JSON（`result`/`mode`/`checks`/`writes`/`readback`/`counts`），退出码 0=success、1=failed、2=unknown。

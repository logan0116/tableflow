---
name: tf-dev-plan
description: "版本唯一创建入口 + 推进版本第 1 节点「版本需求设计」（开发 Agent）：创建空版本或带需求/历史bug的版本，写入创建者开发责任；身份模型项目（board@8/protocol@5）①完成后停止，②由测试 Agent 负责；旧契约项目保留 --to 2/4 兼容编排。对已有版本在有效目标窗口内追加需求/历史bug，实际新增退回①②③④并由同一次调用重推第一灯；携带新需求时调用 tf-register 完成登记；校验版本范围、规格结构与缺陷复现证据。支持 --dry-run 零写入预览。触发词：tf-dev-plan、创建版本、版本创建、追加需求、追加bug、退回第一灯、版本需求设计、版本范围、需求挂载、推进第1节点、规格结构、specify 状态。"
---

# tf-dev-plan：版本范围确定了吗？

一个版本要开始动工，先回答两件事：**这一版到底包含什么**，以及**每份规格是否已经具备可开工的结构**。本技能推进第 1 节点「版本需求设计」，并为 spec 侧五个阶段状态写入取值；不写代码、不改验收、不撰写规格内容。

- 角色：开发 Agent（版本创建者同时成为该版本唯一开发责任）
- 节点：`ver.stage.plan`（字段名「版本需求设计」，四态 `todo/doing/done/failed`）
- 版本唯一创建入口：旧初始化入口已清退；通用行写接口不得创建版本；版本号必须由用户/调用方给出，缺失时只提示向用户确认，不自动编号
- 表作用域：读 `版本管理`/`独立规格需求`/`依赖需求`/`缺陷`（`bug` 只读）；写 `版本管理` 的节点、受管版本创建/委派，以及 `独立规格需求` 的 5 个 spec 侧阶段字段
- 口径来源：`docs/RULES.md`（R-PLAN、R-STAGE 等现行规则）、`docs/rules/contracts/board@8.yaml`/`board@7.yaml` 与 `specs/083-version-creation/spec.md`

## 何时用

- 版本刚建、需求已登记，要确认「范围定了」并推进第 1 节点。
- 发布前怀疑某版本范围是空的或挂错规格，要只读出报告。
- 想知道「推进第 1 节点还缺什么」。

## 何时不用

- 登记需求、开变更单 → `tf-register`。
- 改开发状态、推进回归 → 人工/缺陷流程。
- 派生用例、测试执行 → `tf-test-plan`/`tf-test-implement`。
- 建表、改字段 → 019 实现/T1，不在技能范围。

## 前置条件与检查项

| 检查 | 通过条件 | 不通过 |
|---|---|---|
| 版本存在 | `版本号` 行 id 命中 | `failed`，零写入 |
| 发布状态 | `planned` | `failed`（不动 released/dropped 版本） |
| 前序节点 | 第 1 节点无前序 | — |
| 版本范围 | `独立需求管理` / `依赖需求管理` / `关联的已知bug` 至少一项非空（`测试用例`/runs 不构成范围） | `failed`，零写入 |
| 修复/回归版 | 无新规格时，本版缺陷必须都有复现证据 | `failed`，列出缺证据的缺陷 |
| 规格就绪 | 每条规格的 `规格目录` 非空、`specs/<dir>/spec.md` 存在且有 Acceptance Scenario | `failed` |
| 变更单就绪 | 每条变更单 `条款` 非空、`关联的独立规格需求` 非空且目标存在 | `failed` |
| 场景数漂移 | 看板 `场景数` 与实测不一致时写入 `scene_drift`（提示，不阻断） | — |
| 结构下限（039） | 每份规格 US≥2、场景≥5、FR≥6、边界≥3 | `failed`，报出低于下限的维度 |

## 命令

```bash
export TF_BASE=http://localhost:8090
export TF_PROJECT=tableflow
export TF_AGENT=agent-tf-role
export TF_ORIGIN=human-request        # 可选：agent/human-request/seed
export TF_API_KEY=...                 # 受管版本创建/推进必需；只发送，任何输出都不打印

# 1) 创建空版本（只建版本 + 写入开发责任；六灯 todo；第一灯不推进）
python3 scripts/tf_dev_plan.py --version v1.20.4

# 2) 创建版本 + 挂接已登记需求/历史bug + 推进第一灯
python3 scripts/tf_dev_plan.py --version v1.20.4 \
  --requirement 082-AR --bug BUG-v1.20.2-01 --apply

# 3) 创建版本时携带新需求：由 tf-register 登记（先预览，再 --apply --confirm）
python3 scripts/tf_dev_plan.py --version v1.20.4 \
  --new-requirement '{"type":"requirement","clause":"...","id":"084-AR","dir":"specs/084-xxx/"}'
# 把输出里的 registration.confirmation 交给用户确认；确认后同一命令加：
#   --apply --confirm <tf-register confirmation_id>
# tf-dev-plan 不生成第二张确认单或自己的确认号。

# 4) 已有版本只推进第一灯（不带需求/bug列表）
python3 scripts/tf_dev_plan.py --version v0.7.0 --dry-run
python3 scripts/tf_dev_plan.py --version v0.7.0 --apply
python3 scripts/tf_dev_plan.py --version v0.7.0 --no-stage

# 5) 已有版本追加已登记需求/历史bug（进入测试阶段前）
python3 scripts/tf_dev_plan.py --version v1.20.5 \
  --requirement 084-REQ --bug BUG-084-1 --apply
# 追加成功有新增时：退回第一灯并由本次调用重推第一灯；
# 测试设计/开发/开发验收重置为 todo；已有用例与 run 记录保留。
# 若测试/测试验收非 todo、开发验收 done、已封版或已发布/废弃，则拒绝。

**创建/挂接边界**（v1.20.4 场景3；追加见下）：

- 只有开发 Agent 才能创建版本；旧契约项目仍需受管项目、已完成联测、项目内唯一有效入口，身份模型项目（`board@8/protocol@5`）仅按有效开发 Agent Key 与角色校验，不要求旧拓扑/联测；创建者写入该版本唯一开发责任。
- 新建版本没有测试责任：身份模型项目（`board@8/protocol@5`）只能先推进第①灯，②由测试 Agent 经 `--select` 建立测试责任后执行，③④再由开发推进；旧契约项目按原有前四灯兼容顺序执行。
- 已有版本带 `--requirement`/`--bug`/`--new-requirement` 列表时走追加（v1.20.5 场景4）；不带列表保持原第一灯推进。
- 追加只允许在进入测试阶段前：`发布状态=planned`、`开发验收 != done`、`测试`/`测试验收`均 `todo`、未封版；`开发验收=failed`允许追加并重置。
- 追加成功后：有实际新增时 `版本需求设计`/`测试设计`/`开发`/`开发验收` 重置为 `todo`，由同一次调用重推第一灯；`测试用例`/run 记录保留；已挂接项全部存在时不重复退灯。
- bug只追加已登记历史bug：发现版本必须存在且严格早于目标版本、状态只允许 `open`/`fixing`；不改 bug 字段，不在 dev-plan 新建 bug。
- 版本/开发责任/需求与 bug 挂接由后端同一事务完成；第一灯校验失败时版本与挂接保留、灯保持 `todo` 并返回原因。
- 新需求登记展示/确认/写入全部由 `tf-register` 负责；`tf-dev-plan` 仅调用并取回登记后的需求 ID。

> `--apply` 是写模式的显式别名（不传也写）；`--dry-run` 优先于 `--apply`。

退出码：`0` = `result=success`；`1` = `failed`；`2` = `unknown`。

## 修复版与回归版

没有新规格交付的版本（修复版、纯回归版）仍须由需求或缺陷界定范围：仅 `关联的已知bug`（或已挂接的独立需求/依赖需求）有效；仅 `测试用例`/runs 不构成范围，纯回归版也必须先建一条测试专用需求并挂到版本，通过需求把用例纳进来。
有缺陷时先校验每条缺陷都有复现证据（`证据` 字段非空），缺证据直接 `failed`——没有复现就不能算「范围已确定」。

## 写什么、怎么回读

先写 spec 侧五个阶段字段（需求 042-AR），再推进版本节点：

| 字段 | 取值规则 |
|---|---|
| `speckit-specify状态` | 结构下限通过即 `done`（不通过则整体 `failed`） |
| `speckit-constitution状态` | 有宪法版本或 `.specify/memory/constitution.md` → `done`，否则 `na` |
| `speckit-clarify状态` | 有 `## Clarifications` 且无「待定/TODO/未决/TBD」→ `done`；无该章节 → `na`；否则 `doing` |
| `speckit-analyze状态` | `na`（本项目未启用跨文档一致性分析），理由写入报告 `stage_na_reasons` |
| `speckit-checklist状态` | `na`（本项目未启用检查清单），理由同上 |

然后写版本节点：

```json
{"target": "ver/v0.7.0", "field": "版本需求设计", "value": "done"}
```

写接口返回 `success` 不算完成：随后 GET `/api/tables/<ver>/rows/v0.7.0`，比对「版本需求设计=done」，并把六节点快照写进 `readback["ver/v0.7.0#nodes"]`。三态按 012 协议：`400` 不重试，`503`/超时按 `unknown` 回读，回读不一致保持 `unknown`。

## 报告

```jsonc
{
  "skill": "tf-dev-plan",
  "role": "系统工程",
  "node": "版本需求设计",
  "mode": "dry-run",
  "result": "success",
  "checks": [{"name": "版本范围已确定", "ok": true, "detail": "规格 2 条 / 变更单 0 条"}],
  "writes": [{"target": "ver/v0.7.0", "field": "版本需求设计", "value": "done", "state": "skipped"}],
  "readback": {"ver/v0.7.0#nodes": {"版本需求设计": "todo"}},
  "counts": {"specs": 2, "changes": 0},
  "scene_drift": {"019-AR": {"recorded": 14, "actual": 15}}
}
```

## 常见坑

| 坑 | 说明 |
|---|---|
| 版本没挂需求就推进 | 范围没确定，`failed`；不要用空版本「先点 done 再补」 |
| 用 `场景数` 字段当场景真源 | 真源是 `specs/<dir>/spec.md`；字段不一致只提示，不阻断 |
| 直接改 `发布状态` 绕过 | 技能只推进 `planned` 版本；released/dropped 一律拒绝 |
| 把 `success` 当写成功 | 必须看 `readback`；写后回读不一致按 `failed` |
| 打印环境变量排障 | 严禁打印 `TF_API_KEY`/请求头；错误只引用字段名、行 id、HTTP 状态 |

## 不做

- 不撰写或修改 `spec.md` 内容；规格由需求方写，本技能只校验与登记。
- 不直接连 SQLite（`data/tableflow.db` 只属于服务端）。
- 不建表/不建字段/不改契约；缺表缺字段直接报「项目契约未就绪或缺少版本表/字段」。
- 不写 `indep.开发状态`，不写 `dep.开发状态`。
- 不推进第 2-6 节点（各有对应技能）。


## 089：执行2灯/4灯快捷编排（旧契约兼容；身份模型项目①后停止）

- `--to 1`（默认）：只推进第1灯「版本需求设计」。
- `--to 2`：第1灯成功后内部调用`tf-test-plan`，完成第2灯「测试设计」。
- `--to 4`：内部依次调用`tf-test-plan`→`tf-dev-implement`→`tf-dev-check`，完成前四灯。
- 仅旧契约项目兼容使用同一开发 Agent/Key 执行后续编排；身份模型项目（`board@8/protocol@5`）①后停止，②由测试 Agent 执行，③④由开发执行（见 115-AR）。任一灯失败立即停止并报告。
- `--dry-run`只预览第1灯、不调用后续技能；`--no-stage`不能与`--to 2/4`同用。
- `--test-cmd`可透传给`tf-dev-implement`（测试用）。
- 不跨包import：内部以独立skill脚本子进程调用。


## 115-AR 角色与编排口径

- 仅开发 Agent Key 可建版/推进①；开发 Key 无权执行②⑤⑥。
- 身份模型项目（`board@8/protocol@5`）：①完成后立即停止；跨角色 `--to 2/--to 4` 不再自动调用 `tf-test-plan`/`tf-dev-implement`/`tf-dev-check`，②由测试 Agent 执行，②完成后开发再执行③④。


## 120-AR 收口口径

- 新身份模型项目契约 `board@8/protocol@5`：项目双 Agent 独立 Key、六灯按开发/测试分段；双状态对象使用开发状态/测试状态。
- 未闭环对象跨版本需显式顺延并留目标/原因；旧契约 `board@5/6/7` 保持只读兼容与显式迁移。
- 128-AR：全新与显式迁移到 board@8 的身份项目建版/范围追加不再依赖 `managed_pilot`/旧设备/入口/联测，旧契约项目保持原校验。
- 128-AR：身份模型建版时 `dev_entry=None`；唯一 active 测试 Agent 默认绑定 `test_agent`、`test_entry=None`、`status=effective`，存在多个 active 测试 Agent 时 `test_agent/test_entry` 暂空、`status=dev_ready`，须由测试 Agent 后续显式 `--select`。
- 129-AR：board@8 历史缺陷挂载按开发状态/测试状态双状态判定；开发已解决（done）但测试未关闭仍可挂修复版，测试已关闭（passed/有效 na）或开发不修复/放弃拒绝；旧契约仍按旧 open/fixing 校验。
- 134-AR：顺延/重挂载目标窗口与普通范围追加统一，目标须 planned、alive=true、未封版、④未 done、⑤⑥ todo；非法目标拒绝零写入，实际新增时统一退①②③④并保留原清单/run/证据。


## 121-AR 双状态契约自适应

- 技能脚本按表实际字段自适应旧契约与 board@8 双状态项目（开发状态/测试状态），不再硬编码旧字段或旧状态值。
- 开发技能只写开发侧状态；检查技能按开发状态判据且不要求测试状态闭环；生命周期/登记技能兼容双状态并保留旧契约行为。

## DEP-26-BR 进度口径（四类完成率/通过率）

- **BUG-v1.23.39-01**：需求对象（独立需求/依赖需求）不再设测试状态；需求历史测试状态只读保留，不参与任何门禁、完成率或进度判定，写入被拒绝；测试结论只落在用例与缺陷。
- 开发完成率 = 原计划需求成员中开发状态 `done` 数 / 原计划总数。
- 测试通过率（缺陷测试通过率/已知缺陷待清与已修复）= 缺陷对象测试状态 `passed` 数 / 缺陷总数；需求不再计入测试通过率。
- 原计划完成率 = 原计划完整需求成员开发状态 `done` 数 / 原计划总数（需求不读取测试状态；缺陷按测试 `passed`）：不因重挂/顺延缩减分母，来源版本使用不可变的首次结论快照（与后续业务确认快照独立，重新确认只更新目标关系/有效范围/账本，不改写来源历史进度）；目标版本按自身实际结论独立计算。
- 有效交付范围完成率单独按当前有效交付范围成员计算（需求按开发 `done`、缺陷按测试 `passed`），与原计划指标分列，不反向缩小原计划分母；缺陷待清/修复仍按缺陷测试状态 `passed` 判定。
- 有效 `na` 仅适用于缺陷对象，单列（计数/理由/裁决/证据），不冒充 `passed`、不计入测试通过/原计划完成；无效 `na` 与历史迁移映射 `na` 按现行裁决/兼容规则单独标注、不计通过/完成，不静默补字段/改写历史。需求历史 na 只读保留，不进入有效/无效 na 统计。
- 测试未开始/空计划安全显示“未开始/0”或 `0/0`（ratio 安全 `0/N`，不除零/NaN）；需求进度不因历史测试状态 `pending/doing/failed/na/passed` 变化。
- `用例总数/已完成用例数/用例是否完成` 仍按 run 执行记录口径；旧契约 `board@5/6/7` 保持旧字段只读兼容。
- 业务读取接口：`GET /api/projects/{project_id}/versions/{version_id}/progress`（或 `/api/projects/{project_id}/progress?version=...`）直接返回四类率/计数/na 明细；不在前端另算第二套口径，不新增业务字段/表/缓存。
- 160-AR：来源版本首次结论快照（原计划完整成员/逐项首次结论/8/10）不可变，与后续业务确认快照独立并存；`/progress` 返回 `first_conclusion_snapshot`/`business_confirmation_snapshots`/`original_plan_members`/`effective_scope_*`，`/carry-overs` 区分首次与业务确认快照并保留只追加历史；重新确认只更新目标关系/有效范围/账本，目标 doing/passed/完成不改写来源历史。

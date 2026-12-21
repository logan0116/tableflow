---
name: tf-lifecycle
description: "执行独立需求的生命周期动作：unlink（从版本摘除需求并退回第2灯）、split（经tf-register校验/预览并确认后，原子新建承接需求+写拆分记录+活动版本退第2灯）、drop（摘版本+置dropped+活动未封版版本退第2灯）、cleanup（跨版本去重，不退灯）。前置条件与退灯窗口由引擎强制。触发词：tf-lifecycle、解除需求关联、unlink、放弃需求、拆分需求、去重、退回第2灯、dropped。"
---

# tf-lifecycle：解除关联、拆分、放弃、清理

## 动作

| 动作 | 做什么 | 退回第2灯 |
|---|---|---|
| `unlink` | 从版本`独立需求管理`摘除需求；需求行保留原状态，不置`dropped` | 是（指定版本） |
| `split` | 经`tf-register.build_plan`校验/预览，用户确认后一次原子写入：新建承接需求 + 原需求写拆分记录；**不改版本关联** | 是（原需求在当前版本中时） |
| `drop` | 摘除版本关系、置`dropped`、写放弃理由/时间 | 是（受影响的活动未封版版本） |
| `cleanup` | 同一需求跨版本重复只保留首次出现，其余摘除 | 否 |

## 退回第2灯口径（093）

- 重置：`测试设计`、`开发`、`开发验收`、`测试`、`测试验收`→`todo`；`版本需求设计`保持`done`，不重验第1灯；
- 允许窗口：`发布状态=planned`、未封版（无sealed交付）、`测试`/`测试验收`均`todo`、`开发验收`∈{`todo`,`doing`,`failed`}；
- 已发布/已封版/测试已开始/开发验收done：拒绝自动退灯、整次动作零写入；
- 保留：用例行、`版本.用例清单`、`版本.测试用例`(run)及结果、`测试版本号`、缺陷关联；不删历史；
- 三类状态（开发状态/测试状态）**不回滚**；被`unlink`的需求不挂版本但需求行保留；
- `cleanup`只去重历史关联，不退灯。

## 用法

```bash
export TF_BASE=http://localhost:8090 TF_PROJECT=tableflow2 TF_AGENT=agent-dev

# 解除需求关联（默认只读预览，--apply 才写）
python3 scripts/tf_lifecycle.py --version v1.20.14 --action unlink --spec 093-AR --apply

# 拆分：默认输出确认单（承接需求登记项 + 拆分记录），确认后 --apply --confirm 写入
python3 scripts/tf_lifecycle.py --version v1.20.14 --action split --spec 093-AR --to 094-AR --clauses "US2、US3"
python3 scripts/tf_lifecycle.py --version v1.20.14 --action split --spec 093-AR --to 094-AR --clauses "US2、US3" --clause "承接条款描述" --dir specs/094-split --apply --confirm <id>

# 放弃（活动未封版版本同步退第2灯）
python3 scripts/tf_lifecycle.py --version v1.20.14 --action drop --spec 093-AR --reason "能力取消" --apply

# 历史去重（不退灯）
python3 scripts/tf_lifecycle.py --version v1.20.14 --action cleanup --dry-run
```

## split 确认与原子性

- 承接需求走独立skill`tf-register`的`build_plan`子函数校验（不跨包import）；确认单同时包含承接需求登记项与原需求拆分记录；
- 确认号由“登记确认号 + 原需求/承接方/移交条款/版本/条款/目录”生成；`--apply`必须带相同`--confirm`，否则拒绝零写入；
- 确认后调用后端一次事务：校验/创建承接需求（使用`tf-register`计划值）+ 写拆分记录 + 活动版本退第2灯；
- `--clause`缺省 `承接 <原需求> 拆分移交：<clauses>`；`--dir`可选；
- `split`不改版本`独立需求管理`（保持原需求）；承接需求需要时另用挂载/`unlink`。

## 不做

- 不删行（`dropped`是终态，不是删除）；`dropped` 与 `released` 版本均不可物理删除，终态版本的通用 PATCH、批量写、生命周期/范围变更统一拒绝且历史只读。
- 不改已发布版本历史；已封版版本拒绝退灯/摘除；已关闭/已发布版本的原范围、顺延账本与证据完整保留。
- `cleanup`不退灯、不改run/用例。
- 不写测试验收标记与对象双状态字段；不回滚既有业务状态。


## 120-AR 收口口径

- 新身份模型项目契约 `board@8/protocol@5`：项目双 Agent 独立 Key、六灯按开发/测试分段；双状态对象使用开发状态/测试状态。
- 未闭环对象跨版本需显式顺延并留目标/原因；旧契约 `board@5/6/7` 保持只读兼容与显式迁移。
- 133-AR：版本有系统维护的 `alive` 状态；同一需求/Bug 不能新挂到多个 alive 版本；历史重复挂载只读保留。未通过对象只在用户显式调用 `version.remount` 时重挂载到后续 alive 版本，无自动挂载。
- 131-AR：源版本原计划保留完整项数与真实完成率（如 8/10），仅有效显式重挂载/顺延对象可从有效交付范围排除；发布/关闭仍按有效范围满足原门禁，不伪造完成、不改历史。
- 134-AR：普通范围追加/顺延/重挂载共用目标窗口与退灯规则：目标须 planned、alive=true、未封版、④未 done、⑤⑥ todo；非法目标拒绝零写入，合法接收实际新增时统一退①②③④并保留原清单/run/证据。


## 121-AR 双状态契约自适应

- 技能脚本按表实际字段自适应旧契约与 board@8 双状态项目（开发状态/测试状态），不再硬编码旧字段或旧状态值。
- 开发技能只写开发侧状态；检查技能按开发状态判据且不要求测试状态闭环；生命周期/登记技能兼容双状态并保留旧契约行为。

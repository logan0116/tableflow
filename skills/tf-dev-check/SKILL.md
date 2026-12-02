---
name: tf-dev-check
description: "推进 tableflow 版本第 4 节点「开发验收」（软件开发角色）：按客观判据——本版每份规格的 speckit 流程完备（八个阶段状态齐全、spec/plan/tasks 齐备且任务全勾选、结构满足 039 下限）——写 indep.验收状态=accepted，再写 ver.开发验收=done 并回读六节点。不需要人工判断，也不重跑单测。触发词：tf-dev-check、开发验收、第4节点、规格验收、accepted、验收清单、speckit完备。"
---

# tf-dev-check：开发说的「做完了」成立吗？

判据是客观的，**不含人的判断**：本版每份规格的 speckit 流程完备（八个阶段状态齐全、产物齐备、结构达标）。本技能据此把 `验收状态` 写成 `accepted`，再推进节点。

049 起判据从「认可 implement=done」改为「审查流程完备」：八个阶段除 `implement` 外允许 `na`，其余须为 `done`；`spec.md`/`plan.md`/`tasks.md` 须存在且非空；`tasks.md` 未勾选任务为 0；结构满足 039 下限（US≥2、场景≥5、FR≥6、边界≥3）。先前七个阶段字段写入后无人再查，空计划骨架也能通过。

## 两层分工（不叠加）

| 节点 | 判据 | 谁写 |
|---|---|---|
| 开发 | 代码完成 + 单测通过 | `tf-dev-implement` 跑单测、校验 `plan.md`/`tasks.md` 回链，成立才写 `speckit-implement状态=done` |
| 开发验收 | 本版规格的 speckit 流程完备 | **本技能**按判据写 `验收状态=accepted`，再推进节点 |

开发节点是「实现+单测成立」的唯一证据点；验收节点把这个结论翻译成「验收通过」。

**所以本技能不重跑单测**——重跑等于给同一件事加第二套判据。

- 角色：软件开发
- 节点：`ver.stage.dev_accept`（字段名「开发验收」）
- 表作用域：读/写 `版本管理`/`独立规格需求`，读 `依赖需求`/`缺陷`
- 口径来源：board@5 `rules.spec_done`、`rules.spec_done_precondition`、`rules.version_stage_completeness`、`rules.version_stage_gate_consistency`

## 判据清单

脚本实际校验以下各项，任一不满足即 `failed`：

| 项 | 判据 |
|---|---|
| 八阶段状态 | 每份规格的八个阶段为 `done` 或 `na`，`implement` 必须 `done` |
| 三份产物 | `spec.md`、`plan.md`、`tasks.md` 存在且非空 |
| 任务勾选与证据 | `tasks.md` 未勾选为 0；每条已勾选任务必须写「｜证据：」，空证据算假完成（059） |
| 结构下限 | US≥2、场景≥5、FR≥6、边界≥3（039） |
| 本版依赖需求 | 关联的变更单回归状态全部 `passed`（空集为真） |
| 本版缺陷 | 关联的缺陷状态全部 `closed`（空集为真） |
| 测试版本号 | 开发验收通过时写入版本行（050），已有值不覆盖 |

## 命令

```bash
export TF_BASE=http://localhost:8090 TF_PROJECT=tableflow TF_AGENT=agent-tf-role

# 只读预览：会写哪几份 accepted
python3 scripts/tf_dev_check.py --version v0.8.0 --dry-run

# 写入并推进节点
python3 scripts/tf_dev_check.py --version v0.8.0
```

## 写与回读

1. 逐份 PATCH `indep`：`验收状态=accepted`（已是 accepted 的跳过）
2. 表级读回：确认本版全部规格 `accepted`
3. 推进 `ver.开发验收=done`；GET 版本行比对六节点快照

## 常见坑

| 坑 | 说明 |
|---|---|
| 有规格 implement 未 done | `failed` 并列出是哪份；先回去把开发节点做完 |
| 手动填 accepted 再跑技能 | 不必——accepted 由本技能按判据写，人填等于绕过 |
| 想让技能重跑单测 | 不做：单测是开发节点的证据，重跑会造两套判据 |
| 已验收但想推翻 | 把 `验收状态` 改回 `pending` 再跑开发节点返工，不改历史结论 |

## 不做

- 不写 `speckit-implement状态`（开发节点的事）。
- 不跑单测、不改代码。
- 不推进第 5-6 节点。

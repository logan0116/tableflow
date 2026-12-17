---
name: tf-dev-check
description: "推进 tableflow 版本第 4 节点「开发验收」（软件开发角色）：按客观判据——本版每份规格的 speckit 流程完备（八个阶段状态齐全、spec/plan/tasks 齐备且任务全勾选、结构满足 039 下限）——写 indep.验收状态=accepted；受管试点版本提交一次封版（校验构建回执/成品归档/测试侧取用权，冻结清单，同时完成第四灯与唯一主验收待办）。不需要人工判断，也不重跑单测。触发词：tf-dev-check、开发验收、第4节点、规格验收、accepted、验收清单、speckit完备、封版、交付凭证。"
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

## 073 一次封版（受管项目 / `--seal`）

受管试点项目（`project_inits.managed_pilot=true`）或显式 `--seal` 时，第四灯不再只点灯：
先在构建与归档都完成后预检，再向 `POST /api/agent/v3/projects/{project}/deliveries`
提交一次封版。服务端在同一事务内冻结清单、完成第四灯、生成唯一主验收待办
（`tf-work next` 可见）；缺构建回执、归档不可取用或摘要不一致时第四灯不完成，
不创建验收待办。

```bash
python3 scripts/tf_dev_check.py --version v1.9.0 --seal \
  --source-commit $(git rev-parse HEAD) \
  --build-receipt release/_a-v190/build-receipt.json \
  --artifact-ref _sealed/v1.9.0/pkg.tar \
  --artifact-digest sha256:<64位摘要> \
  --default-line main --base-line v1.9.0-base
```

- `--build-receipt`：构建回执 JSON 文件或内联 JSON（对象；含 builder/commit/command/built_at 等）。
- `--artifact-ref`：归档根目录（`release/`，容器内 `/release`）下的制品相对路径；服务端校验存在、可读、摘要一致。
- `--default-line`/`--base-line`：默认线、实际基线；也可由 `POST .../deliveries/prepare` 预先记录。
- 缺省操作号 `seal-<版本>`；重放同请求返回同一交付号与待办号，同一版本不接受第二次交付。
- 封版后改范围/配置契约/验收清单/退灯/删除/重建/通用发布均被拒绝；发布只能走
  `POST .../deliveries/{id}/release` 提升同一成品；B 只追加执行与回执。

## 命令

```bash
export TF_BASE=http://localhost:8090 TF_PROJECT=tableflow TF_AGENT=agent-tf-role

# 只读预览：会写哪几份 accepted（受管封版只做预检）
python3 scripts/tf_dev_check.py --version v0.8.0 --dry-run

# 写入并推进节点（旧项目/未启用受管试点）
python3 scripts/tf_dev_check.py --version v0.8.0

# 受管项目或显式封版见上节参数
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
- 不推进第 5-6 节点；不重跑单测；封版提交一次，同号重建/二次签名是拒绝路径。


## 087：第四灯发布测试版本并闭合用例清单

- 开发验收通过时，`tf-dev-check`校验`版本.用例清单`：
  - 清单非空（无规格/无已知bug的版本可按空清单闭合）；
  - 清单引用case都存在；
  - 本版每份独立需求规格在清单中至少有一条来源用例；
  - 本版`关联的已知bug`的全部`bug.关联用例`都在清单内。
- 校验通过后写`测试版本号=vXtest`并把`开发验收`置done；此后`tf-test-plan`因第四灯done拒绝追加，清单闭合。
- 旧项目版本表无`用例清单`字段时跳过闭合校验（兼容）。


## 089：只校验不写状态；保留第四灯职责

- 三类状态（独立需求验收状态、依赖需求回归状态、bug状态）由`tf-dev-implement`写；`tf-dev-check`只校验，未达到即列为未完成项并拒绝，不再代写`accepted`。
- 第四灯通过时仍由`tf-dev-check`：
  - 校验并闭合`版本.用例清单`（见087）；
  - 发布测试版本（写`测试版本号=vXtest`）；
  - 推进`开发验收=done`。
- 发布链路不再代关bug。

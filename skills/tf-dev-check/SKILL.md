---
name: tf-dev-check
description: "推进 tableflow 版本第 4 节点「开发验收」（软件开发角色）：只校验不写三类状态——检查本版规格 speckit 流程完备、规格开发状态=done、依赖开发状态=done、已知测试状态=passed；校验并闭合版本用例清单；发布测试版本（测试版本号）并推进第四灯；受管试点版本提交一次封版。不写三类业务状态，不重跑单测。触发词：tf-dev-check、开发验收、第4节点、规格验收、验收清单、speckit完备、用例清单闭合、封版、交付凭证。"
---

# tf-dev-check：开发说的「做完了」成立吗？

判据是客观的，**不含人的判断**：本版每份规格的 speckit 流程完备（八个阶段状态齐全、产物齐备、结构达标），且规格与依赖的开发状态、已知bug的开发/测试状态已由`tf-dev-implement`写成 `done` 与 `passed`。本技能只校验，不再代写这些状态；通过后发布测试版本、校验并闭合`版本.用例清单`，再推进节点。

049 起判据从「认可 implement=done」改为「审查流程完备」：八个阶段除 `implement` 外允许 `na`，其余须为 `done`；`spec.md`/`plan.md`/`tasks.md` 须存在且非空；`tasks.md` 未勾选任务为 0；结构满足 039 下限（US≥2、场景≥5、FR≥6、边界≥3）。先前七个阶段字段写入后无人再查，空计划骨架也能通过。

## 两层分工（不叠加）

| 节点 | 判据 | 谁写 |
|---|---|---|
| 开发 | 代码完成 + 单测通过 | `tf-dev-implement` 跑单测、校验 `plan.md`/`tasks.md` 回链，成立才写 `speckit-implement状态=done` |
| 开发验收 | 本版规格完备 + 三类状态就绪 + 用例清单闭合 | **本技能**只校验；通过后发布测试版本并闭合清单、推进节点 |

开发节点是「实现+单测成立」的唯一证据点；验收节点把这个结论翻译成「验收通过」。

**所以本技能不重跑单测**——重跑等于给同一件事加第二套判据。

- 角色：软件开发
- 节点：`ver.stage.dev_accept`（字段名「开发验收」）
- 表作用域：读/写`版本管理`，读`独立规格需求`/`依赖需求`/`缺陷`/`测试用例`
- 口径来源：board@5 `rules.spec_done`、`rules.spec_done_precondition`、`rules.version_stage_completeness`、`rules.version_stage_gate_consistency`

## 判据清单

脚本实际校验以下各项，任一不满足即 `failed`：

| 项 | 判据 |
|---|---|
| 八阶段状态 | 每份规格的八个阶段为 `done` 或 `na`，`implement` 必须 `done` |
| 三份产物 | `spec.md`、`plan.md`、`tasks.md` 存在且非空 |
| 任务勾选与证据 | `tasks.md` 未勾选为 0；每条已勾选任务必须写「｜证据：」，空证据算假完成（059） |
| 结构下限 | US≥2、场景≥5、FR≥6、边界≥3（039） |
| 规格开发状态 | 每份本版规格`开发状态=done`（由`tf-dev-implement`写，本技能不代写） |
| 本版依赖需求 | 关联的变更单开发状态全部 `done`（空集为真；由`tf-dev-implement`写） |
| 本版缺陷 | 关联的缺陷测试状态全部 `passed`（空集为真；由`tf-dev-implement`写） |
| 用例清单闭合 | 版本`用例清单`非空（无规格/无已知bug可空）、用例存在、规格有来源用例、已知bug全部关联用例入清单（087） |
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

# 只读预览：只校验，不写状态/测试版本号（受管封版只做预检）
python3 scripts/tf_dev_check.py --version v0.8.0 --dry-run

# 写入并推进节点（旧项目/未启用受管试点）
python3 scripts/tf_dev_check.py --version v0.8.0

# 受管项目或显式封版见上节参数
```

## 写与回读

1. 校验本版规格`开发状态=done`、依赖`开发状态=done`、已知bug`测试状态=passed`（不写三类状态）
2. 校验并闭合`版本.用例清单`；发布测试版本（写`测试版本号=vXtest`）
3. 推进 `ver.开发验收=done`；GET 版本行比对六节点快照；受管/显式封版走一次封版

## 常见坑

| 坑 | 说明 |
|---|---|
| 有规格 implement 未 done | `failed` 并列出是哪份；先回去把开发节点做完 |
| 规格开发状态不是 done | `failed` 并列出未完成项；开发状态由`tf-dev-implement`在开发收口写，本技能只校验不代写 |
| 想让技能重跑单测 | 不做：单测是开发节点的证据，重跑会造两套判据 |
| 已验收但想推翻 | 把 `开发状态` 改回 `pending` 再跑开发节点返工，不改历史结论 |

## 不做

- 不写 `speckit-implement状态`（开发节点的事）；不写独立需求开发状态/依赖开发状态/bug状态（`tf-dev-implement`的事）。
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

- 三类状态（独立需求/依赖需求开发状态、缺陷测试状态）由`tf-dev-implement`写；`tf-dev-check`只校验，未达到即列为未完成项并拒绝，不再代写状态值。
- 第四灯通过时仍由`tf-dev-check`：
  - 校验并闭合`版本.用例清单`（见087）；
  - 发布测试版本（写`测试版本号=vXtest`）；
  - 推进`开发验收=done`。
- 发布链路不再代关bug。


## 115-AR 角色与编排口径

- 仅开发 Agent Key 可执行④；校验②产物/清单齐备；通过后闭合冻结版本用例清单，不改写测试验收事实。


## 120-AR 收口口径

- 新身份模型项目契约 `board@8/protocol@5`：项目双 Agent 独立 Key、六灯按开发/测试分段；双状态对象使用开发状态/测试状态。
- 未闭环对象跨版本需显式顺延并留目标/原因；旧契约 `board@5/6/7` 保持只读兼容与显式迁移。


## 121-AR 双状态契约自适应

- 技能脚本按表实际字段自适应旧契约与 board@8 双状态项目（开发状态/测试状态），不再硬编码旧字段或旧状态值。
- 开发技能只写开发侧状态；检查技能按开发状态判据且不要求测试状态闭环；生命周期/登记技能兼容双状态并保留旧契约行为。

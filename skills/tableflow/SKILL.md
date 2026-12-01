---
name: tableflow
description: "tableflow 多维表格看板的全套操作（软件开发/系统/测试三个角色共用一个包）。命令：tf-dev-plan（推进版本第1节点版本需求设计）、tf-dev-implement（第3节点开发：plan/tasks/单测收口）、tf-dev-check（第4节点开发验收：审查speckit流程完备与产物）、tf-test-plan（第2节点测试设计：场景派生用例并入版本）、tf-test-implement（第5节点测试执行）、tf-test-check（第6节点测试验收：用例全通过）、tf-register（登记需求/开变更单/分派落表）、tf-release-status（只读复算能不能发布）、tf-lifecycle（放弃/拆分/清理需求）。触发词：tableflow、看板、版本节点、版本需求设计、测试设计、开发完成、开发验收、测试执行、测试验收、需求登记、开变更单、发布条件、能不能发、放弃需求、拆分需求、六节点。"
---

# tableflow：看板操作技能包

一个包，九个命令。安装这一个目录即可，不需要再装其它 tableflow 技能。

## 先看约定

- **角色**：系统工程（需求设计/登记）、软件开发（开发/开发验收）、软件测试（测试设计与执行/测试验收）。
- **端口**：看板地址与项目名走环境变量，写入需要 `X-API-Key`（`TF_API_KEY`），技能只发送、从不打印。
- **口径来源**：`specs/019-test-contract/board@5.yaml`。技能不复制规则，只转述服务端返回的规则号。
- **三态**：`success` / `failed` / `unknown`。`503` 或超时按 `unknown` 回读，回读不一致不得当成功。
- **六节点**：版本需求设计 → 测试设计 → 开发 → 开发验收 → 测试 → 测试验收，串行推进。

## 命令索引

| 命令 | 脚本 | 角色 | 做什么 | 详细说明 |
|---|---|---|---|---|
| `tf-dev-plan` | `scripts/tf_dev_plan.py` | 系统工程 | 推进第1节点，校验版本范围与规格结构，写 spec 侧五个阶段状态 | [references/dev-plan.md](references/dev-plan.md) |
| `tf-test-plan` | `scripts/tf_test_plan.py` | 软件测试 | 推进第2节点，从 spec 场景派生用例并纳入版本，硬性纳入缺陷验证用例 | [references/test-plan.md](references/test-plan.md) |
| `tf-dev-implement` | `scripts/tf_dev_implement.py` | 软件开发 | 推进第3节点，plan/tasks/单测三个阶段收口 | [references/dev-implement.md](references/dev-implement.md) |
| `tf-dev-check` | `scripts/tf_dev_check.py` | 软件开发 | 推进第4节点，审查 speckit 流程完备与产物，不跑单测 | [references/dev-check.md](references/dev-check.md) |
| `tf-test-implement` | `scripts/tf_test_implement.py` | 软件测试 | 推进第5节点，写执行状态与结果 | [references/test-implement.md](references/test-implement.md) |
| `tf-test-check` | `scripts/tf_test_check.py` | 软件测试 | 推进第6节点，复算用例是否全部通过 | [references/test-check.md](references/test-check.md) |
| `tf-register` | `scripts/tf_register.py` | 系统工程 | 按 classify 分派一条需求落表（in_place/change/cross/new_spec/out_of_board） | [references/register.md](references/register.md) |
| `tf-release-status` | `scripts/tf_release_status.py` | 只读 | 复算某版本能不能发，给逐条缺口 | [references/release-status.md](references/release-status.md) |
| `tf-lifecycle` | `scripts/tf_lifecycle.py` | 系统工程 | 放弃/拆分/清理需求，前置条件由引擎强制 | [references/lifecycle.md](references/lifecycle.md) |

## 通用调用形态

```bash
export TF_BASE=http://<看板地址>:8090
export TF_PROJECT=tableflow
export TF_AGENT=agent-<角色>
export TF_API_KEY=...          # 写操作需要；只发送，任何输出都不打印

python3 scripts/tf_dev_plan.py --version v1.1.0 --dry-run     # 只读预览
python3 scripts/tf_dev_plan.py --version v1.1.0 --apply        # 真正写入（写后回读）
```

`--apply` 是写模式别名，`--dry-run` 优先于 `--apply`。

## 边界

- 不建表、不建字段、不改契约；缺表缺字段直接报「项目未迁到 board@5」。
- 不直接连 SQLite，只走 HTTP。
- 不写 `验收状态`（除 `tf-dev-check`）、不写 `回归状态`、不写 `bug.status`。

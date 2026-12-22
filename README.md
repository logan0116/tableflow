# TableFlow

[![CI](https://github.com/logan0116/tableflow/actions/workflows/ci.yml/badge.svg)](https://github.com/logan0116/tableflow/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

**TableFlow 是一款面向 AI Agent 协作的自托管研发看板。** 打开一个版本，就能查看这次交付包含哪些需求、谁负责开发和验收、测试留下了什么证据，以及还有什么问题会阻止发布。

团队成员在浏览器里查看业务数据。开发 Agent 负责前四个节点，独立测试 Agent 负责最后两个节点。管理员可以维护设备、Agent 和凭据。业务变更通过带身份的写接口提交，SQLite 保存业务事实和审计记录。

[快速开始](#快速开始) · [读懂一个版本](#读懂一个版本) · [接入团队](#接入团队) · [本地开发](#本地开发) · [文档导航](docs/README.md) · [Agent 操作约定](AGENTS.md)

## 快速开始

准备 Git 和 Docker，在仓库根目录运行以下命令。容器只监听本机，使用独立的数据卷。首次使用空卷时，容器会复制仓库自带的 `demo` 示例库，已有数据库会保留。

```bash
docker build --build-arg GIT_SHA="$(git rev-parse HEAD)" -t tableflow:local .
docker run --detach --name tableflow-demo \
  --publish 127.0.0.1:8090:8090 \
  --volume tableflow-demo-data:/data \
  tableflow:local
```

容器就绪后打开 [版本管理](http://127.0.0.1:8090/)，选择 `demo` 项目，点开一行版本查看详情。示例库用来熟悉页面，包含历史格式的数据。浏览示例无需配置管理口令。

| 想确认什么 | 本机入口 |
|---|---|
| 服务是否就绪、正在运行哪个提交 | [健康检查](http://127.0.0.1:8090/api/health) |
| 有哪些项目 | [项目列表](http://127.0.0.1:8090/api/projects) |
| 示例项目的版本表如何返回 | [版本表数据](http://127.0.0.1:8090/api/tables/fd-ver/table) |
| 接口接受哪些参数 | [交互式接口文档](http://127.0.0.1:8090/docs) |

用 `docker stop tableflow-demo` 停止示例，之后用 `docker start tableflow-demo` 重新启动。首次启动失败时用 `docker logs tableflow-demo` 检查日志。

> 人侧业务读接口默认无需认证。部署到团队环境前，请先读[安全策略](SECURITY.md)，限制访问范围，并为正式数据使用独立的持久卷。管理口令和 Agent 凭据通过受控渠道注入，切勿写进镜像、命令示例或仓库。

## 读懂一个版本

在「版本管理」中，先看六个节点，再看「发布」列里的发布条件和当前状态。右侧最末的「项目拓扑」页签用于核对项目身份、设备、Agent、版本和分工：`board@8` 身份模型项目显示「项目身份」视图（开发/测试 Agent 卡片、独立 Key 状态与管理动作），旧契约/兼容项目显示「设备 ↔ Agent」「版本 ↔ Agent」两幅可交互拓扑图，保留版本筛选、本版事实、入口/隔离/演练详情、节点拖动与重置、键盘/读屏路径和只读/管理解锁边界。独立规格需求、依赖变更需求、缺陷、测试用例四个表页支持按版本查看。

### 六个节点如何交接

| 节点 | 负责方 | 完成时应有的结果 | 技能 |
|---|---|---|---|
| ① 版本需求设计 | 开发 A | 明确交付范围，规格可核验，已知缺陷有复现证据 | [tf-dev-plan](skills/tf-dev-plan/SKILL.md) |
| ② 测试设计 | 测试 B（身份模型项目约定） | 按场景设计并选定本版要测的用例，写入设计清单；④前普通追加在事务内安全合并或拒绝过期快照，④后冻结 | [tf-test-plan](skills/tf-test-plan/SKILL.md) |
| ③ 开发 | 开发 A | 完成实现与单测，逐项记录需求验收、变更回归和缺陷处理结果 | [tf-dev-implement](skills/tf-dev-implement/SKILL.md) |
| ④ 开发验收 | 开发 A | 核对证据和用例覆盖，闭合设计清单，记录测试版本号；闭合后清单冻结，仅受管授权调整或测试命令按规则处理 | [tf-dev-check](skills/tf-dev-check/SKILL.md) |
| ⑤ 测试 | 测试 B | 确认被测版本，从成品入口实测，逐例留下结果和证据 | [tf-test-implement](skills/tf-test-implement/SKILL.md) |
| ⑥ 测试验收 | 测试 B | 核对执行结果、有效放行和适用的必测旅程；本版发现非空时不得为 done，按规则转 failed+dropped；记录验收结论 | [tf-test-check](skills/tf-test-check/SKILL.md) |

**④完成后，为什么有测试用例却没有执行记录？** 版本表的「用例清单」记录计划测试的场景，「测试用例」关联本版的执行记录。受管版本到⑤开始执行时才补齐记录。版本管理「用例」列现在明确区分两份事实：二灯完成且清单已有 N 条、尚无 run 时显示 `已设计 N 条 · 已执行 0 条`；有 run 后显示 `已设计 N 条 · 已执行 M/N`；空清单/空 run 保持 `0/0`。后端 `用例总数`、`已完成用例数`、`用例是否完成` 仍是 run 执行口径，空 run 时 `用例是否完成` 为真；不要只看这个布尔值，必须对照设计清单与执行记录。计划测 6 条、实际只跑了 5 条，即使全部通过，仍有 1 条待测。

### 六张表如何关联

| 表 | 一行记录什么 | 如何追溯 |
|---|---|---|
| 版本管理 `ver` | 一次计划交付 | 从版本号找到交付范围、六个节点、两份清单和发布状态 |
| 独立规格需求 `indep` | 一项独立能力 | 从需求编号找到规格、阶段证据和验收状态 |
| 依赖变更需求 `dep` | 对已验收规格的一次变更 | 查看受影响的规格、条款和回归结果 |
| 缺陷 `bug` | 一项已登记的问题 | 分开查看发现版本、解决版本和验证用例 |
| 测试用例 `case` | 一个可复用的验证场景 | 追溯到独立需求、依赖需求或缺陷中的一个来源 |
| 用例执行情况 `run` | 某个版本执行某条用例的结果 | 用 `版本号--用例号` 定位该版的执行结论和证据 |

> 版本表的「本版发现」由系统按缺陷的发现版本自动维护（发现版本等于本版的缺陷进入此集合）；「关联的已知bug」是人工挂载的、发现于更早版本的待清缺陷集合。本版发现的缺陷不能再挂入本版「关联的已知bug」。

### 怎样判断能否发布

**看板发布条件 = 六个节点全部 `done`，且本版发现数为 0（本版发现关系为空）。** 发布条件回答当前是否满足公式，发布状态记录版本处于计划中、已发布还是已废弃。

**本版发现判定（155）**：仅旧契约缺少「本版发现」/「本版发现数」字段按旧兼容；新契约字段存在但关系为空/无值/空数组且计数 0 视为无发现正常版本，缺陷处置不得关版；关系非空且计数一致为有效发现；关系与计数不一致按数据异常拒绝关闭/处置/预检/发布并报告实际值，不擅自清空。

**本版发现缺陷的版本不得保持绿色或 planned。** 只要版本「本版发现」非空，⑥测试验收不得为 `done`：无论缺陷是在⑥完成前还是完成后登记，版本都应转为 `测试验收=failed`、`发布状态=dropped`，写入关闭理由和关闭时间，发布条件变为 `false`。这覆盖六灯全 `done` 后再登记新 bug、先登记 bug 再尝试推进⑥、测试验收失败后登记 bug 等路径；处置保留其余五灯、范围、用例清单、run、测试版本号、缺陷关联、历史证据以及封版/发布事实，已发布版本不能改回 planned。追加已有 bug 的证据不重选发现版本、不重复触发处置。`tf-release --drop-for-bug` 是专用处置动作，普通 `--close`/`--close-drafts`、通用行写或伪造 run 都不能绕过。

**对象删除保护（153）**：被当前或历史版本范围、本版发现、缺陷首次发现/解决版本等引用过的独立需求、依赖需求、已知缺陷禁止物理删除；单条/批量删除与生命周期入口统一拒绝并保留对象行与历史关系，只能走 unlink/drop 等受管动作；存量悬空引用在阶段推进、发布预检与正式发布中明确报出缺失对象类型与编号并阻断。

例如，在 `v1.2.0` 发现缺陷，由 `v1.2.1` 修复。缺陷关闭后，`v1.2.0` 的发现数仍为 1。`v1.2.1` 将它列入关联的已知缺陷，并用自己的执行记录证明修复有效。两版可以复用同一条用例。

[tf-release](skills/tf-release/SKILL.md) 默认只读判定。正式发布前还要通过服务端预检，核对仓库版本、提交、标签和适用的封版原件。已封版的交付如果新增失败尝试，即使六灯仍为绿色，也不能发布。执行发布会推送 Git 标签、创建或复用 GitHub Release、在看板记账。回读一致后，按规则关闭更低版本的未封版过程稿。构建镜像和部署由独立流程完成，详见[发布规程](docs/release-process.md)。

## 接入团队

以下流程面向已创建的团队项目。先核对项目编号、契约绑定和六张业务表。新身份模型项目使用 [board@8](docs/rules/contracts/board@8.yaml) 与 [protocol@5](docs/rules/contracts/protocol@5.md)；旧契约项目保留 [board@7](docs/rules/contracts/board@7.yaml)/[protocol@4](docs/rules/contracts/protocol@4.md) 只读兼容与显式迁移。

**新建项目先选初始化路径。** 全新 `board@8/protocol@5` identity 项目可用 `tf-init init` 一次创建/复用项目、绑定契约、补齐六张业务表与字段、登记开发/测试 Agent 及各自独立 Key（默认预览，`--apply` 写入；需要管理口令；重复执行幂等；已绑定旧契约或已有历史数据的项目不会静默改绑，需走显式契约迁移）：

```bash
export TF_BASE=http://localhost:8090
export TF_ADMIN_TOKEN=...  # 仅受控初始化使用，不写入日志或仓库
python3 skills/tf-init/scripts/tf_init.py init --project <项目ID> --name "<项目名>" \
  --dev-name "开发 Agent" --test-name "测试 Agent" --apply
```

已有空拓扑的旧契约项目用 `tf-init onboard` 配置设备、入口和 Agent；旧项目迁到 `board@8/protocol@5` 必须走显式 preflight/begin/apply 迁移流程。新签发凭据只按主体交付一次，日常业务不使用管理口令。

1. **配置团队。** 管理员用 [tf-init](skills/tf-init/SKILL.md) 的 `onboard` 在尚未配置团队的项目中建立设备和 Agent 的绑定，至少配置一名开发 Agent 和一名独立测试 Agent。新签发的凭据存放在权限为 `0600` 的一次性交付文件中。每个 Agent 只领取自己的凭据，再独立执行 `connect`。
2. **登记工作。** 通过 [tf-register](skills/tf-register/SKILL.md) 预览需求、变更或缺陷，核对确认单后再写入。开发方用 `tf-dev-plan` 建版和挂接范围。拆分、解除关联、放弃需求由 [tf-lifecycle](skills/tf-lifecycle/SKILL.md) 处理。
3. **准备验证。** 用 [tf-create-case](skills/tf-create-case/SKILL.md) 创建场景用例，用 [tf-bug-link-case](skills/tf-bug-link-case/SKILL.md) 将已有用例关联到缺陷。复用用例保留原来源。
4. **协作交接。** 按上表推进六个节点。需要领取待办、提问、答复或核对操作回执时用 [tf-work](skills/tf-work/SKILL.md)。领取待办不会推进版本节点。

仓库提供 13 个技能。以下命令使用 Bash、Python 3.11+ 和 `sha256sum`，将全套技能安装到新的临时目录，便于检查内容。正式使用时选择 Agent 实际加载的技能目录。安装会覆盖目标目录中的同名技能，并清理已退役的 `tf-release-status`。

```bash
skill_dir="$(mktemp -d)"
bash scripts/install-skills.sh "$skill_dir"
(cd "$skill_dir" && sha256sum -c MANIFEST.sha256)
python3 "$skill_dir/tf-release/scripts/tf_release.py" --help
```

环境变量、凭据使用、写入确认和失败处理见 [AGENTS.md](AGENTS.md)。

## 本地开发

后端使用 Python 3.11+、FastAPI 和 SQLite WAL。前端使用 React、TypeScript、Vite 和 TanStack Table。准备 Bash、uv、Node.js 24、npm 和 curl，在仓库根目录运行以下命令。

```bash
uv sync --frozen --directory backend
npm --prefix frontend ci

# 仅首次体验时复制示例库，已有本地数据时跳过
if [ ! -e data/tableflow.db ]; then
  cp data/demo-seed.db data/tableflow.db
fi

TABLEFLOW_AUTH_MODE=enforced bash scripts/dev.sh --no-seed
```

打开 [本地前端](http://127.0.0.1:5173/) 或 [后端接口文档](http://127.0.0.1:8000/docs)。Vite 将 `/api` 代理到后端。按 `Ctrl+C` 停止，日志位于 `.dev-logs/`。需要空库时，在全新检出中跳过复制示例库的步骤。

启动时请保留上面的 `enforced`，开发脚本的旧默认值 `legacy` 会被后端拒绝。后端写接口要求有效凭据，仅提供 `X-Agent-Id` 无法写入。

### 运行检查

```bash
(cd backend && .venv/bin/python -m pytest -q)
(cd backend && .venv/bin/ruff check .)
(cd frontend && npx tsc --noEmit && npm test && npm run build)
python3 scripts/contrast_check.py
```

完整检查见 [CI](.github/workflows/ci.yml) 和 [AGENTS.md](AGENTS.md)。修改契约、模板、技能或发布行为之前，先读[项目宪法](.specify/memory/constitution.md)和[现行规则](docs/RULES.md)。版本进度以协调端看板为准；规则与文档入口见 [docs/README.md](docs/README.md)，规则源见 [docs/rules/README.md](docs/rules/README.md)，历史场景见[归档](docs/RULES.md)。

需要复核完整业务闭环时，可在临时目录/临时库运行 `backend/scripts/validate_business_flow_135.py --out <临时输出目录> --report <临时报告路径>`；历史交付证据用独立只读入口 `backend/scripts/verify_historical_delivery_evidence.py --root <历史证据目录>` 核验，原件不改写。UI 改动应在真实浏览器生成桌面/窄屏截图，并附结构/样式/对比度（正常文本至少 4.5:1）与可访问性断言；截图和验证证据放 `release/`，不提交进源码。

## 交付方式

**源码运行与 Docker 交付是当前正式支持的交付方式**：本地按上文使用 `uv sync`/`npm ci` 或 `scripts/dev.sh`，团队环境使用根目录 `Dockerfile` 构建镜像并通过容器数据卷运行。`Dockerfile` 以源码 + `data/` 运行，会同时复制包内模板资源与仓库 `data/` 兼容文件。

**wheel 独立安装的产品正式支持范围待确认（`pending_confirmation`）**：后端已将 `template_board8.py`、`template_board5.py` 及加载依赖作为 `tableflow.templates` 包资源随 wheel 交付，并用 `importlib.resources` 加载；源码树外安装、空库初始化、六表与首版创建的技术验证可通过。但 README、CI 与发布规程尚未承诺 wheel 独立安装/升级流程，不能把“wheel 能构建、技术验证可用”等同于“产品已确认支持独立 wheel 交付”，也不能把该项标为已修复或从待确认清单删除。核对依据、影响面、未验证内容与复验步骤见 [150 delivery-review](specs/150-wheel-template-resources/delivery-review.md)；在正式确认 wheel 交付方式前，不以 wheel 替代源码或 Docker 正式交付。

## 身份模型与兼容契约

新身份模型项目使用 `board@8/protocol@5`：项目双 Agent（开发/测试）独立 API Key、六灯按开发/测试分段、三表（独立需求/依赖需求/缺陷）统一 `开发状态`/`测试状态` 双状态、未闭环对象跨版本需显式顺延并留目标/原因；④后冻结设计清单，测试阶段由授权命令 `version.test_runs.materialize` 按闭合清单生成 run。旧契约 `board@7/protocol@4`、`board@6/protocol@3`、`board@5/protocol@2` 保持只读兼容与显式迁移；未显式迁移的项目按原绑定读取，`identity/init` 不会对已有历史数据的旧项目静默改绑或补写新状态。迁移回退需校验迁移身份和写入代次，有新写入时拒绝回退并保留全部迁移记录。收口说明与 111–120 追溯矩阵见 [改造收口说明](docs/product/next/2026-12-20-redesign-rollout-closure.md)，迁移与生命周期规则以 [docs/RULES.md](docs/RULES.md) 和契约/协议文件为准。

[贡献指南](CONTRIBUTING.md) · [变更记录](CHANGELOG.md) · [安全策略](SECURITY.md) · [MIT 许可证](LICENSE)

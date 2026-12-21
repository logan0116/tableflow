# TableFlow · Agent 工作约定

本文件适用于整个仓库。产品入口见 [README](README.md)。这里说明如何选对项目、执行已授权的任务、验证结果并交接。版本进度和测试结论以协调端看板为准。

## 开始任务

1. **确认任务和现场。** 查看用户指令、`git status --short` 和相关文件的差异。区分本次任务、已有改动和其他 Agent 正在处理的内容。保留并发工作，发现同一文件有新修改时先重新读取。
2. **确定规则。** [宪法](.specify/memory/constitution.md)是最高约束，[docs/RULES.md](docs/RULES.md) 是现行规则标准（由 [docs/rules/](docs/rules/README.md) 规则源生成）。评审稿与待讨论事项见 [docs/proposals/](docs/proposals/rules-migration-plan.md)，不直接作为实现依据。
3. **核对目标。** 涉及版本或业务写入时，先读协调端的项目、版本、分工、范围、六节点、封版与发布状态。对照对应 `specs/<编号>-*/` 下的规格、计划与任务；历史场景记录见[归档](docs/RULES.md)，文档入口见[docs/README.md](docs/README.md)。读不到看板时说明未核实的内容，不猜版本号或状态。
4. **确定变更范围。** [改造需求清单](docs/product/next/2026-12-20-redesign-requirements.md)和 [docs/proposals/](docs/proposals/rules-migration-plan.md)提供背景；历史台账已备份归档。草案须登记并经用户确认后实施。遇到未定的业务口径、优先级或产品取舍，列出影响并询问用户。评审和文档任务不自行扩展为登记、推进、发布或部署。

## 环境与身份

| 目标 | 用途与边界 |
|---|---|
| `http://192.168.1.117:8090` | 协调端，读取版本事实并通过授权技能记录进度。v1.20.4 起的系列工作记录在 `tableflow2`，旧项目 `tableflow` 保留历史，操作前按版本核对 |
| `http://192.168.1.117:8091` | 被测端。核对健康状态、构建提交与交付身份，B 从成品真实入口实测 |
| 118 | B 的独立验收工作区。A 不改其配置、数据或凭据，不在该环境代跑验收 |
| 155 | 生产环境。未经用户明确指令不得访问、修改或部署。历史生产迁移记录已随旧 docs 备份归档。同名项目须同时核对实例和项目 ID |
| 本地自动化测试 | 使用临时 SQLite、临时制品目录和本机环回服务。不得连接协调端、被测端或生产库 |

- 显式核对 `TF_BASE`、`TF_PROJECT`、`TF_AGENT`、`TF_ORIGIN`。技能的默认项目可能是 `tableflow`。写入前按目标项目指定，不能仅凭默认值选库。来源按实际取 `agent`、`human-request` 或 `seed`。
- 每个主体使用自己的项目凭据。`TF_API_KEY` 仅通过 `X-API-Key` 发送。`X-Agent-Id` 是调用标签，`X-Origin` 记录发起来源。保持 `TABLEFLOW_AUTH_MODE=enforced`，禁止旧身份回退。测试实施必须设置 `TF_ENV=test`。
- 服务端管理口令由 `TABLEFLOW_ADMIN_TOKEN` 提供。`tf-init onboard` 的管理授权使用 `TF_ADMIN_TOKEN` 或受支持的管理口令环境变量。管理凭据仅供受控配置使用，不交给日常业务 Agent。签发时使用仓库外的 `0600` 一次性凭据文件，按主体分别交付。不得把整份文件分发给各 Agent，不得在日志、报告、提交或对话里输出密钥、口令或完整环境。
- 同一版本的开发参与者不得承担独立验收。切换会话、凭据或角色不解除冲突。同机时逐项核对凭据、进程和数据隔离，未核实项明确标注。撤权、换绑或换人后核对新委派并重新联测。

## 选择执行入口

看板操作使用**已安装的技能**。先看实际加载目录里的 `SKILL.md` 和命令帮助，并与仓库 [skills/](skills/) 对照。安装清单只能证明对应文件与清单一致。发现版本差异先核对目标目录与源码提交，禁止静默覆盖其他 Agent 的安装。

| 任务 | 使用的技能 | 执行要点 |
|---|---|---|
| 项目初始化、联测 | `tf-init` | 新 `board@8/protocol@5` 身份项目用 `init` 一次创建/复用项目、绑定契约、补齐六张业务表与字段、登记开发/测试双 Agent 及独立 Key；已有空拓扑旧项目用 `onboard` 配置设备、入口与 Agent；每个 Agent 用自己的凭据 `connect`。初始化不建版本、不设默认分工 |
| 需求、变更、缺陷登记 | `tf-register` | 先出确认单，用户确认后带 `--apply --confirm <确认号>`。同批不重复更新同一目标；内容、目标行或预计影响改变时重出确认单。新 bug 命中发现版本后按 DEP-25-BR 触发版本处置；追加已有 bug 只补证据/关联，不重选发现版本、不触发处置。登记与挂版分开 |
| 创建用例 | `tf-create-case` | 独立需求、依赖需求、缺陷中选一个有效来源。核对编号、名称、可执行步骤及预期 |
| 缺陷关联用例 | `tf-bug-link-case` | 只追加已有用例，复用不改来源。手工新建缺陷补验证用例，测试发现优先关联失败用例 |
| 拆分、解除关联、放弃 | `tf-lifecycle` | 按 `split / unlink / drop / cleanup` 的适用窗口执行。拆分承接需求先预览并确认，保留历史证据 |
| 工作交接 | `tf-work` | 读取不会占用。领取后核对代次和时限，撤权、超时或重派后停止提交。迟到结果仅归档并交影响审查 |
| 发布判定、发布、关闭与缺陷处置 | `tf-release` | 默认只读。正式发布、普通 `--close`/`--close-drafts` 与 `--drop-for-bug`（新发现 bug 触发的版本处置）互斥；`--drop-for-bug` 将本版发现非空版本转⑥`failed`、发布状态`dropped`并写关闭理由/时间，保留历史/交付/发布事实，`released→planned` 禁止。执行前核对影响范围 |

### 六节点按顺序推进

| 节点 | 责任与技能 | 推进前的核对 |
|---|---|---|
| ① 版本需求设计 | A · `tf-dev-plan` | 核对独立需求、变更对象与历史缺陷。空版不点灯。所有本版缺陷先复现并留证，混合范围也逐项检查 |
| ② 测试设计 | B · `tf-test-plan`（身份模型项目） | 按场景补齐并选取用例。每个独立规格至少一条来源用例，已知缺陷的全部关联用例纳入。只写 `ver.用例清单`，不建 run。④前普通追加在写事务内安全合并或按过期快照拒绝，保留成员顺序与历史；④后冻结，仅授权清单调整或授权测试命令按规则处理 |
| ③ 开发 | A · `tf-dev-implement` | 实现与任务完成，单测通过，逐条证据充分。对应独立需求 `accepted`、变更 `passed`、已知缺陷 `closed`。保留有依据的不修复决定，不能用全局命令成功覆盖单项失败 |
| ④ 开发验收 | A · `tf-dev-check` | 核对八阶段、规格文件、计划、任务、证据和清单覆盖。只核验三类状态，不代填。通过后记录测试版本号并闭合清单；闭合后清单冻结，授权调整走独立受管 `manifest/adjust`，不得用普通追加绕过。交付封版另按交付流程判断 |
| ⑤ 测试 | B · `tf-test-implement` | 受管未封版版本先单独 `--select` 建立测试责任。选版不点灯。执行时按闭合清单补齐 run（`version.test_runs.materialize`），核对用例号、关联和版本，逐条记录实测与证据；范围/对象状态与顺延有效性按有效交付范围统一重核 |
| ⑥ 测试验收 | B · `tf-test-check` | 核对设计覆盖和每条执行结论，普通用例须通过或有效放行。未封版按 run 判据，已封版还须核对原件、必测旅程、阻塞和失败尝试；本版发现非空时⑥不得为 `done`（版本应转 `failed`+`dropped`）。不得以待执行、模拟或缺证据代替通过 |

- A 只准备开发证据、环境和交付制品。B 独立提出反例并从成品入口验证。A 不代填 B 的结果、不生成 B 的证据、不签验收。B 不修改交付或替开发补包。
- 身份模型项目①③④归开发 A、②⑤⑥归测试 B：`tf-dev-plan` 在①后停止，多 Agent 测试责任由测试 Agent 先选版，②由测试 Agent 用 `tf-test-plan` 完成，③④由开发执行；旧契约项目保留 `tf-dev-plan --to 2/4` 兼容编排。`tf-test-implement --to 2` 只编排测试域⑤⑥。收到 `awaiting_confirmation` 时等用户确认。预览、失败、命令异常、任务未勾选或证据缺失时停止后续步骤。
- 有独立规格或已知缺陷时不得以零条执行推进⑤⑥。无独立规格且无已知缺陷时按 P32 判断空清单。已有设计要逐条核对覆盖，报告并处理缺项、重复、错链及清单外记录。普通用例放行需标记、批准人和理由，结果改变后重核放行。必测旅程必须独立实测通过。
- ④通过后冻结设计。只有授权测试命令 `version.test_runs.materialize` 可以按闭合设计补建 run 并追加到 `ver.测试用例`，封版后也仅允许此项补建；授权 `manifest/adjust` 仅按自身的权限、预期修订、原因、审计与历史语义调整清单，普通追加只允许④前安全追加新增成员，不能删除/重排/替换或绕过冻结。受管 run 的实测结果由当前有效的测试责任人在⑥为 todo 时写入。
- 交付封版时固定原件、摘要、开发责任和唯一主验收。每版最多一份封存原件，后续只追加事实。实测失败保留尝试，先阻断并返回缺陷候选。环境阻塞单独记录。禁止通过重跑覆盖失败、自动登记、自动派修或自动建后继。确认产品缺陷后按授权流程派修。

### 变更范围和处理失败

| 事件 | 下一步 |
|---|---|
| 实际追加需求或历史缺陷 | 仅在计划中、未封版、④未通过且⑤⑥待开始时追加。历史缺陷须早于目标版且为 open/fixing。重新核验①，后续节点按序重跑 |
| 拆分、解除关联或放弃影响活动版本 | 按 P28 保留①，从②重跑。保留清单、执行和已有业务事实。`cleanup` 不退灯 |
| ④前向本版清单实际新增用例 | 服务端在写事务内基于最新已提交清单安全追加合并，或按过期预期修订/旧快照拒绝（409）要求重读；保留已有成员顺序、历史与 run/清单证据，只有实际新增成员触发③/④退回 `todo` 一次，②保持完成；重复/无新增/非法项/只拒绝路径不产生额外历史或退灯。④通过后闭合清单冻结，授权清单调整走独立受管入口，普通追加不能删除/重排/替换或绕过冻结 |
| ④业务验收失败 | ④记 failed，③联动回 doing。保留三类处理事实。预览或封版预检失败不写业务失败 |
| ⑥验收失败 | 先记录 `failed`，再对已执行且未通过、未有效放行的记录生成候选，显式指定被测版本；经用户确认后登记，待执行项不生成缺陷。登记新缺陷使本版发现非空后，⑥保持 `failed`、版本转 `dropped` 并写关闭理由/时间、发布条件 `false`，失败 run、验收尝试与历史证据保留，不重跑覆盖 |

新缺陷优先使用明确指定的发现版本；省略时按 P30 默认选择规则取①至⑤完成、⑥为 done 或 failed 的最大数值版本号，不按发布状态过滤。无候选时停止并请用户指定。确认单须展示 `found_version_source` 与 `version_effect`，确认号绑定所提交内容与目标版本基线；状态/内容变化后旧确认号失效，重新预览并确认。

**本版发现缺陷的版本处置（DEP-25-BR / P30）**：只要发现版本的「本版发现」非空，无论缺陷是在⑥测试验收完成前还是完成后登记（⑥为 `todo`/`doing`/`failed`/`done`），⑥测试验收都不得为 `done`。由 `tf-register` 在确认后通过内部调用 `tf-release --drop-for-bug`（后端 `version.bug_found.effect` 领域动作）统一处置：⑥转 `failed`、发布状态转 `dropped`（写关闭理由/关闭时间；已有则保留）、`alive=false`、发布条件为 `false`。适用 planned/封版/已发布/已 dropped 版本；保留其他五灯、范围、两份清单、run/测试版本号、缺陷关联、历史证据及发布时间/交付记录/封存原件，`released→planned` 仍禁止。追加已有 bug 的证据/关联不重选发现版本、不触发版本处置；同批多个新 bug 命中同版只处置一次；确认号/重试按 R-REL-010 只补未完成步骤，不撤销已登记 bug。后续修复另挂历史缺陷，不改首次发现版。

## 开发和写入边界

- 新身份模型项目使用 [board@8](docs/rules/contracts/board@8.yaml) 与 [protocol@5](docs/rules/contracts/protocol@5.md)；旧契约项目保留 board@7/protocol@4、board@6/protocol@3 与 board@5/protocol@2 只读兼容与显式迁移。字段与迁移同时对照对应契约；未显式迁移的旧项目按原绑定读取。先查项目绑定，不能将同一交付按两套规则判定。`identity/init` 只对真正空白项目或合法中断恢复生效；旧项目已有旧绑定/业务数据/迁移历史时必须走显式契约迁移（preflight/begin/apply，含账本、备份与回退边界），拒绝初始化不得静默改绑、补写新状态或破坏历史数据/历史证据。
- 业务表人侧只读。管理口令只允许受控维护设备、主体、绑定和凭据。不得借管理通道填写业务行、分工、验收或隔离结论。技能未覆盖的授权操作按当前接口契约执行。受管动作走对应领域命令，通用行写仅用于允许的非受管对象。禁止直接写业务库、绕过校验或从后台制造通过。
- **本版发现与版本进度口径**：`ver.本版发现` 由系统按缺陷发现版本自动维护，不得用通用写清空；本版发现的缺陷不得再挂入本版 `关联的已知bug`（待清集合只收早于本版发现的缺陷）。本版发现非空时：⑥置 `done`、发布预检/正式发布、普通关闭/`--close-drafts` 统一拒绝，不能通过伪造 run、删除发现关系或绕过 `version.bug_found.effect` 放行。后端 `用例总数/已完成用例数/用例是否完成` 仍按 run 执行口径（空 run 时 `用例是否完成=true`）；版本管理界面以 `用例清单` 展示“已设计 N 条”、以 run 字段展示“已执行 M/N”（二灯后无 run 为 `已设计 N 条 · 已执行 0 条`，空清单/空 run 为 `0/0`）。不得为展示修口径伪造 run/完成，也不得混淆设计清单与执行记录。
- 允许的通用行操作使用 `POST /api/agent/tables/{table_id}/rows/{row_id}` 新建、`PATCH` 更新。`values` 的键为字段 ID。先读项目、表和字段定义，逐项确认归属。批写中所有表须属于同一项目并匹配凭据。受管写按协议使用稳定操作号和预期修订，跨资源一致性由服务端事务保证。
- 成功后回读目标字段和回执。确定失败先处理原因。超时或结果未知先查原操作并对账，不换号盲重试。登记、关联用例、发现版本处置分步核实，只补未完成的步骤。写入和审计应在同一事务，失败保留脱敏审计。
- SQLite WAL 是唯一业务数据源。计算字段在写事务内重算，读侧不引入缓存、第二数据源或另一套判定逻辑。后端使用 FastAPI 与 uv，前端使用 React、TypeScript、Vite 和 TanStack Table。通用表格按字段类型和配置渲染，界面文案使用中文。
- 契约、模板或语义变更按宪法原则 VII 走规格或变更单。先对齐现行规则，再同步契约、协议、实现、技能、测试和迁移说明。宪法非目标内的能力不得提前实现。迁移须指定项目、预览、冻结写入、备份并校验，发生新写入后不得直接回退旧库。

## 验证和交付

行为改动先补能复现问题的回归，确认失败原因后再修复并复跑。技能端到端测试参照 [083 测试夹具](backend/tests/test_skill_e2e_083.py)，使用临时库、环回 uvicorn 和技能子进程。复核新旧契约时分别覆盖显式绑定和历史读取。

以下命令假定已按 [本地开发](README.md#本地开发) 安装依赖，从仓库根目录按改动范围执行。完整检查见 [CI](.github/workflows/ci.yml)。

```bash
uv lock --check --directory backend
(cd backend && .venv/bin/python scripts/check_contracts.py)
(cd backend && .venv/bin/python scripts/check_contract_drift.py)
(cd backend && .venv/bin/python scripts/check_skill_fields.py --strict)
(cd backend && .venv/bin/python scripts/check_rules.py)
(cd backend && .venv/bin/python scripts/build_rules_doc.py --check)
(cd backend && .venv/bin/ruff check .)
(cd backend && .venv/bin/python -m pytest -q)
(cd frontend && npx tsc --noEmit && npm test && npm run build)
python3 scripts/contrast_check.py
```

- **自动化与证据**：135 可重复业务闭环验证入口在 `backend/scripts/validate_business_flow_135.py`（测试/临时运行时使用临时 SQLite、临时输出目录与 `--out`/`--report`，现场生成 evidence/报告/失败现场；不得依赖 `release/` 忽略目录或历史 evidence，干净源码副本应可跑成功与失败注入，对象测试状态/完成率断言及错误注入需保持有效）；历史交付证据核验走独立只读入口 `backend/scripts/verify_historical_delivery_evidence.py`，缺失历史材料时明确 skipped 不阻断核心回归，存在时必须保留原件不被改写。技能端到端测试参照 [083 测试夹具](backend/tests/test_skill_e2e_083.py)。
- **UI/视觉与技能同步**：修改前端交互、布局或视觉时，需在真实浏览器生成桌面与窄屏证据（截图、结构/样式/对比度/可访问性断言；正常文本对比度≥4.5:1、大字/图形≥3:1），截图与观测放 `release/` 内、不提交进源码；既有测试不得删弱，补充必要的结构/视觉回归，运行 `npm test`、`npx tsc --noEmit`、`npm run build` 与对比度检查。改动技能或公共 `_tf_common` 后，核对已安装技能与仓库 `skills/` 文件哈希及 `MANIFEST.sha256`，避免静默覆盖其他 Agent 的安装。
- **交付方式与 wheel 边界**：当前正式支持的交付方式是源码运行（uv/npm/dev.sh）与 Docker（根目录 `Dockerfile`）。业务表模板 `template_board8.py`/`template_board5.py` 已作为 `tableflow.templates` 包资源随 wheel 打包并使用 `importlib.resources` 加载，源码树外空库初始化/六表/首版的技术验证可通过；但 **wheel 独立安装的产品正式支持范围仍为待确认（`pending_confirmation`）**，不得把技术可用或 `uv build` 成功冒充为已确认正式支持或标为已修复。依据、影响、未验证内容与复验方式见 [150 delivery-review](specs/150-wheel-template-resources/delivery-review.md)；Docker 无法实测时如实标注环境限制与复验步骤，不伪造通过。
- **发布前**按[发布规程](docs/release-process.md)核对六灯全 done、本版发现数为有效整数 0、本版发现关系为空；本版发现非空而⑥仍 `done` 或发布状态不是 `dropped` 属不一致，必须停止并先按缺陷处置规则处理，不得删改本版发现绕过。已关闭缺陷仍计入发现版。核对 `backend/pyproject.toml`、`backend/src/tableflow/__init__.py`、`frontend/package.json` 与目标版本一致，工作树干净，全量测试通过，目标提交无误。已封版时再次核对阻塞、所有失败尝试、必测证据、清单和原件摘要。
- **正式发布**仅在授权范围内使用 `tf-release --apply`。服务端预检通过后才可推送 Git 标签和创建 GitHub Release。使用发布领域命令记账，已封版时版本和交付须同时变为 released。回读状态和时间不一致或未知时停止清理，先核对远端与看板回执。普通关闭只针对未封版的 planned 版本。批量关闭省略 `--before` 会包含未来计划。发布不构建镜像、不部署。
- **提交与交接**按产品或治理文档、业务实现、试点配置分开提交。规格放 `specs/`，设计说明放 `docs/`。制品和证据放 `release/`，看板只引用路径、摘要和回执。`release/`、`deploy/pilot.env` 及明文凭据不得入库。不得覆盖历史。删除、不可逆变更等操作执行前先说明影响，未经明确授权不改线上配置。
- **报告结果**列明实际改动、验证命令与结果、未核实项和阻塞原因。区分本地回归与 B 的独立验收；视觉验收提供独立截图、命令/环境说明和结构/对比度/可访问性断言，交付/环境限制（例如 Docker 无法实测、wheel 支持待确认）如实标注，不得伪造或把待确认项写成已修复。新增项目级操作约定时同步更新本文件并随对应改动提交。

### 独立验收与测试经验（v1.23.13–v1.23.22 沉淀）

- **快照与运行环境**：B 独立验收从含改动的实际工作树复制到 `release/_tableflow2/tmp/` 快照，重新构建快照前端 `dist/` 再测，避免验证旧产物；记录关键源码 SHA-256、目标版本和提交。后端全量测试放到 `release/` 之外的干净临时副本运行（必要时 `git init` 并加入 `.gitignore`/`skills`），避免忽略目录、缓存文件、环境变量影响默认测试行为。
- **证据单一事实源**：每个用例落 `release/_tableflow2/evidence/<version>/<case>/checks.json`（`method=interface`、`fixture`、真实 `action`、逐条 `checks`、可核对 `observed`、`tested_by=测试 Agent`），并保存原始日志、真实浏览器截图、验收脚本与回执；`observed` 记录前置条件确实触发的真实值（例如接口 readiness 问题非空、`navigator.clipboard` 未定义）、修改前后的接口/库字段和 DOM 观测，不能只写“已通过”。严禁把 API Key、管理口令、`X-Admin-Token` 等密钥写进脚本输出、截图、证据或对话；管理口令通过子进程环境变量传递。
- **真实浏览器优先，区分故障层次**：UI/交互缺陷用 Playwright 真实 Chrome 复验，同时保留结构/样式断言与静态/单元测试；HTTP 非安全上下文必须通过非环回地址访问（`localhost`/`127.0.0.1` 属于安全上下文），先实测 `isSecureContext=false` 与 `navigator.clipboard` 缺失再操作按钮。浏览器“Failed to load resource 404/503”等网络日志与 `pageerror`/`TypeError`/原错误文案要分开记录；断言无运行时异常和原报错，同时把预期非 2xx 响应记录到 `bad_responses`。对修复要有回归对照（如旧契约项目仍应显示原告警），对条件型缺陷先证明前置条件成立，不能仅靠源码字符串包含测试下结论。
- **技能与看板推进**：测试阶段使用已安装技能并显式核对角色、独立 Key、`TF_ENV=test`、`TF_ORIGIN`；先 `--dry-run` 再 `--apply`。身份模型项目中②由测试 Agent 执行（`tf-test-plan`），⑤先 `--select` 建立/确认测试责任（幂等），由闭合清单生成 run，逐条以证据写明 `pass/fail/blocked`；独立验证后再回写缺陷 `测试状态` 与 run `验证方式`；⑥用 `tf-test-check` preview/apply 并回读 gate、六灯、发现数、缺陷闭环与发布条件。未经明确授权不执行发布/部署，不替开发代填实现或验收。
- **CI 可移植性与提交前检查**：推送前尽量复跑与 CI 完全一致的命令入口——`uv run pytest` 与 `python -m pytest` 的 `sys.path` 不同，测试所需根目录写入 `[tool.pytest.ini_options].pythonpath`；版本号变更后同步 `backend/uv.lock` 并跑 `uv lock --check`；测试不能假定 CI 缓存存在构建工具（如 `hatchling`），不得写死 `~/.cache/uv` 或强制离线，应保留环境 `UV_CACHE_DIR` 并具备离线→可联网重试→本地缓存回退。CI 失败用 `gh run view <id> --log-failed` 定位具体 step；一次修复可能暴露下一层故障，必须推送并观察新一轮两个 job 均 success 才算通过，不能只看第一处报错消失。
- **并发、口径与文档同步**：提交前查看 `git status --short`，只 `git add` 自己改动文件，保留其他 Agent 的并发修改，不把它们夹带进提交。角色/责任/规则变更要全仓搜索 README、AGENTS、各 `SKILL.md` 的 frontmatter/标题、脚本 docstring 与 `--help`、规则源 YAML 及生成的 `docs/RULES.md`（改源后跑 `build_rules_doc.py --check`），历史 `specs/` 不覆盖改写；技能变更核对已安装副本哈希与 `MANIFEST.sha256`。结论以现行规则源、实际代码/API 行为和独立证据为准，发现旧文档矛盾时先修口径并跑对应静态检查与回归，再报告“通过”。

# 117 开发交接：v1.6.3 → v2.0.0

> **历史试点记录**　本文保留当时的部署条件与排期。070–077 的新范围和建议次序见[产品评审稿 0.4](README.md)。维护现状以[维护方案](maintenance-v1.6.3.md)和协调看板为准。双机部署不作为后续产品的基准条件。

**交接人**　mcode（117 上的 A 侧会话）　·　**日期** 2026-12-15　·　**状态** 只读调研已完成，看板与仓库**零写入**

本文档写给在 117 上用 DeepSeek Harness 接手开发的会话。它不改变任何契约，也不代表产品已定稿；第 8 节的未决项必须问用户，不要替用户决定。

## 0. 目标与次序

从 v1.6.3 一路推到 v2.0.0，共 12 个版本：

| 段 | 版本 | 内容 | 口径 |
|---|---|---|---|
| 0 | 不占号 | 宪法 8.0.0 定稿、根 `AGENTS.md`、v1.6.3 方案补「只读技能报 apply」 | 纯设计/文档 |
| 1 | v1.6.3 → v1.6.5 | 旧约维护线：首次纳入完整性、双缺陷绑定与发布保护、验收记录可信性 | board@5，不改语义 |
| 2 | v1.7.0 → v1.14.0 | 070–077 各配一张 DEP-12…19 | 1.x 只加新入口 + 隔离试点 |
| 3 | v2.0.0 | DEP-20-BR 按项目启用受管新约 + 迁移演练 + 155 换库 | 需要 board@6 / protocol@3 |

版本号是排期建议：遇失败先插修复后继，未封版计划顺延，禁止为保排期修改历史。

## 1. 必读文件（按这个顺序）

1. `docs/product/next/README.md` — 产品承诺、版本与证据规则、交付路线表
2. `docs/product/next/operation.md` — 收件三档联测、版本生命周期、冻结原件只追加、严格用户验收
3. `docs/product/next/changes.md` — DEP-12-BR … DEP-20-BR 九张变更单（影响规格、跨规格验收、退回办法）
4. `docs/product/next/handoff.md` — 九个技能与新增 `tf-work` 的职责、维护线复现题
5. `docs/product/next/maintenance-v1.6.3.md` — v1.6.3 修复方案（根因、改点、验收判据、风险）
6. `docs/product/next/interface.md` — 工作台与分支图设计
7. `docs/product/next/requirements/070-077/*/spec.md` — 八份规格草案（**尚未登记**）
8. `.specify/memory/constitution.md` — 工作区是 8.0.0（未提交），HEAD 是 7.0.0
9. `docs/version-policy.md` — 一版一件事、什么时候不建版本

## 2. 已核对的基线（2026-12-15 只读）

| 项 | 事实 |
|---|---|
| 版本表 `tf-ver` | 56 行，最新 `v1.6.2`（released，发布时间 2026-12-14，六节点全 done，本版发现数 0，发布条件为真）；**`v1.6.3` 行不存在** |
| 独立需求 `tf-indep` | 67 行，最新 `069-AR`；070–077 **未登记** |
| 依赖需求 `tf-dep` | 11 行，最新 `DEP-11-BR`；DEP-12…DEP-20 **未登记** |
| 缺陷 `tf-bug` | 68 行，最新 `BUG-95`；**只有 5 条带「关联用例」**（BUG-91…BUG-95） |
| 用例 `tf-case` | 592 行，其中 7 条是缺陷专用用例（`BUG91-V1`、`BUG92-V1`、`BUG93-V1`、`BUG94-REGRESS`、`BUG94-UNIT`、`BUG95-DETECT`、`BUG95-FIELDS`，来源规格为空） |
| 执行 `tf-run` | 777 行 |
| 宪法 | 工作区 8.0.0（未提交），HEAD 7.0.0；8.0.0 自带待办：根 `AGENTS.md` 未建、`board@6`/`protocol@3` 契约未建、生产切换的冻结/备份/回滚方案要写进 plan |
| 未提交改动 | `.specify/memory/constitution.md`（+133/−19）、`.gitignore`、`.dockerignore`（新增 `release/` 与 `deploy/pilot.env`） |
| 未跟踪 | `deploy/pilot-compose.yml`、`docs/product/` |
| HEAD | `2600ab2`（fix(v1.6.2)） |
| 拓扑 | 协调端 8090（`tf-coord`，卷 `tf-coord-data`，看板真源）；被测端 8091（`tf-test`，卷 `tf-test-data`，镜像 `TF_TEST_IMAGE`，挂 `release/` 只读）。**两套库**。155 生产冻结在 1.6.2，本轮不碰 |

## 3. v1.6.3：方案在哪、本轮新增了什么

方案全文在 `maintenance-v1.6.3.md`（两个缺陷的根因、改点、实施顺序、验收判据、风险）。它没写、但这一轮核出来的：

1. **缺陷必须带「关联用例」**。`skills/tf-test-plan/scripts/tf_test_plan.py:222-262` 的 `_include_bug_cases` 会把版本「关联的已知bug」的关联用例硬性纳入执行清单；缺陷没有关联用例就直接 `SkillFailure`。先例是 BUG-91…BUG-95 各自挂的专用用例（来源规格留空，不会被派生覆盖）。
2. **灯2 的命令形状就是复现题**。按当前代码，缺陷纳入在 `main()` 里先跑（`tf_test_plan.py:327`），与 `--reuse-from` 不互斥；所以 `--reuse-from v1.6.2 --case <Y>` + 版本挂缺陷 = 缺陷用例 X ∪ 复用 Y，正是缺陷一的触发路径（动手前请复核这段分支）。
3. **建议的登记内容**（待用户确认）：`BUG-96` 复用路径整字段覆盖、缺陷用例 X 被冲掉，关联规格 `052-AR`；`BUG-97` 新模板「放行标记」必填无默认值，关联规格 `062-AR` 或 `019-AR`；专用用例 `BUG96-UNION`、`BUG97-DEFAULT`。
4. **建版本行的必填项**：版本号 + 六个节点字段（模板里都是 `required`）+ 发布状态 `planned`。
5. **9 份 `_tf_common.py` 已经漂移**：8 份 `e7c3b359…`，`skills/tf-dev-check/scripts/_tf_common.py` 是 `0f306a8f…`（`parse_tasks` 多返回 `checked_lines`）。维护方案要求统一并补「9 份 sha256 一致」的测试。
6. **缺陷二的复现入口**：`backend/tests/test_template_dep05.py` 的 `template` / `gate` 夹具 + `tableflow.seed.write_seed(db_file, data)`（`backend/src/tableflow/seed.py:185`，直接 `INSERT INTO row_records` 在 `:236`）；模板里 `r-waived`（放行标记）在 `data/template_board5.py` 的 run 表字段定义处，`required: True` 且无 `default`。预期现象：建 run 行被 400「字段「放行标记」必填」。
7. **维护方案里的行号**（`tf_test_plan.py:321/299/193/567`、`_tf_common.py:239/302/392`、`write_service.py:979/376/529/1319/1404`）是 2026-12-15 核的；`skills/` 与 `backend/` 自 HEAD 起未变，但动手前仍建议复核。

## 4. 六节点谁做、用什么

| 灯 | 技能 | 谁 | 备注 |
|---|---|---|---|
| 1 版本需求设计 | `tf-dev-plan` | A（117） | 修复版要求本版每条缺陷都有复现证据（`证据` 字段非空），否则 `failed` |
| 2 测试设计 | `tf-test-plan` | A（117） | 派生用例 + 缺陷用例强制纳入 + `--reuse-from` 复用；不建测试计划 |
| 3 开发 | `tf-dev-implement` | A（117） | 按 `maintenance-v1.6.3.md` 改代码 + 单测/回归 |
| 4 开发验收 | `tf-dev-check` | A（117） | 之后才是打包、被测端换镜像、kit 同步 |
| 5 测试 | `tf-test-implement` | B（118，人工在 Electron 里驱动） | 需 `TF_ENV=test` |
| 6 测试验收 | `tf-test-check` | B（118） | A 不得代填实测、不得代签测试验收 |

## 5. 环境与凭据（本文档不含任何明文）

| 项 | 值 |
|---|---|
| 协调端（看板真源） | `http://192.168.1.117:8090` |
| 被测端（B 的测试现场） | `http://192.168.1.117:8091` |
| 管理口令 | `deploy/pilot.env` 的 `TABLEFLOW_ADMIN_TOKEN`（只用于签发/吊销 key；**不打印**） |
| A 的 key | label `agent-a-dev`，key id `k-7c3db440` |
| B 的 key（在 118 上） | 协调端 `k-97db4a43`（`keys/key-b.txt`）、被测端 `k-b8baf66f`（`keys/key-b-test.txt`） |
| 技能环境变量 | `TF_BASE` / `TF_PROJECT`（默认 `tableflow`）/ `TF_AGENT` / `TF_ORIGIN`（`agent`/`human-request`/`seed`）/ `TF_API_KEY`（只进 `X-API-Key` 头，报告里永不出现）/ `TF_ENV=test`（`tf-test-implement` 必设） |
| 读接口（不鉴权） | `GET /api/tables/{table_id}/table`、`GET /api/tables/{table_id}/rows/{row_id}`、`GET /openapi.json` |
| 写接口 | `POST /api/agent/tables/{table_id}/rows/{row_id}`，body `{"values": {...}}`，头 `X-Agent-Id`、`X-Origin`、`X-API-Key` |
| 117 本地 | `release/` 是 gitignore 的制品归档区；`release/_b-kit/` 是 B 的 kit；`release/_b-keys/` 只剩 `issue_b_keys.py`、`probe_b_keys.py`（无密钥，运行时读 `deploy/pilot.env`） |

## 6. B 侧（118）现状与同步纪律

- B 跑在 118 的 DeepSeek Harness 桌面应用里，**由人手动打开工作区、发起会话**（desktop profile 由 Electron 独占，CLI 起不来；`b_run.py` / `b_receiver.py` 已删除）。
- 工作区 `C:\Users\18093\projects\pilot-accept`；技能在 **`.dsh\skills\tf-*`**（应用会自动加载这一份；`skills\` 目录是空的）。
- **同步 kit 不能推 `skills/`**（会把用户搬到 `.dsh\skills\` 的技能放回旧位置）；`scp` 的 `*` 通配带不上点目录，要单独推 `.dsh\skills\`。
- v1.6.3 会改 9 份 `_tf_common.py` → 必须重生成 `release/_b-kit/MANIFEST.sha256`（现 49 项）并逐文件核验后再同步。
- B 的隔离面**未核验**（它跑在用户自己的 dsh 桌面应用里，带浏览器、远程访问、屏幕控制等插件）。按宪法原则 VIII，B 的报告必须写明同机与否、凭据/进程/数据三项各自是否核验；**有未核验项不得写「已证明独立验收」**。
- 118 上 `python` 要应用重启后才是 3.12.10；SKILL.md 里的 bash 写法（`export X=y`、`$(cat …)`）在 PowerShell 要换算成 `$env:X = 'y'`、`(Get-Content … -Raw).Trim()`。

## 7. 已知坑（我踩过的，别重踩）

- **只读技能也报 `mode: apply`**：`skills/*/scripts/_tf_common.py:449` 是 `"dry-run" if args.dry_run else "apply"`，9 份都有；只读回执会失真。是否并入 v1.6.3 见第 8 节。
- **缺陷一的复现必须让假服务端每次读都深拷贝、PATCH 整字段替换**，否则缓存穿透会把缺陷完全掩盖（第一次内存复现就栽在这）。
- 118 上不要在 PowerShell 里对 dsh 输出做 `Select-String`（会刷出几百 KB 配置树）；把输出拉到 117 用 Python 过滤。
- 单条超长 shell 命令串在工具里会解析失败：拆成短命令，或把内容写进脚本文件再跑。
- `release/**` 默认被文件搜索忽略（gitignore），要显式包含并给窄路径。
- 不要在 117 上改用户的 dsh 配置；不要读 118 的 `.dsh/.credentials.yaml`；不打印任何密钥明文、不回显请求头。

## 8. 未决项（必须问用户，不要替用户决定）

1. **v1.6.3 第一步做到哪**。建议：补缺陷二的实跑复现 → 登记两条缺陷（各带专用验证用例）→ 建 v1.6.3 版本行 → 停下汇报。
2. **「只读技能报 `mode: apply`」是否并入 v1.6.3**。建议并入（与两个缺陷同属共享运行时，且会让 B 的只读回执失真）。
3. **两条缺陷的发现版本记 `v1.6.2` 还是 `v1.6.3`**。建议 `v1.6.2`（如实；后果是 v1.6.2 的本版发现数变 2、发布条件变否，发布状态仍是 released）。
4. **宪法 8.0.0 与 `.gitignore`/`.dockerignore`、`deploy/pilot-compose.yml` 是否先提交**。建议先提交宪法与忽略规则。
5. **被测端（8091）那套库怎么准备**：每次从协调端同步，还是由 A 按复现题搭一个现场。
6. **v1.6.3–v1.6.5 修完后是否发布**：155 冻结在 1.6.2、本轮不部署；不发布时发布状态怎么记（`version-policy.md` 允许长期 planned 或 dropped）。
7. **070–077 何时移入 `specs/`**：`README.md` 要求正式排入前先把当期规格移到 `specs/<编号>-<目录>/spec.md` 再登记；`board@6` / `protocol@3` 契约文件与根 `AGENTS.md`（v2.0.0 必需）尚不存在。

## 9. 审查约定

用户会在特定版本发布后请 mcode 审查。审查时我会要看：六节点回读、交付/封版清单与摘要、缺陷登记与证据、B 的实测证据（绝对路径）、kit 同步与 `MANIFEST.sha256` 核验记录、155 是否被触碰。

## 10. 这一轮做了什么、没做什么

只读：读路线图九份文档与八份规格、查协调端六张表的行数/字段/尾部行、查 `v1.6.2` 版本行取值、查缺陷的关联用例惯例、核 9 份 `_tf_common.py` 摘要、核模板与 seed 的相关行、读 B 的 kit 文档。

**没做**：没写看板、没建版本、没登记缺陷、没提交、没打包、没动 155、没改 118 或 dsh 的任何配置。

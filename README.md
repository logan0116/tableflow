# TableFlow

[![CI](https://github.com/logan0116/tableflow/actions/workflows/ci.yml/badge.svg)](https://github.com/logan0116/tableflow/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

**面向AI Agent的研发看板：人只读，Agent写，发布闸门由计算字段算出来。**

看板承载版本、规格、变更单、用例、执行与缺陷六张表；六节点串行闸门决定版本能否发布；每次写入都带调用方身份并落审计。FastAPI + SQLite + React，单容器自托管。

**A self-hosted R&D governance board where humans read and AI agents write.**

TableFlow runs the delivery process as data instead of documents: one board holds
versions, specs, change orders, test cases, runs and defects; six serial gates
decide whether a version may ship; every write goes through a typed HTTP API,
carries a caller identity, and lands in an audit trail. FastAPI + SQLite (WAL) +
React. 639 backend tests, no external services, single container.

[架构](#架构) · [快速开始](#快速开始) · [看板契约](#看板契约board5) · [API](#agent-接口) · [技能](#agent-技能) · [贡献](CONTRIBUTING.md)

---

## 为什么做这个

Agent 已经能写代码、跑测试、改文档，但「谁在什么时候因为什么把版本推进了一格」通常散落在聊天记录、CI 日志和人的记忆里。TableFlow 把这条链路做成一块可核验的看板：

- **人只读**：界面没有编辑入口，人看到的就是库里的真相，不存在「界面显示完成、实际没做」。
- **Agent 写**：所有变更走 `/api/agent/*`，按 `X-API-Key` 识别调用者，字段级变化另记 `business_changes`。
- **闸门是算出来的**：版本能不能发由计算字段给出——六节点全部完成、且本版发现缺陷数为 0 才为真。本版发现了缺陷就不发布，缺陷移交下一版，这是常规路径。

## 特性

| | |
|---|---|
| 六表看板 | 版本 / 独立规格需求 / 依赖变更需求 / 测试用例 / 用例执行情况 / 缺陷 |
| 六节点闸门 | 版本需求设计 → 测试设计 → 开发 → 开发验收 → 测试 → 测试验收，串行推进、不可跳过 |
| 计算字段 | ratio / rollup / sum / and / percent，写侧求值、读侧只读；闸门字段禁止人工覆盖 |
| 可核验的写 | 每次写入落 `write_audit`（含 key 标识、来源、结果），字段值真实变化才记 `business_changes` |
| 一次性凭据 | API key 只存 SHA-256，明文仅签发时显示一次；吊销即时生效 |
| 设置页 | 口令进入，页内签发/吊销 key，不需 SSH 上机 |
| 系统工程统计条 | 系统工程角色顶部两排八项指标：最新可用版本与进行中版本、处理的与未处理的独立需求与依赖需求、用例总计、未解决bug数；读接口一次聚合，口径与看板判据字段一致 |
| 本版发现 | 缺陷按发现版本自动聚合到版本行，界面分「新增bug」与「关联的已知bug」两列；本版发现的缺陷不计入后者，发现缺陷即本版不发布 |
| 证据与不可变 | 执行结果为通过时必须带证据；发现版本创建后锁定；语义字段不能改名或删除 |
| 静态检查 | 持续集成跑 pyflakes 类正确性规则与字段引用校验，拦住引用不存在的名字、契约改名后仍按旧名调用 |
| 工作收件 | 持久待办、领取代次与时限、问答、检查点与操作回执；`next` 按认证身份发现下一项；旧领取超时/改派/撤权后失效，提问与答复不点灯 |
| 一次封版 | 第四灯一次封存交付清单与唯一主验收待办；封版后改范围/配置/清单/退灯/重建全部拒绝；发布只提升同一摘要成品 |
| 用户实测 | 封版版本按真实入口逐次追加实测尝试；有效用户实测、无环境阻塞且无原版否决才能点亮测试验收；确认缺陷同事务永久否决、登记缺陷并派修 |
| 后继承接 | 确认缺陷即绑定同线首个可编辑后继或自动建立修复草案；继承未发范围、原清单与原反例；后继独立复验，发布后关闭缺陷；发布后故障只追加风险与回滚回执 |
| Agent 技能 | 11 个 `tf-*` 技能把「登记需求 / 开变更单 / 推进节点 / 派生用例 / 回写结果 / 判发布 / 领取待办」封装成可调用动作 |

## 截图

版本看板：六节点合并为灯组，发布条件是算出来的。

![版本管理](docs/assets/screenshot-main.png)

设置页：口令解锁后签发 / 吊销 API key，明文只显示一次。

![设置页](docs/assets/screenshot-settings.png)

## 架构

```mermaid
flowchart TB
  subgraph U["使用面"]
    U1["人 · 浏览器只读看板 + 设置页"]
    U2["Agent 技能 tf-* · 走 HTTP 写"]
  end
  subgraph FE["前端 React + Vite"]
    F1["App.tsx · 导航/版本筛选/弹窗编排"]
    F2["components/* · DataTable/Cell/Modal/Settings"]
    F4["api.ts · GET 读 + admin 写"]
  end
  subgraph API["HTTP 层 FastAPI · app.py"]
    A1["读接口 /api/*"]
    A2["写接口 /api/agent/*"]
    A3["管理接口 /api/admin/*"]
  end
  subgraph SVC["领域写服务"]
    S1["write_service · 校验·落库·审计·重算"]
    S2["board_rules / contracts · 表契约"]
    S3["calculation · 计算字段求值"]
    S4["version_stage / run_protocol · 六节点与 run 协议"]
    S5["stage_evidence / spec_lifecycle / change_flow"]
  end
  subgraph DATA["数据与身份"]
    D1["repository · 读查询"]
    D2["db · SQLite WAL + 索引"]
    D3["auth · api_keys / write_audit"]
    D4["admin · 管理口令"]
  end
  U1 --> F1
  U2 --> A2
  F1 --> F2
  F1 --> F4
  F4 --> A1
  F4 --> A3
  A1 --> D1
  A3 --> D4
  D4 --> D3
  A2 --> S1
  S1 --> S2
  S1 --> S3
  S1 --> S4
  S1 --> S5
  S1 --> D2
  D1 --> D2
  D3 --> D2
```

写入只有一个入口：`/api/agent/*` 全部进 `write_service`，由它统一做鉴权、校验、写库、审计与下游计算重算，没有第二条写路径。依赖单向无环。

## 快速开始

Docker（推荐，单端口 8090）：

```bash
git clone https://github.com/logan0116/tableflow.git
cd tableflow
cp deploy/.env.example deploy/.env   # 填 DEV_HOST / TEST_HOST 与管理口令
bash deploy/deploy.sh --env test     # rsync 到目标主机，compose 构建并起容器
curl -s http://<host>:8090/api/health  # 返回 version 与 commit，可核对线上产物对应哪次提交
```

不想用脚本就直接起来：

```bash
docker build -t tableflow:1.20.25 .
docker run -d --name tableflow -p 8090:8090 \
  -v "$PWD/data:/data" \
  -e TABLEFLOW_DB=/data/tableflow.db \
  -e TABLEFLOW_STATIC_DIR=/app/frontend/dist \
  -e TABLEFLOW_AUTH_MODE=enforced \
  -e TABLEFLOW_ADMIN_TOKEN=change-me-at-least-8-chars \
  tableflow:1.20.25
```

首次启动后签发一把 Agent key（界面右上角「设置」藏着这条命令的替代品）：

```bash
docker exec -i tableflow python -c "
from pathlib import Path
from tableflow import auth
from tableflow.db import connect_write, init_schema
conn = connect_write(Path('/data/tableflow.db')); init_schema(conn)
record, raw = auth.issue_key(conn, 'my-agent', note='示例')
print(raw)
"
```

本地开发：

```bash
cd backend && uv sync && uv run uvicorn tableflow.app:app --reload --port 8000
cd frontend && npm install && npm run dev        # 代理到 8000
```

容器默认 `TABLEFLOW_AUTH_MODE=enforced`（写请求必须带 key）；本地默认 `legacy`（未带 key 时回退 `X-Agent-Id`），方便调试。

## 看板契约（board@5）

口径的唯一来源是 [`specs/019-test-contract/board@5.yaml`](specs/019-test-contract/board@5.yaml)：

| 表 | 一行代表什么 |
|---|---|
| `*-ver` | 一个发布版本；持有独立需求、变更单、缺陷与执行清单，六个节点串行推进 |
| `*-indep` | 一份规格；八类 speckit 阶段状态 + 验收状态 |
| `*-dep` | 一张变更单；已验收规格被改动时记录影响面与回归 |
| `*-case` | 一条测试用例；由 `spec.md` 的 Acceptance Scenario 派生 |
| `*-run` | 某个版本执行某条用例的结果（`<版本号>--<用例号>`，一次一条） |
| `*-bug` | 一个缺陷；`closed` 是唯一终态 |

发布条件 = `and(六节点全部 done, 本版发现数 == 0)`。本版发现数由缺陷的发现版本自动聚合，人工不能直接改；
本版发现了缺陷，本版就不发布，缺陷移交后续版本。`发布状态` 的 `released` 会冻结该版本的范围、节点与状态。

## Agent 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/projects`、`/api/tables/{id}/table`、`/api/tables/{id}/rows/{row}` | 只读，无需鉴权 |
| GET | `/api/projects/{project}/work` | 071 人侧只读摘要：开放工作、责任主体、等待原因与配置缺口 |
| GET/POST | `/api/agent/v3/projects/{project}/work/*` | 071 工作收件：`next`/`show`/`operations/{op}` 认证读；`claim/renew/unclaim/checkpoint/ask/reply/complete/late-evidence` 认证写，需 `operation_id` 与 `expected_revision` |
| GET/POST | `/api/agent/v3/projects/{project}/deliveries/*` | 073 一次封版：`prepare`/`preflight`/封版、`by-version`/`artifact` 取件、`events` 追加、`release` 同包发布；需 `operation_id` 与 `expected_revision` |
| GET/POST | `/api/agent/v3/projects/{project}/deliveries/{id}/attempts|blocks|target|checklist|journey` | 075 用户实测：只追加尝试与环境阻塞/解除；失败确认同事务永久否决、登记缺陷并生成修复待办；读取目标、清单或实测记录 |
| GET/POST | `/api/agent/v3/projects/{project}/deliveries/{id}/successors|inheritance|deployments` | 076 后继承接：读取后继链、继承范围与部署/风险/回滚回执；发布后仅追加回执，不改原发布事实 |
| POST/PATCH/DELETE | `/api/agent/projects`、`/tables`、`/fields`、`/rows`、`/recompute` | 写，需 `X-API-Key` |
| POST/PATCH | `/api/admin/unlock`、`/api/admin/keys`、`/api/admin/keys/{id}/revoke` | 设置页，需 `X-Admin-Token` |

写响应统一三态：`{"result":"success"}` / `{"result":"failed"}`（400，不重试）/ `{"result":"unknown"}`（503，**不得当成功**，须回读确认）。071 工作路径的越权、修订过期与 `operation_id` 异体冲突返回 403/409，均为确定性失败、不自动重试。

## Agent 技能

`skills/` 下 11 个技能把流程封装成可调用的动作（Claude Code / DSH 等 Agent 可直接加载）：

| 技能 | 干什么 |
|---|---|
| `tf-register` | 按契约把一条需求分派到正确的表（新规格 / 变更单 / 就地改） |
| `tf-dev-plan` | 推进第 1 节点：校验版本范围与规格结构 |
| `tf-test-plan` | 推进第 2 节点：场景派生用例并纳入版本 |
| `tf-dev-implement` | 推进第 3 节点：plan → tasks → implement，跑单测 |
| `tf-dev-check` | 推进第 4 节点：审查 speckit 流程完备；受管试点或 `--seal` 走一次封版（构建回执、制品归档与摘要、唯一验收待办） |
| `tf-test-implement` | 推进第 5 节点：回写执行结果与证据 |
| `tf-test-check` | 推进第 6 节点：复算用例执行与结果，缺陷与回归只作旁证 |
| `tf-lifecycle` | 规格的 drop / split / cleanup |
| `tf-init` | 项目初始化（设备↔Agent 拓扑、默认分工、隔离披露、收件演练）与版本初始化（版本↔Agent 委派） |
| `tf-work` | 工作收件：`next` 发现待办，`claim/renew/unclaim` 领取代次与时限，`ask/reply` 双向问答，`checkpoint` 保存进度，`receipt` 按操作号对账；不点灯、不代签 |
| `tf-release` | 默认只读报告某版本能不能发；`--apply` 打标签、构建镜像、写看板发布状态，不部署 |

## 目录结构

```text
backend/    FastAPI + SQLite：只读 GET、/api/agent 写接口、/api/admin 设置页接口
frontend/   React + TypeScript + Vite
specs/      规格、契约与验收记录（001 起按需求编号分目录）
skills/     Agent 技能
data/       示例种子（* .db 不入库）
deploy/     部署脚本、compose、seed、容器入口
```

## 稳定性与版本

`v1.0.0` 起，board@5 契约与 `/api/agent`、`/api/admin` 接口按语义化版本演进：

- **MINOR** 只加字段与新接口，旧数据与旧调用继续可用；
- **MAJOR** 才改语义；同时提供 `backend/scripts/migrate_*.py` 迁移脚本与 [`CHANGELOG.md`](CHANGELOG.md) 升级说明；
- 数据库是单个 SQLite 文件，备份就是拷文件；`deploy/seed.sh` 用在线备份（`sqlite3.backup`）而不是直接复制；
- 每次构建把提交号注入镜像，`/api/health` 返回版本与提交，线上产物能对回具体提交；部署脚本拒绝脏工作树。

## 安全

默认按「内网单机」部署设计：无内置账号体系、只读接口不鉴权、写接口靠 API key 识别身份。要放到不可信网络，先读 [`SECURITY.md`](SECURITY.md)：前面加反代与 TLS、把管理口令换成强口令、限制 `/api/admin` 来源。

## 贡献

见 [`CONTRIBUTING.md`](CONTRIBUTING.md)。想动手的话，从 [`docs/good-first-issues.md`](docs/good-first-issues.md) 挑一条，用提问模板说一声即可认领；[`docs/roadmap.md`](docs/roadmap.md) 写了接下来做什么、明确不做什么。

跑一遍本地检查：

```bash
cd backend && uv run pytest -q
cd backend && uv run python scripts/check_contracts.py && uv run python scripts/check_contract_drift.py
cd frontend && npx tsc --noEmit && npm test && npm run build
```

## 许可证

[MIT](LICENSE)

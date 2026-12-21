# 150-AR 正式安装/交付方式核对与 wheel 支持范围

## 核对结论（依据逐项引用）

| 依据 | 事实 | 对支持范围的结论 |
|---|---|---|
| `README.md`「快速开始」 | 唯一快速开始路径是 `docker build ... -t tableflow:local .` 与 `docker run ... tableflow:local`；容器监听本机、使用独立数据卷 | Docker 镜像/容器是正式支持的交付方式 |
| `README.md`「本地开发」 | 使用 `uv sync --frozen --directory backend`、`npm --prefix frontend ci`、`scripts/dev.sh` 源码启动 | 源码运行（uv/npm）是正式支持的开发/交付方式 |
| `Dockerfile` | `COPY backend/src ./backend/src`、`COPY frontend/dist ./frontend/dist`、`COPY data ./data`，`ENV PYTHONPATH=/app/backend/src`，没有 `pip install` wheel 步骤 | Docker 以源码+`data` 运行；未承诺独立 wheel 安装 |
| `backend/pyproject.toml` | `build-system=hatchling`，`[tool.hatch.build.targets.wheel] packages = ["src/tableflow"]`；可构建 wheel，但未包含仓库 `data/`（修复前缺少模板） | 仓库具备构建 wheel 的配置能力，不等同于产品已承诺 wheel 独立交付支持 |
| `backend/uv.lock` | 仅锁定运行/开发依赖（fastapi、uvicorn、pyyaml、pytest、httpx、ruff），无 wheel 发布/安装脚本 | 未定义 wheel 独立安装/升级流程 |
| `.github/workflows/ci.yml` | CI 验证锁文件、契约/规则/静态检查、后端 pytest、前端单测/构建/审计；无 wheel 构建、安装、发布 job | CI 未验证 wheel 独立安装 |
| `docs/release-process.md` | 发布只做条件核验、Git 标签、GitHub Release、看板状态；明确“发布不构建软件包/镜像，也不执行部署” | 发布流程不包含 wheel 构建/分发 |
| 历史交付与 135/旧报告 | 历史交付使用源码/本地服务/Docker 说明，未发现 wheel 独立安装的正式发布/验收证据 | 历史证据不构成 wheel 独立安装正式支持依据 |
| 模板加载现状（修复前） | `bootstrap._load_template8` 按 `Path(__file__).parents[3]/data/template_board8.py` 加载，`template_board8.py` 又按同目录读取 `template_board5.py`；wheel 解包后无 `data/` | wheel 独立安装空库初始化返回 HTTP 500 / `FileNotFoundError`（缺 `template_board8.py`）；源码运行与 Docker 因有 `data/` 可用 |

## 明确分类

- **正式支持并保持验证的交付方式**：源码运行（uv、npm、`scripts/dev.sh`）与 Docker 交付（`Dockerfile`）。
- **wheel 独立安装**：产品正式交付支持范围**待确认**（`pending_confirmation`）。本次已针对 Review P2-12 完成模板包资源化与源码树外安装技术验证（`template_board8.py`、`template_board5.py` 随 wheel 交付并使用 `importlib.resources`/包导入可靠加载，源码树外空库初始化、六表与首版创建可运行），但不将“uv build 成功/技术可用”冒充为已确认的正式产品交付支持范围；不将 wheel 独立安装项直接标记为已修复/已确认支持。是否把独立 wheel 安装纳入正式支持、发布和维护流程仍需产品/交付负责人确认。

## 待确认事项的影响、未验证内容与复验方式

- **待确认事项**：wheel 独立安装是否纳入 TableFlow 正式支持/交付范围（README/发布规程/CI 未承诺，pyproject 可构建）。
- **影响面**：
  - 修复前 wheel 独立安装：空库 `POST /api/admin/projects/{project}/identity/init` 返回 HTTP 500 / 模板 `FileNotFoundError`，无法建六表与首版；
  - 源码运行、Docker 正式交付：不依赖 wheel 路径，既有 `data/`、`PYTHONPATH=/app/backend/src` 与包内模板加载均正常，不受本次资源化改动破坏。
- **未验证内容与限制**：本机 Docker CLI 存在但需按环境确认 daemon/镜像构建网络能力；若无法构建运行 Docker，仅做 Dockerfile 静态一致性与源码路径回归，不伪造 Docker 通过；发布流程不构建 wheel，生产交付流程是否采用 wheel 待确认。
- **复验方式**：
  1. 节点/源码树外验证：运行 `backend/tests/test_wheel_package_150.py`（离线构建 wheel、解包检查模板资源、源码树外临时 site-packages 启动空库初始化/六表/首版）；
  2. 源码与迁移回归：运行 `backend/tests/test_fresh_bootstrap_127.py`、`backend/tests/test_contract_drift_062.py` 及后端全量；
  3. Docker 验证（环境允许时）：`docker build --build-arg GIT_SHA="$(git rev-parse HEAD)" -t tableflow:150-check .`，`docker run --rm --publish 127.0.0.1:18090:8090 -e TABLEFLOW_ADMIN_TOKEN=... tableflow:150-check`，调用 health 与空库 identity/init 核对六表；若 daemon/网络不可用，记录环境限制与上述复验命令。
- **历史证据**：既有 release/历史报告原件保持只读，不删除、不改写、不伪造 wheel 已正式支持。

## 本次实测结果（2026-12-21）

- **wheel 技术验证**：`backend/tests/test_wheel_package_150.py` 通过；离线构建 `tableflow-1.23.12-py3-none-any.whl` 包含 `tableflow/templates/template_board8.py`、`template_board5.py`；从源码树外临时目录解包/导入启动空库，`identity/init` 返回 `200 ready=true contract=board@8/protocol@5`，六表创建成功且开发 Key 可创建首版 `v1.0.0`，日志无 `FileNotFoundError`、无 Key/口令明文。
- **源码运行**：`test_fresh_bootstrap_127.py`、`test_contract_drift_062.py`、后端全量与静态/前端回归通过（详见 149/150 计划任务证据与本轮验证命令）。
- **Docker 实测**：本机 Docker daemon 可用，执行 `docker build --build-arg GIT_SHA=150-check -t tableflow:1.23.18-150-check .` 成功；启动容器后 `/api/health` 返回 `status=ok commit=150-check`，对空项目执行 `identity/init` 返回 `200 ready=true contract=board@8/protocol@5`、六表创建成功、开发 Key 创建首版 `v1.0.0` 返回 200；镜像内 `/app/backend/src/tableflow/templates/template_board8.py`、`template_board5.py` 与 `/app/data/template_board8.py` 均存在。
- **待确认范围仍保留**：上述技术可用与 Docker 实测不改变“wheel 独立安装是否正式纳入产品支持/交付范围待确认”的结论；该项继续保留 `pending_confirmation`，不冒充已确认正式支持。

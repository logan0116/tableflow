# Feature Specification: 后端 wheel 模板资源打包与安装交付核对

**Feature Branch**: `150-wheel-template-resources`

**Created**: 2026-12-21

**Status**: Draft

**Input**: 2026-12-21 Review P2-12：后端 wheel 初始化找不到模板。`uv build --offline --wheel` 成功，将 wheel 单独解包到临时 site-packages 并从源码树外导入时，空库初始化 HTTP 500，模板加载返回 FileNotFoundError（缺少 `template_board8.py`）。`backend/pyproject.toml` 只打包 `src/tableflow`，`bootstrap.py` 按源码树寻找 `data/`；Dockerfile 另行复制 `data`，未验证 Docker 运行情况。须先核对项目正式支持的安装和交付方式；若支持 wheel 独立安装则完成包资源打包与源码树外验证；若存在产品交付范围待确认项则明确依据与影响并保留待确认，不得直接标记已修复。

## User Scenarios & Testing

### User Story 1 - 先核对正式支持的安装与交付方式，明确 wheel 范围或待确认项 (Priority: P0)

作为维护者与交付负责人，我需要先依据仓库正式文档、构建配置、Dockerfile、CI 与发布规程核对 TableFlow 正式支持的安装和交付方式，判断 wheel 独立安装是否属于产品正式支持/交付范围；若属于则明确包资源打包与源码树外安装验证要求；若不属于或交付范围存在待确认项，必须给出依据与影响并保留为待确认，不能把未验证的 wheel 独立安装标记为已修复。

**Independent Test**: 核对 README、Dockerfile、backend/pyproject.toml、backend/uv.lock、CI、发布规程与历史记录，形成可追溯的核对结论（支持的交付方式、wheel 构建/安装现状、模板加载路径、影响面）；对支持范围/待确认项逐条记录依据与影响，保留历史交付方式有效。

**Acceptance Scenarios**:

1. **Given** 仓库正式安装/交付文档与配置，**When** 执行安装交付方式核对，**Then** 结论必须逐项引用依据（README 快速开始/Docker 交付、本地源码运行说明、Dockerfile 的源码与 `data` 复制方式、`pyproject.toml` 的 wheel 配置、CI/发布规程等），明确哪些方式为正式支持、wheel 独立安装当前处于支持/不支持/待确认哪一种，并记录判断事实而不是猜测（`R-WHEEL-150-001`）
2. **Given** 核对结论认定 wheel 独立安装不属于正式支持范围或产品交付范围存在待确认项，**When** 形成交付/回归报告与看板清单，**Then** 必须把该项保留为待确认（含依据、影响范围：wheel 独立安装/空库初始化失败、源码与 Docker 交付是否受影响、未验证内容与复验方式），不得直接标记为已修复或删除/掩盖失败事实；保留既有交付方式正常（`R-WHEEL-150-002`）
3. **Given** 核对结论认定 wheel 独立安装属于正式支持/交付范围，**When** 进入 US2 实现与验证，**Then** 必须完成包资源打包、可靠加载与源码树外安装验证，所有成功判据满足后才能标记修复；若任一项未满足则保留失败/待确认，不伪造通过（`R-WHEEL-150-003`）

### User Story 2 - wheel 模板资源随包交付并可源码树外初始化（若适用） (Priority: P0)

作为部署者，在 wheel 独立安装被确认为支持范围时，我希望业务表模板及加载依赖作为包资源随 wheel 交付，从源码树外安装后可启动空库初始化、创建六张业务表并创建首个版本；同时源码运行与 Docker 交付方式保持正常。

**Independent Test**: 在临时空目录构建 wheel，将 wheel 安装到源码树外隔离环境/临时 site-packages，从非仓库工作目录导入并起服务/调用初始化，验证空库 identity/init 返回 ready、六张业务表创建、开发 Agent 创建第一版成功；同时运行源码路径测试与 Dockerfile 静态/现有交付回归（如环境允许 Docker 构建/运行则实测）。

**Acceptance Scenarios**:

1. **Given** 已确认 wheel 独立安装属于支持范围，**When** 构建并检查 wheel 内容，**Then** 业务表模板（`template_board8.py`、`template_board5.py` 及其加载依赖）作为包资源包含在 wheel 内，加载代码使用可靠包资源方式（如 `importlib.resources` 或包内资源文件定位）而非依赖源码树相对路径；同时保留源码运行/Docker 方式正常加载（`R-WHEEL-150-004`）
2. **Given** 从源码树外临时目录安装 wheel（脱离仓库 `data/` 与源码树），**When** 对空库执行项目身份初始化并创建首个版本，**Then** 初始化不再 500/FileNotFoundError，返回 ready=true 且 contract 为 board@8/protocol@5，六张业务表创建完成，开发 Agent Key 可创建第一版；运行日志/证据无 Key 明文（`R-WHEEL-150-005`）
3. **Given** wheel 资源打包完成，**When** 执行回归与交付检查，**Then** 源码运行（uv sync/本地启动）、Docker 构建/启动（含 Dockerfile 对 `data` 与包资源的处理）保持正常，契约/模板/实际字段一致检查、后端全量、ruff、规则/技能字段检查与前端测试构建通过；Docker 若因环境无法实测须明确标注未验证与环境限制，不伪造通过（`R-WHEEL-150-006`）

## Functional Requirements

- **FR-001**: 实现前必须核对项目正式安装/交付方式并记录可追溯依据：README 快速开始（Docker 构建/运行）、本地开发（uv/npm 源码运行）、Dockerfile（源码/DATA 复制、PYTHONPATH）、`backend/pyproject.toml`（wheel 构建配置/打包范围）、CI、发布规程与历史证据；结论区分支持/不支持/待确认及影响面。
- **FR-002**: 若 wheel 独立安装明确属于正式支持/交付范围：业务表模板及加载依赖（`template_board8.py`、其引用的 `template_board5.py` 等）必须随 wheel 作为包资源交付；加载代码必须使用可靠包资源方式（不得用依赖源码树深度的相对路径或仅从仓库根 `data/` 读取），且源码运行/Docker 交付继续可用（可保留兼容回退但不作为 wheel 主路径）。
- **FR-003**: 在源码树外隔离安装环境中验证 wheel：从临时目录构建 wheel，安装到临时 venv/site-packages，从非仓库工作目录导入并完成空库初始化（identity/init 或等价受管入口）、六张业务表创建、开发 Agent 创建首个版本；不得依赖仓库 `data/`、`PYTHONPATH` 指向源码或当前工作目录；无网络/无协调端/生产/8091/155 依赖。
- **FR-004**: 若核对结论认为 wheel 独立安装不在正式支持范围或存在产品交付范围待确认项：必须在规格/报告/清单中明确依据（仓库文档与配置证据）、影响（wheel 独立安装空库初始化失败、正式支持方式是否受影响）、未验证内容与复验方式，保留待确认状态，不得把该项直接标记为已修复或删除回归；若实现资源打包也不得冒充已确认支持范围。
- **FR-005**: 保持源码运行与 Docker 交付正常：Dockerfile 构建/运行（如环境可用）不因模板加载路径/资源改动失败；`data/` 中 demo seed 等运行资源与模板加载关系清晰；源码运行测试与既有初始化/迁移/契约回归保持通过。
- **FR-006**: 验证与证据：新增或调整回归覆盖模板资源打包/加载、源码树外安装初始化、源码运行、Docker 配置/可运行性说明与待确认清单（如适用）；运行后端全量、ruff、契约校验、契约漂移、技能字段 `--strict`、规则与前端测试构建；不得删减校验、伪造通过或改写历史证据。

## Edge Cases

- 仓库实际正式交付以 Docker/源码为主、wheel 未在 README 明确承诺：仍须如实核对并记录；若判断 wheel 超出/待确认支持范围，保留带依据的待确认项，不把"uv build 成功"等同于产品支持独立 wheel 安装。
- 模板依赖非单一文件：`template_board8.py` 依赖 `template_board5.py`（`Path(__file__).with_name`），打包与资源加载必须覆盖完整依赖链，不能只复制顶层文件导致源码树外仍 FileNotFoundError。
- 源码树内运行、可编辑安装或仓库根有 `data/` 时：必须优先使用包资源或安全回退，但不能掩盖 wheel 安装路径缺失；源码/Docker 行为不回归。
- 源码树外验证环境无仓库 `data/`、`PYTHONPATH` 未设置、cwd 在临时目录：初始化不得使用相对当前目录/源码树绝对路径；空库初始化后六表/首版/API 可用。
- Docker 环境不可用或无法执行 `docker build/run`：报告中明确标注未实测与环境限制、提供可执行复验步骤，不伪造通过；config/Dockerfile 静态一致性仍检查。
- 若实现资源打包后发现产品交付范围仍待确认：保留待确认项与依据，不将其从清单删除或改写成已确认；历史材料与既有交付方式不受影响。
- 敏感信息：wheel/安装/测试日志与证据不得输出 Key/口令/Token 或写入仓库。

## Success Criteria

- **SC-001**: 安装/交付方式核对结论有明确依据（README/Dockerfile/pyproject/CI/发布规程），wheel 支持/待确认边界清晰；待确认项含依据、影响与复验方式且不冒充已修复。
- **SC-002**: 若 wheel 属支持范围：模板及依赖完整随 wheel 打包、采用可靠包资源加载，源码树外隔离安装空库初始化/六表/首版创建通过；源码与 Docker 交付保持正常或未实测项明确说明。
- **SC-003**: 后端全量、ruff、契约/漂移/规则/技能字段与前端测试构建通过；无删减校验、无伪造通过、无历史证据被改写。

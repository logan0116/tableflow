# 实现计划：后端 wheel 模板资源打包与安装交付核对

- **需求**：150-AR
- **规格**：`specs/150-wheel-template-resources/spec.md`
- **基线修订**：首次

## 实现项

### US1 正式安装/交付方式核对与待确认边界（P0）

- 覆盖场景：150-US1-AS1、150-US1-AS2、150-US1-AS3
- 实现要点：逐项核对 `README.md`（Docker 快速开始、本地源码开发）、`Dockerfile`（复制 `backend/src`/`data`/前端构建产物、`PYTHONPATH`）、`backend/pyproject.toml`（hatchling wheel 配置与打包范围）、`backend/uv.lock`、`.github/workflows/ci.yml`、`docs/release-process.md` 与历史交付记录；新增 `specs/150-wheel-template-resources/delivery-review.md` 记录可追溯依据、结论：源码运行与 Docker 为正式支持交付方式，wheel 独立安装的产品正式支持范围保留**待确认**（`pending_confirmation`），同时明确修复前 wheel 空库初始化 500/FileNotFoundError 的影响、源码/Docker 不受影响、未验证内容与复验方式；即使完成资源打包与源码树外技术验证，也不冒充已确认正式支持或直接标记已修复。
- 验证方式：`backend/tests/test_wheel_package_150.py::test_150_delivery_review_records_evidence_and_pending_scope`、`delivery-review.md`。

### US2 wheel 模板包资源、源码树外初始化验证与源码/Docker 交付保持（P0）

- 覆盖场景：150-US2-AS1、150-US2-AS2、150-US2-AS3
- 实现要点：
  - 新增包内模板资源 `backend/src/tableflow/templates/template_board5.py`、`template_board8.py`（board@8 依赖同包 board@5，含完整依赖链）；`data/template_board5.py`、`data/template_board8.py` 改为兼容转发到包内资源，保持源码运行/旧脚本按路径加载行为一致。
  - `backend/src/tableflow/bootstrap.py::_load_template8` 使用 `importlib.resources.files("tableflow.templates")` 校验模板资源并通过包模块 `tableflow.templates.template_board8` 加载，不再依赖仓库根 `data/` 相对路径；hatchling 配置 `packages = ["src/tableflow"]` 使模板 `.py` 资源随 wheel 交付。
  - 新增 `backend/tests/test_wheel_package_150.py`：离线构建 wheel 并解包检查 `tableflow/templates/template_board8.py`、`template_board5.py` 与 `bootstrap.py`；从源码树外临时目录仅用已安装 wheel 包（无仓库 `data/`、无源码 `PYTHONPATH`、非仓库 cwd）执行空库 schema + 启动 uvicorn + `identity/init`，断言 `200 ready=true contract=board@8/protocol@5`、六表创建、开发 Key 创建首版成功、日志无 FileNotFoundError/Key/口令明文；同时保留 `test_fresh_bootstrap_127.py`、`test_contract_drift_062.py` 源码运行回归。
  - Dockerfile 静态一致性检查（`COPY backend/src`/`COPY data`/`PYTHONPATH` + 包内模板）并在本机 Docker daemon 可用时实际执行 `docker build` 与容器启动冒烟：健康检查、空项目 `identity/init` 六表、开发 Key 首版创建；实测结果记录在 `delivery-review.md`。
- 影响面：`backend/src/tableflow/bootstrap.py`、`backend/src/tableflow/templates/*`、`data/template_board5.py`、`data/template_board8.py`、`backend/tests/test_wheel_package_150.py`、`specs/150-wheel-template-resources/delivery-review.md`、`plan.md`、`tasks.md`；Dockerfile 无需改动（包模板随 `COPY backend/src` 进入镜像）。
- 验证方式：`backend/tests/test_wheel_package_150.py`、源码运行/契约漂移/全量/静态/前端回归、Docker 实测。

## 验证

- 单测范围：`backend/tests/test_wheel_package_150.py`、`backend/tests/test_fresh_bootstrap_127.py`、`backend/tests/test_contract_drift_062.py`
- 验证命令：`cd backend && .venv/bin/python -m pytest -q`；`docker build ...`；`docker run ...` 冒烟
- 结论：通过（后端全量 970 passed；Docker 构建/启动/空项目初始化/首版创建通过；wheel 产品交付支持范围仍保留待确认）

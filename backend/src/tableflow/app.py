"""FastAPI 应用：人侧只读接口 + Agent 写接口。

人侧只有 GET；Agent 写接口用 `X-API-Key` 识别调用者（013），
所有 Agent 写请求必须带有效 `X-API-Key`；`X-Agent-Id` 回退已清退。
`enforced` 时写接口必须带有效 key；可选 `X-Origin`（agent / human-request / seed）。
行写接口带 table_id：行 id 为业务编号，复合主键 (table_id, id)。
启动时做一次幂等补表补列（013：`api_keys` 与 `write_audit.key_id`）。
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import sys
import time
import uuid
from collections.abc import Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Body, Depends, FastAPI, Header, Query, Request
from fastapi.responses import JSONResponse, Response

from . import __version__
from . import (
    admin,
    auth,
    board_rules,
    calculation,
    carry_flow,
    confirmation,
    contract_binding,
    db,
    delivery_flow,
    identity,
    init_flow,
    journey_flow,
    lifecycle_flow,
    management_flow,
    overview,
    project_migration,
    progress,
    repository,
    spec_lifecycle,
    stage_evidence,
    successor_flow,
    template_upgrade,
    version_bug_flow,
    version_create,
    version_release,
    version_scope,
    version_test,
    work_flow,
    workspace,
    write_service,
)
from .config import db_path
from .schemas import ChangesOut, ProjectsOut, RowDetailOut, TableOut

logger = logging.getLogger("tableflow")
if not logger.handlers:
    _handler = logging.StreamHandler(sys.stderr)
    _handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    )
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def _migrate_schema() -> None:
    """启动时幂等补表补列（013：`api_keys`、`write_audit.key_id`）。

    库不存在时跳过，建库仍交给 seed/脚本；迁移失败只告警不阻断读侧。
    """
    path = db_path()
    if not path.exists():
        return
    conn = None
    try:
        conn = db.connect_write(path)
        db.init_schema(conn)
    except (sqlite3.Error, OSError) as exc:  # noqa: BLE001 - 迁移失败不能拖垮只读看板
        print(f"[tableflow] 启动迁移失败：{exc}", file=sys.stderr)
    finally:
        if conn is not None:
            conn.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    _migrate_schema()
    auth.auth_mode()  # 非法配置启动即失败
    path = db_path()
    conn = db.connect_write(path) if path.exists() else None
    try:
        if conn is not None and not auth.has_active_key(conn):
            print(
                "[tableflow] 警告：没有任何有效 API key，写接口将全部 401；"
                "先用 scripts/tf_keys.py issue 签发一把",
                file=sys.stderr,
            )
    finally:
        if conn is not None:
            conn.close()
    yield


app = FastAPI(title="TableFlow", version=__version__, lifespan=lifespan)


@app.middleware("http")
async def add_no_store(request: Request, call_next):
    # 090-30：每个请求带 request id 与耗时，排障时能按 rid 串起日志。
    request_id = request.headers.get("X-Request-Id") or uuid.uuid4().hex[:12]
    started = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - started) * 1000
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Request-Id"] = request_id
    logger.info(
        "%s %s -> %s %.1fms rid=%s",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
        request_id,
    )
    return response


@app.exception_handler(sqlite3.Error)
async def handle_db_error(request: Request, exc: sqlite3.Error):
    logger.exception("数据库错误：%s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=503, content={"result": "unknown", "error": "数据存储不可用"}
    )


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, exc: Exception):
    # 兜底：未预期异常返回统一信封，堆栈只进日志，不回显给调用方。
    logger.exception("未预期错误：%s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500, content={"result": "failed", "error": "服务内部错误"}
    )


def get_conn() -> Iterator[sqlite3.Connection]:
    """人侧读连接（只读）。"""
    try:
        conn = db.connect_readonly(db_path())
    except (sqlite3.Error, OSError, RuntimeError) as exc:
        raise _unavailable() from exc
    try:
        yield conn
    finally:
        conn.close()


def get_write_conn() -> Iterator[sqlite3.Connection]:
    """Agent 写连接。"""
    try:
        conn = db.connect_write(db_path())
    except (sqlite3.Error, OSError, RuntimeError) as exc:
        raise _unavailable() from exc
    try:
        yield conn
    finally:
        conn.close()


def origin_header(
    x_origin: str | None = Header(default=None, alias="X-Origin"),
) -> str:
    """发起来源：缺省 agent；人经 Agent 写时传 human-request。"""
    return x_origin or "agent"


def caller_headers(
    x_agent_id: str | None = Header(default=None, alias="X-Agent-Id"),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> tuple[str | None, str | None]:
    """调用者凭据原样收集：key 优先，缺 key 回退 X-Agent-Id（兼容期）。"""
    return x_agent_id, x_api_key


def _work_read(
    conn: sqlite3.Connection,
    identity: tuple[str | None, str | None],
    fn,
):
    """工作待办读取：按有效 API Key 解析认证身份，失败返回信封错误。"""
    try:
        caller = auth.resolve_caller(
            conn, api_key=identity[1], agent_id=identity[0], allow_legacy=False
        )
    except auth.AuthError as exc:
        return JSONResponse(status_code=401, content={"result": "failed", "error": str(exc)})
    try:
        return fn(caller)
    except write_service.WriteError as exc:
        return JSONResponse(
            status_code=getattr(exc, "status", 400),
            content={"result": "failed", "error": str(exc)},
        )


def _unavailable() -> Any:
    from fastapi import HTTPException

    return HTTPException(status_code=503, detail="数据存储不可用")


# ---------- 人侧只读 ----------

@app.get("/api/health")
def health(conn: sqlite3.Connection = Depends(get_conn)):
    conn.execute("SELECT 1").fetchone()
    if not auth.has_active_key(conn):
        return JSONResponse(
            status_code=503,
            content={
                "status": "degraded",
                "reason": "没有有效 API key，写接口已全部拒绝",
            },
        )
    return {
        "status": "ok",
        "version": __version__,
        "commit": os.environ.get("TABLEFLOW_BUILD_COMMIT", ""),
    }


@app.get("/api/projects", response_model=ProjectsOut)
def get_projects(conn: sqlite3.Connection = Depends(get_conn)):
    return ProjectsOut(projects=repository.list_projects(conn))


@app.get("/api/projects/{project_id}/tables")
def get_tables(project_id: str, conn: sqlite3.Connection = Depends(get_conn)):
    tables = repository.list_tables(conn, project_id)
    if tables is None:
        return JSONResponse(status_code=404, content={"detail": "项目不存在"})
    return {"tables": [table.model_dump() for table in tables]}


@app.get("/api/projects/{project_id}/overview")
def get_project_overview(project_id: str, conn: sqlite3.Connection = Depends(get_conn)):
    """项目级八项统计（069）：系统工程角色统计条的唯一数据来源。"""
    data = overview.project_overview(conn, project_id)
    if data is None:
        return JSONResponse(status_code=404, content={"detail": "项目不存在"})
    return data


@app.get("/api/projects/{project_id}/workspace")
def get_project_workspace(project_id: str, conn: sqlite3.Connection = Depends(get_conn)):
    """077 人侧工作台。一次读取中的交付、实际工作与验收事实取自同一快照。"""
    with conn:
        conn.execute("BEGIN")
        data = workspace.project_workspace(conn, project_id)
    if data is None:
        return JSONResponse(status_code=404, content={"detail": "项目不存在"})
    return data


@app.get("/api/projects/{project_id}/init")
def get_project_init(project_id: str, conn: sqlite3.Connection = Depends(get_conn)):
    """070 项目与版本初始化只读视图：名册、拓扑、隔离披露、演练与委派。"""
    data = init_flow.project_view(conn, project_id)
    if data is None:
        return JSONResponse(status_code=404, content={"detail": "项目不存在"})
    return data


@app.get("/api/projects/{project_id}/deliveries")
def get_project_deliveries(project_id: str, conn: sqlite3.Connection = Depends(get_conn)):
    """073 人侧只读交付摘要：封版清单摘要、制品摘要与唯一验收待办。"""
    data = delivery_flow.list_deliveries(conn, project_id)
    if data is None:
        return JSONResponse(status_code=404, content={"detail": "项目不存在"})
    return data


@app.get("/api/projects/{project_id}/work")
def get_project_work(project_id: str, conn: sqlite3.Connection = Depends(get_conn)):
    """071 人侧只读摘要：开放工作、责任主体、等待原因与配置缺口。"""
    data = work_flow.project_work_summary(conn, project_id)
    if data is None:
        return JSONResponse(status_code=404, content={"detail": "项目不存在"})
    return data


@app.get("/api/projects/{project_id}/overview/bucket/{bucket}")
def get_project_overview_bucket(
    project_id: str, bucket: str, conn: sqlite3.Connection = Depends(get_conn)
):
    """统计计数对应的明细行（069 修订）：弹窗按需读取，与计数同源。"""
    data = overview.bucket_rows(conn, project_id, bucket)
    if data is None:
        return JSONResponse(
            status_code=404, content={"detail": "项目不存在，或统计桶未知"}
        )
    return data


@app.get("/api/projects/{project_id}/delivery")
def get_spec_delivery(
    project_id: str,
    spec: str | None = None,
    dir: str | None = None,
    conn: sqlite3.Connection = Depends(get_conn),
):
    """规格的交付记录与当前生效修订（033）。按 ``spec`` 或 ``dir`` 二选一定位。"""
    from urllib.parse import unquote

    spec_id = spec or (board_rules.resolve_spec_by_dir(conn, project_id, unquote(dir)) if dir else None)
    if spec_id is None:
        return JSONResponse(
            status_code=404,
            content={"detail": "未指定 spec 或 dir，或该项目里找不到对应的规格"},
        )
    data = board_rules.spec_delivery(conn, project_id, spec_id)
    if data is None:
        return JSONResponse(
            status_code=404, content={"detail": "项目不存在或没有可识别的版本表"}
        )
    return data


@app.get("/api/projects/{project_id}/lifecycle")
def get_spec_lifecycle(
    project_id: str,
    spec: str,
    conn: sqlite3.Connection = Depends(get_conn),
):
    """独立需求的生命周期视图：终态、放弃留痕与拆分链（034）。"""
    data = spec_lifecycle.lifecycle_report(conn, project_id, spec)
    if data is None:
        return JSONResponse(
            status_code=404, content={"detail": "项目、规格或独立需求表不存在"}
        )
    return data


@app.get("/api/projects/{project_id}/stages")
def get_spec_stages(
    project_id: str,
    spec: str,
    conn: sqlite3.Connection = Depends(get_conn),
):
    """某份独立需求的八阶段视图：取值、证据、是否「无法证明」（038）。"""
    data = stage_evidence.project_stage_report(conn, project_id, spec)
    if data is None:
        return JSONResponse(
            status_code=404, content={"detail": "项目或规格不存在，或没有可识别的独立需求表"}
        )
    return data


@app.get("/api/tables/{table_id}/table", response_model=TableOut)
def get_table(
    table_id: str,
    limit: int | None = Query(default=None, ge=1, le=5000),
    offset: int = Query(default=0, ge=0),
    conn: sqlite3.Connection = Depends(get_conn),
):
    table = repository.get_table(conn, table_id, limit=limit, offset=offset)
    if table is None:
        return JSONResponse(status_code=404, content={"detail": "表格不存在"})
    return table


@app.get("/api/tables/{table_id}/rows/{row_id}", response_model=RowDetailOut)
def get_row(table_id: str, row_id: str, conn: sqlite3.Connection = Depends(get_conn)):
    detail = repository.get_row_detail(conn, table_id, row_id)
    if detail is None:
        return JSONResponse(status_code=404, content={"detail": "行不存在"})
    return detail


@app.get("/api/tables/{table_id}/rows/{row_id}/changes", response_model=ChangesOut)
def get_row_changes(
    table_id: str,
    row_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    conn: sqlite3.Connection = Depends(get_conn),
):
    changes = repository.list_changes(conn, table_id, row_id, limit)
    if changes is None:
        return JSONResponse(status_code=404, content={"detail": "行不存在"})
    return ChangesOut(changes=changes)


# ---------- Agent 写侧 ----------

def _reject(
    conn: sqlite3.Connection,
    *,
    identity: tuple[str | None, str | None],
    origin: str,
    action: str,
    target: str,
    body: dict[str, Any] | None,
    status: int,
    error: str,
) -> JSONResponse:
    """鉴权失败：写一条 failed 审计，不落业务数据。"""
    agent_id, _ = identity
    write_service.record_auth_failure(
        conn,
        agent_id=agent_id or "-",
        origin=origin,
        action=action,
        target=target,
        payload=write_service._payload_text(body),
        error=error,
    )
    return JSONResponse(status_code=status, content={"result": "failed", "error": error})


def _handle(
    conn: sqlite3.Connection,
    identity: tuple[str | None, str | None],
    origin: str,
    action: str,
    target: str,
    body: dict[str, Any] | None,
    operation,
    *,
    require_key: bool = False,
    record_epoch: bool = True,
) -> Any:
    try:
        caller = auth.resolve_caller(
            conn,
            api_key=identity[1],
            agent_id=identity[0],
            allow_legacy=False,
        )
    except auth.AuthError as exc:
        return _reject(
            conn, identity=identity, origin=origin, action=action, target=target,
            body=body, status=401, error=str(exc),
        )
    except write_service.WriteError as exc:
        return _reject(
            conn, identity=identity, origin=origin, action=action, target=target,
            body=body, status=400, error=str(exc),
        )
    def checked_operation():
        contract_binding.enforce_write(conn, caller, action, target, record=record_epoch)
        return operation(caller)

    try:
        result = write_service.run_write(
            conn,
            agent_id=caller.actor,
            key_id=caller.key_id,
            origin=origin,
            action=action,
            target=target,
            payload=write_service._payload_text(body),
            operation=checked_operation,
        )
    except write_service.WriteError as exc:
        status = 503 if exc.unknown else getattr(exc, "status", 400)
        kind = "unknown" if exc.unknown else "failed"
        content: dict[str, Any] = {"result": kind, "error": str(exc)}
        if getattr(exc, "code", None):
            content["error_code"] = exc.code
        return JSONResponse(status_code=status, content=content)
    if isinstance(result, dict):
        clean = {key: value for key, value in result.items() if not str(key).startswith("_")}
        return {"result": "success", **clean}
    return {"result": "success", "id": result}


@app.post("/api/agent/projects")
def agent_create_project(
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(conn, identity, origin, "project.create", "-", body,
                   lambda caller: write_service.create_project(conn, body))


@app.post("/api/agent/projects/{project_id}/versions")
def agent_create_version(
    project_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    """083：受管版本创建命令；版本只能经 tf-dev-plan 调用此命令创建。"""
    return _handle(
        conn, identity, origin, "version.create", project_id, body,
        lambda caller: version_create.create_version(
            conn, project_id, body, caller=caller, origin=origin
        ),
        require_key=True,
    )


@app.post("/api/agent/projects/{project_id}/versions/{version_id}/scope")
def agent_append_version_scope(
    project_id: str,
    version_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    """084：向已有版本追加需求/历史bug；有新增时同事务退回第一灯。"""
    return _handle(
        conn, identity, origin, "version.scope.append", f"{project_id}/{version_id}", body,
        lambda caller: version_scope.append_scope(
            conn, project_id, version_id, body, caller=caller, origin=origin
        ),
        require_key=True,
    )


@app.post("/api/agent/projects/{project_id}/versions/{version_id}/cleanup")
@app.post("/api/agent/projects/{project_id}/versions/{version_id}/cleanup/preview")
def agent_cleanup_version_requirements(
    project_id: str,
    version_id: str,
    request: Request,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    """036/139/154：受管范围去重清理（预览零写入、应用备份+审计，仅摘除后续重复挂载）。"""
    target = f"{project_id}/{version_id}"
    want_preview = isinstance(body, dict) and bool(
        body.get("preview") or body.get("dry_run") or body.get("dryRun")
        or str(body.get("mode") or "").lower() == "preview"
        or str(body.get("action") or "").lower() == "preview"
        or request.url.path.endswith("/cleanup/preview")
    )
    if want_preview:
        try:
            caller = auth.resolve_caller(
                conn, api_key=identity[1], agent_id=identity[0], allow_legacy=False
            )
            contract_binding.enforce_write(
                conn, caller, "version.scope.cleanup", target, record=False
            )
            preview = lifecycle_flow.cleanup_preview_context(
                conn, project_id, version_id, body, caller=caller
            )
            return {"result": "success", **preview, "mode": "preview"}
        except auth.AuthError as exc:
            return JSONResponse(status_code=401, content={"result": "failed", "error": str(exc)})
        except write_service.WriteError as exc:
            return JSONResponse(
                status_code=getattr(exc, "status", 400),
                content={"result": "failed", "error": str(exc)},
            )
    # 154：已无重复挂载的幂等应用短路：零业务写入、零审计噪声；
    # 合法应用把保留版本/对象清单加入写审计请求载荷，便于追溯。
    audit_body = body
    if isinstance(body, dict) and not body.get("targets") and not body.get("versions"):
        try:
            preview_caller = auth.resolve_caller(
                conn, api_key=identity[1], agent_id=identity[0], allow_legacy=False
            )
            contract_binding.enforce_write(
                conn, preview_caller, "version.scope.cleanup", target, record=False
            )
            noop = lifecycle_flow.cleanup_preview_noop(
                conn, project_id, version_id, body
            )
            if noop is not None:
                return {"result": "success", **noop}
            preview = lifecycle_flow.cleanup_preview_context(
                conn, project_id, version_id, body, caller=preview_caller
            )
            if preview.get("ok"):
                audit_body = dict(body)
                audit_body.setdefault("keep_version", preview.get("keep_version"))
                audit_body.setdefault("objects", preview.get("objects") or [])
                audit_body["target_version"] = version_id
        except Exception:  # noqa: BLE001 - 交由标准写路径给出鉴权/业务失败审计
            pass
    return _handle(
        conn, identity, origin, "version.scope.cleanup", target, audit_body,
        lambda caller: lifecycle_flow.cleanup_requirements(
            conn, project_id, version_id, audit_body, caller=caller, origin=origin
        ),
        require_key=True,
    )


@app.post("/api/agent/projects/{project_id}/cleanup")
@app.post("/api/agent/projects/{project_id}/cleanup/preview")
def agent_cleanup_project_requirements(
    project_id: str,
    request: Request,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    """154：项目级批量 cleanup（显式多目标；任一目标非法整批零写入）。"""
    target = f"{project_id}/cleanup"
    want_preview = isinstance(body, dict) and bool(
        body.get("preview") or body.get("dry_run") or body.get("dryRun")
        or str(body.get("mode") or "").lower() == "preview"
        or str(body.get("action") or "").lower() == "preview"
        or request.url.path.endswith("/cleanup/preview")
    )
    if want_preview:
        try:
            caller = auth.resolve_caller(
                conn, api_key=identity[1], agent_id=identity[0], allow_legacy=False
            )
            contract_binding.enforce_write(
                conn, caller, "version.scope.cleanup", target, record=False
            )
            preview = lifecycle_flow.cleanup_batch_requirements(
                conn, project_id, body, caller=caller, origin=origin, preview=True
            )
            return {"result": "success", **preview, "mode": "preview"}
        except auth.AuthError as exc:
            return JSONResponse(status_code=401, content={"result": "failed", "error": str(exc)})
        except write_service.WriteError as exc:
            return JSONResponse(
                status_code=getattr(exc, "status", 400),
                content={"result": "failed", "error": str(exc)},
            )
    return _handle(
        conn, identity, origin, "version.scope.cleanup", target, body,
        lambda caller: lifecycle_flow.cleanup_batch_requirements(
            conn, project_id, body, caller=caller, origin=origin
        ),
        require_key=True,
    )


@app.post("/api/agent/projects/{project_id}/versions/{version_id}/manifest/adjust")
@app.post("/api/agent/projects/{project_id}/versions/{version_id}/case-manifest/adjust")
def agent_adjust_case_manifest(
    project_id: str,
    version_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    """146：授权清单调整受管命令（独立权限/预期修订/原因/审计/历史）。"""
    return _handle(
        conn, identity, origin, "version.manifest.adjust", f"{project_id}/{version_id}", body,
        lambda caller: lifecycle_flow.adjust_case_manifest(
            conn, project_id, version_id, body, caller=caller, origin=origin
        ),
        require_key=True,
    )


@app.post("/api/agent/projects/{project_id}/versions/{version_id}/test-agent")
def agent_select_test_agent(
    project_id: str,
    version_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    """090：测试Agent选择版本，建立唯一测试责任；不写节点/不封版。"""
    return _handle(
        conn, identity, origin, "version.test_agent.select", f"{project_id}/{version_id}", body,
        lambda caller: version_test.select_test_agent(
            conn, project_id, version_id, body, caller=caller, origin=origin
        ),
        require_key=True,
    )


@app.post("/api/agent/projects/{project_id}/versions/{version_id}/test-runs")
def agent_materialize_test_runs(
    project_id: str,
    version_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    """090：测试阶段从闭合用例清单生成run行并追加版本.测试用例；幂等、不封版。"""
    return _handle(
        conn, identity, origin, "version.test_runs.materialize", f"{project_id}/{version_id}", body,
        lambda caller: version_test.materialize_test_runs(
            conn, project_id, version_id, body, caller=caller, origin=origin
        ),
        require_key=True,
    )


@app.get("/api/agent/v3/projects/{project_id}/capabilities")
def agent_capabilities(
    project_id: str,
    credential: tuple[str | None, str | None] = Depends(caller_headers),
    x_preview_read_only: str | None = Header(default=None, alias="X-Preview-ReadOnly"),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    """协议入口：返回当前项目契约及其允许的受管动作，不把未知契约当旧版。"""
    try:
        caller = auth.resolve_caller(
            conn, api_key=credential[1], agent_id=credential[0], allow_legacy=False
        )
    except auth.AuthError as exc:
        return JSONResponse(
            status_code=401,
            content={"result": "failed", "error": str(exc), "error_code": "auth_required"},
        )
    except write_service.WriteError as exc:
        return JSONResponse(
            status_code=401,
            content={"result": "failed", "error": str(exc), "error_code": "auth_required"},
        )
    if caller.project_id and caller.project_id != project_id:
        return JSONResponse(
            status_code=403,
            content={
                "result": "failed",
                "error": f"该凭据属于项目 {caller.project_id}，不能用于项目 {project_id}",
                "error_code": "forbidden",
            },
        )
    if conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
        return JSONResponse(
            status_code=404,
            content={"result": "failed", "error": f"项目不存在：{project_id}", "error_code": "not_found"},
        )
    cap_data = contract_binding.capabilities(conn, project_id)
    if (
        contract_binding.binding(conn, project_id)["contract"] == contract_binding.IDENTITY_CONTRACT
        and caller.key_id
    ):
        agent_row = conn.execute(
            "SELECT role, id FROM project_agents WHERE project_id = ? AND id = ? AND status = 'active'",
            (project_id, caller.subject_id or ""),
        ).fetchone()
        if agent_row is not None:
            cap_data["caller_role"] = agent_row["role"]
            cap_data["caller_agent_id"] = agent_row["id"]
        if str(x_preview_read_only or "").strip().lower() not in ("1", "true", "yes"):
            identity.record_successful_call(
                conn, key_id=caller.key_id, action="capabilities", target=project_id
            )
            conn.commit()
    return {
        "result": "success",
        "data": cap_data,
    }


@app.post("/api/agent/projects/{project_id}/init/project")
def agent_init_project(  # P34/P37：项目配置写入仅管理口令/管理会话，Agent API Key一律拒绝并留脱敏失败审计
    project_id: str,
    body: dict[str, Any] = Body(default={}),
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    def _reject_with_audit(status: int, error: str, code: str | None = None):
        try:
            write_service.record_auth_failure(
                conn, agent_id="-", origin=origin, action="init.project.save",
                target=project_id, payload=None, error=error,
            )
        except Exception:  # noqa: BLE001
            try:
                conn.rollback()
            except Exception:  # noqa: BLE001
                pass
        content: dict[str, Any] = {"result": "failed", "error": error}
        if code:
            content["error_code"] = code
        return JSONResponse(status_code=status, content=content)

    try:
        admin.verify_admin(x_admin_token)
    except admin.AdminDisabled as exc:
        return _reject_with_audit(503, str(exc))
    except admin.AdminError as exc:
        if x_api_key:
            return _reject_with_audit(
                403,
                "项目配置写入仅接受管理口令/管理会话；Agent API Key 无权修改项目名册",
                "forbidden",
            )
        return _reject_with_audit(401, str(exc))
    caller = management_flow._admin_caller(project_id)

    def _save():
        contract_binding.assert_not_frozen(conn, project_id)
        saved = init_flow.save_project_init(conn, project_id, body, caller=caller)
        contract_binding.record_write(conn, project_id)
        return saved

    try:
        result = write_service.run_write(
            conn,
            agent_id=caller.actor,
            key_id=None,
            origin=origin,
            action="init.project.save",
            target=project_id,
            payload=write_service._payload_text(body),
            operation=_save,
        )
    except write_service.WriteError as exc:
        return _admin_write_failure(exc)
    return {"result": "success", **result}


@app.post("/api/agent/projects/{project_id}/init/connectivity")
def agent_init_connectivity(
    project_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(
        conn, identity, origin, "init.connectivity", project_id, body,
        lambda caller: init_flow.record_connectivity_check(
            conn, project_id, body, caller=caller
        ),
    )


# ---------- 071 工作收件（认证 HTTP；与 tf-work 同源） ----------

@app.get("/api/agent/v3/projects/{project_id}/work/next")
def agent_work_next(
    project_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    conn: sqlite3.Connection = Depends(get_conn),
):
    return _work_read(
        conn, identity,
        lambda caller: work_flow.next_view(conn, project_id, caller, limit=limit),
    )


@app.get("/api/agent/v3/projects/{project_id}/work/operations/{operation_id}")
def agent_work_operation(
    project_id: str,
    operation_id: str,
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    conn: sqlite3.Connection = Depends(get_conn),
):
    return _work_read(
        conn, identity,
        lambda caller: work_flow.get_operation(conn, project_id, operation_id, caller),
    )


@app.get("/api/agent/v3/projects/{project_id}/work/{work_id}")
def agent_work_show(
    project_id: str,
    work_id: str,
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    conn: sqlite3.Connection = Depends(get_conn),
):
    return _work_read(
        conn, identity,
        lambda caller: work_flow.show_work(conn, project_id, work_id, caller),
    )


@app.post("/api/agent/v3/projects/{project_id}/work")
def agent_work_create(
    project_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(
        conn, identity, origin, "work.create", project_id, body,
        lambda caller: work_flow.create_work(conn, project_id, body, caller=caller),
    )


def _work_write_route(action: str, handler):
    """工作写动作共用路由实现：认证、审计、三态由 _handle 统一承担。"""
    def route(
        project_id: str,
        work_id: str,
        body: dict[str, Any] = Body(default={}),
        identity: tuple[str | None, str | None] = Depends(caller_headers),
        origin: str = Depends(origin_header),
        conn: sqlite3.Connection = Depends(get_write_conn),
    ):
        return _handle(
            conn, identity, origin, f"work.{action}", f"{project_id}/{work_id}", body,
            lambda caller: handler(conn, project_id, work_id, body, caller=caller),
        )
    return route


agent_work_claim = _work_write_route("claim", work_flow.claim_work)
app.add_api_route(
    "/api/agent/v3/projects/{project_id}/work/{work_id}/claim",
    agent_work_claim, methods=["POST"],
)
agent_work_renew = _work_write_route("renew", work_flow.renew_work)
app.add_api_route(
    "/api/agent/v3/projects/{project_id}/work/{work_id}/renew",
    agent_work_renew, methods=["POST"],
)
agent_work_unclaim = _work_write_route("unclaim", work_flow.unclaim_work)
app.add_api_route(
    "/api/agent/v3/projects/{project_id}/work/{work_id}/unclaim",
    agent_work_unclaim, methods=["POST"],
)
agent_work_checkpoint = _work_write_route("checkpoint", work_flow.checkpoint_work)
app.add_api_route(
    "/api/agent/v3/projects/{project_id}/work/{work_id}/checkpoint",
    agent_work_checkpoint, methods=["POST"],
)
agent_work_ask = _work_write_route("ask", work_flow.ask_work)
app.add_api_route(
    "/api/agent/v3/projects/{project_id}/work/{work_id}/ask",
    agent_work_ask, methods=["POST"],
)
agent_work_reply = _work_write_route("reply", work_flow.reply_work)
app.add_api_route(
    "/api/agent/v3/projects/{project_id}/work/{work_id}/reply",
    agent_work_reply, methods=["POST"],
)
agent_work_complete = _work_write_route("complete", work_flow.complete_work)
app.add_api_route(
    "/api/agent/v3/projects/{project_id}/work/{work_id}/complete",
    agent_work_complete, methods=["POST"],
)
agent_work_late_evidence = _work_write_route("late-evidence", work_flow.late_evidence)
app.add_api_route(
    "/api/agent/v3/projects/{project_id}/work/{work_id}/late-evidence",
    agent_work_late_evidence, methods=["POST"],
)


@app.delete("/api/agent/projects/{project_id}")
def agent_delete_project(
    project_id: str,
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(conn, identity, origin, "project.delete", project_id, None,
                   lambda caller: write_service.delete_project(conn, project_id))


@app.post("/api/agent/projects/{project_id}/tables")
def agent_create_table(
    project_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(conn, identity, origin, "table.create", project_id, body,
                   lambda caller: write_service.create_table(conn, project_id, body))


@app.patch("/api/agent/tables/{table_id}")
def agent_update_table(
    table_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(conn, identity, origin, "table.update", table_id, body,
                   lambda caller: write_service.update_table(conn, table_id, body))


@app.delete("/api/agent/tables/{table_id}")
def agent_delete_table(
    table_id: str,
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(conn, identity, origin, "table.delete", table_id, None,
                   lambda caller: write_service.delete_table(conn, table_id))


@app.post("/api/agent/tables/{table_id}/fields")
def agent_create_field(
    table_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(conn, identity, origin, "field.create", table_id, body,
                   lambda caller: write_service.create_field(
                       conn, table_id, body, actor=caller.actor, origin=origin
                   ))


@app.patch("/api/agent/fields/{field_id}")
def agent_update_field(
    field_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(conn, identity, origin, "field.update", field_id, body,
                   lambda caller: write_service.update_field(
                       conn, field_id, body, actor=caller.actor, origin=origin
                   ))


@app.delete("/api/agent/fields/{field_id}")
def agent_delete_field(
    field_id: str,
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(conn, identity, origin, "field.delete", field_id, None,
                   lambda caller: write_service.delete_field(
                       conn, field_id, actor=caller.actor, origin=origin
                   ))


@app.post("/api/agent/tables/{table_id}/recompute")
def agent_recompute_table(
    table_id: str,
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(
        conn,
        identity,
        origin,
        "table.recompute",
        table_id,
        None,
        lambda caller: calculation.recompute_table_and_dependents(
            conn, table_id, actor=caller.actor, origin=origin
        ),
    )


@app.post("/api/agent/tables/{table_id}/rows/{row_id}")
def agent_create_row(
    table_id: str,
    row_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(conn, identity, origin, "row.create", f"{table_id}/{row_id}", body,
                   lambda caller: write_service.create_row(
                       conn, table_id, row_id, body, actor=caller.actor, origin=origin,
                       autofill_owner_by=(caller.actor if caller.auth_mode == "key" else None),
                       key_id=caller.key_id, subject=caller.subject_id or caller.actor,
                       caller_project_id=caller.project_id,
                   ))


@app.post("/api/agent/projects/{project_id}/versions/{version_id}/release/preflight")
def agent_preflight_release_version(
    project_id: str,
    version_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    """R02：只读发布预检；tf-release 在外部标签/GitHub Release 前调用。"""
    return _handle(
        conn, identity, origin, "version.release.preflight", f"{project_id}/{version_id}", body,
        lambda caller: version_release.preflight_version_release(
            conn, project_id, version_id, body, caller=caller, origin=origin
        ),
        require_key=True,
    )


@app.post("/api/agent/projects/{project_id}/versions/{version_id}/release")
def agent_release_version(
    project_id: str,
    version_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    """095：版本发布领域命令（写released/发布时间；board@6通用行写禁用released）。"""
    return _handle(
        conn, identity, origin, "version.release", f"{project_id}/{version_id}", body,
        lambda caller: version_release.release_version(
            conn, project_id, version_id, body, caller=caller, origin=origin
        ),
        require_key=True,
    )


@app.post("/api/agent/projects/{project_id}/versions/{version_id}/bug-found")
def agent_bug_found_version_effect(
    project_id: str,
    version_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    """094/DEP-25-BR：发现版本本版发现非空时⑥failed、发布状态dropped并留关闭理由/时间。"""
    return _handle(
        conn, identity, origin, "version.bug_found.effect", f"{project_id}/{version_id}", body,
        lambda caller: version_bug_flow.bug_found_effect(
            conn, project_id, version_id, body, caller=caller, origin=origin
        ),
        require_key=True,
    )


@app.post("/api/agent/projects/{project_id}/versions/{version_id}/unlink")
def agent_unlink_version_requirement(
    project_id: str,
    version_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    """093：从版本独立需求管理摘除需求并退回第2灯（原子）。"""
    return _handle(
        conn, identity, origin, "version.spec.unlink", f"{project_id}/{version_id}", body,
        lambda caller: lifecycle_flow.unlink_requirement(
            conn, project_id, version_id, body, caller=caller, origin=origin
        ),
        require_key=True,
    )


@app.post("/api/agent/tables/{table_id}/rows/{row_id}/drop")
def agent_drop_spec_row(
    table_id: str,
    row_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(conn, identity, origin, "row.drop", f"{table_id}/{row_id}", body,
                   lambda caller: write_service.drop_spec_row(
                       conn, table_id, row_id, body, actor=caller.actor, origin=origin,
                       key_id=caller.key_id, subject=caller.subject_id or caller.actor,
                       caller_project_id=caller.project_id,
                   ))


@app.post("/api/agent/tables/{table_id}/rows/{row_id}/split")
def agent_split_spec_row(
    table_id: str,
    row_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(conn, identity, origin, "row.split", f"{table_id}/{row_id}", body,
                   lambda caller: write_service.split_spec_row(
                       conn, table_id, row_id, body, actor=caller.actor, origin=origin,
                       key_id=caller.key_id, subject=caller.subject_id or caller.actor,
                       caller_project_id=caller.project_id,
                   ))


@app.patch("/api/agent/tables/{table_id}/rows/{row_id}")
def agent_update_row(
    table_id: str,
    row_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    # 146：普通追加对当前清单无实际新增（重复/重放）→ 幂等成功且零业务写入/审计/代次。
    if isinstance(body, dict):
        try:
            preview_caller = auth.resolve_caller(
                conn, api_key=identity[1], agent_id=identity[0], allow_legacy=False
            )
        except Exception:
            preview_caller = None
        if preview_caller is not None and write_service.is_manifest_noop(
            conn, table_id, row_id, body, preview_caller
        ):
            return {"result": "success", "id": row_id}
    return _handle(conn, identity, origin, "row.update", f"{table_id}/{row_id}", body,
                   lambda caller: write_service.update_row(
                       conn, table_id, row_id, body, actor=caller.actor, origin=origin,
                       key_id=caller.key_id, subject=caller.subject_id or caller.actor,
                       caller_project_id=caller.project_id,
                   ))


@app.post("/api/agent/tables/batch")
def agent_batch_rows(
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    """登记类批写：同一事务写多行，任一项失败整批零写入。"""
    operations = body.get("operations") if isinstance(body, dict) else None
    target = "batch"
    if isinstance(operations, list) and operations and isinstance(operations[0], dict):
        first_table = operations[0].get("table_id")
        if isinstance(first_table, str) and first_table:
            # 让契约绑定/项目归属检查按第一张业务表所属项目执行。
            target = f"{first_table}/batch"
    # 157-AR：已成功确认单的只读幂等重放，不重复写业务行、不递增写代次。
    if (
        isinstance(body, dict)
        and isinstance(body.get("confirmation"), dict)
        and isinstance(operations, list)
    ):
        try:
            preview_caller = auth.resolve_caller(
                conn, api_key=identity[1], agent_id=identity[0], allow_legacy=False
            )
            contract_binding.enforce_write(
                conn, preview_caller, "row.batch", target, record=False
            )
        except Exception:
            preview_caller = None
        if preview_caller is not None:
            replay = confirmation.confirmation_replay(
                conn, body, actor=preview_caller.actor, operations=operations
            )
            if replay is not None:
                return {"result": "success", **replay}
    if (
        isinstance(operations, list)
        and operations
        and all(
            isinstance(op, dict)
            and set(op) <= {"op", "table_id", "row_id", "values"}
            and op.get("op") == "update"
            and isinstance(op.get("table_id"), str)
            and isinstance(op.get("row_id"), str)
            and isinstance(op.get("values"), dict)
            for op in operations
        )
    ):
        try:
            preview_caller = auth.resolve_caller(
                conn, api_key=identity[1], agent_id=identity[0], allow_legacy=False
            )
        except Exception:
            preview_caller = None
        if preview_caller is not None and all(
            write_service.is_manifest_noop(
                conn, op["table_id"], op["row_id"], {"values": op["values"]},
                preview_caller,
            )
            for op in operations
        ):
            return {
                "result": "success",
                "operations": [
                    {
                        "op": "update", "table_id": op["table_id"],
                        "row_id": op["row_id"], "state": "success",
                    }
                    for op in operations
                ],
            }
    return _handle(
        conn, identity, origin, "row.batch", target, body,
        record_epoch=False,
        operation=lambda caller: write_service.apply_row_batch(
            conn,
            body,
            actor=caller.actor,
            origin=origin,
            key_id=caller.key_id,
            subject=caller.subject_id or caller.actor,
            caller_project_id=caller.project_id,
            autofill_owner_by=(caller.actor if caller.auth_mode == "key" else None),
        ),
    )


@app.delete("/api/agent/tables/{table_id}/rows/{row_id}")
def agent_delete_row(
    table_id: str,
    row_id: str,
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(conn, identity, origin, "row.delete", f"{table_id}/{row_id}", None,
                   lambda caller: write_service.delete_row(
                       conn, table_id, row_id, actor=caller.actor, origin=origin
                   ))


# ---------- 设置页管理（045）：口令 + API key ----------


def admin_header(
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> str | None:
    """管理口令走请求头，口令本身不进 URL、不进日志。"""
    return x_admin_token


def _admin_reject(exc: Exception) -> JSONResponse:
    """口令未配置 → 503（fail-closed）；口令错误 → 401；都不写业务数据。"""
    status = 503 if isinstance(exc, admin.AdminDisabled) else 401
    return JSONResponse(status_code=status, content={"result": "failed", "error": str(exc)})


def _admin_write_failure(exc: Exception) -> JSONResponse:
    """管理写失败沿用业务错误的状态与稳定错误码，不把冻结冲突压成 400。"""
    unknown = bool(getattr(exc, "unknown", False))
    status = 503 if unknown else getattr(exc, "status", 400)
    content: dict[str, Any] = {
        "result": "unknown" if unknown else "failed",
        "error": str(exc),
    }
    code = getattr(exc, "code", None)
    if code:
        content["error_code"] = code
    return JSONResponse(status_code=status, content=content)


@app.post("/api/admin/unlock")
def admin_unlock(token: str | None = Depends(admin_header)):
    try:
        admin.verify_admin(token)
    except (admin.AdminDisabled, admin.AdminError) as exc:
        return _admin_reject(exc)
    return {"result": "success", "enabled": True}


@app.get("/api/admin/keys")
def admin_list_keys(
    token: str | None = Depends(admin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    try:
        admin.verify_admin(token)
    except (admin.AdminDisabled, admin.AdminError) as exc:
        return _admin_reject(exc)
    return {"result": "success", "keys": auth.list_keys(conn)}


@app.get("/api/admin/projects/{project_id}/keys")
def admin_list_project_keys(
    project_id: str,
    token: str | None = Depends(admin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    try:
        admin.verify_admin(token)
    except (admin.AdminDisabled, admin.AdminError) as exc:
        return _admin_reject(exc)
    if conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
        return JSONResponse(status_code=404, content={"result": "failed", "error": "项目不存在"})
    return {"result": "success", "keys": auth.list_keys(conn, project_id=project_id)}


@app.get("/api/admin/projects/{project_id}/keys/{key_id}/secret")
def admin_reveal_project_key(
    project_id: str,
    key_id: str,
    token: str | None = Depends(admin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    try:
        admin.verify_admin(token)
    except (admin.AdminDisabled, admin.AdminError) as exc:
        return _admin_reject(exc)
    try:
        secret = auth.reveal_key(
            conn, key_id, token or "", project_id=project_id
        )
    except write_service.WriteError as exc:
        conn.execute(
            "INSERT INTO write_audit"
            " (agent_id, key_id, origin, action, target, payload, result, error, created_at)"
            " VALUES ('admin', NULL, 'human-request', 'key.reveal', ?, ?, 'failed', ?, ?)",
            (
                key_id,
                json.dumps({"project_id": project_id, "key_id": key_id}, ensure_ascii=False),
                str(exc)[:400],
                auth._now(),
            ),
        )
        conn.commit()
        return JSONResponse(
            status_code=404 if "不存在" in str(exc) or "不属于" in str(exc) else 400,
            content={"result": "failed", "error": str(exc)},
        )
    conn.execute(
        "INSERT INTO write_audit"
        " (agent_id, key_id, origin, action, target, payload, result, error, created_at)"
        " VALUES ('admin', NULL, 'human-request', 'key.reveal', ?, ?, 'success', NULL, ?)",
        (
            key_id,
            json.dumps({"project_id": project_id, "key_id": key_id}, ensure_ascii=False),
            auth._now(),
        ),
    )
    conn.commit()
    return {"result": "success", "secret": secret}


@app.post("/api/admin/keys")
def admin_issue_key(
    token: str | None = Depends(admin_header),
):
    """078 起取消通用 label/note 签发；Key 只在创建 Agent 时签发。"""
    try:
        admin.verify_admin(token)
    except (admin.AdminDisabled, admin.AdminError) as exc:
        return _admin_reject(exc)
    return JSONResponse(
        status_code=410,
        content={
            "result": "failed",
            "error": "独立签发已取消：请在项目拓扑管理中创建 Agent，Key 随 Agent 创建时签发",
        },
    )


@app.post("/api/admin/keys/{key_id}/revoke")
def admin_revoke_key(
    key_id: str,
    token: str | None = Depends(admin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    try:
        admin.verify_admin(token)
    except (admin.AdminDisabled, admin.AdminError) as exc:
        return _admin_reject(exc)
    try:
        record = auth.revoke_key(
            conn, key_id, by="admin", origin="human-request"
        )
    except write_service.WriteError as exc:
        management_flow.record_key_revoke_failure(conn, key_id, str(exc))
        return _admin_write_failure(exc)
    return {"result": "success", "key": record}


@app.post("/api/admin/projects/{project_id}/keys/{key_id}/revoke")
def admin_revoke_project_key(
    project_id: str,
    key_id: str,
    token: str | None = Depends(admin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    try:
        admin.verify_admin(token)
    except (admin.AdminDisabled, admin.AdminError) as exc:
        return _admin_reject(exc)
    try:
        contract_binding.assert_not_frozen(conn, project_id)
        record = auth.revoke_key(
            conn, key_id, by="admin", origin="human-request", project_id=project_id
        )
    except write_service.WriteError as exc:
        management_flow.record_key_revoke_failure(conn, key_id, str(exc))
        return _admin_write_failure(exc)
    return {"result": "success", "key": record}


@app.delete("/api/admin/projects/{project_id}/agents/{agent_id}")
def admin_delete_agent(
    project_id: str,
    agent_id: str,
    token: str | None = Depends(admin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    try:
        admin.verify_admin(token)
    except (admin.AdminDisabled, admin.AdminError) as exc:
        return _admin_reject(exc)
    try:
        result = management_flow.delete_agent(conn, project_id, agent_id)
    except write_service.WriteError as exc:
        return _admin_write_failure(exc)
    return {"result": "success", **result}


@app.post("/api/admin/projects/{project_id}/devices")
def admin_create_device(
    project_id: str,
    token: str | None = Depends(admin_header),
    body: dict[str, Any] = Body(default={}),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    try:
        admin.verify_admin(token)
    except (admin.AdminDisabled, admin.AdminError) as exc:
        return _admin_reject(exc)
    try:
        result = management_flow.create_device(conn, project_id, body)
    except write_service.WriteError as exc:
        return _admin_write_failure(exc)
    return {"result": "success", **result}


@app.post("/api/admin/projects/{project_id}/agents")
def admin_create_agent(
    project_id: str,
    token: str | None = Depends(admin_header),
    body: dict[str, Any] = Body(default={}),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    try:
        admin.verify_admin(token)
    except (admin.AdminDisabled, admin.AdminError) as exc:
        return _admin_reject(exc)
    try:
        result = management_flow.create_agent(conn, project_id, body)
    except write_service.WriteError as exc:
        return _admin_write_failure(exc)
    return {"result": "success", **result}


# ---------- 073 一次封版与交付凭证（认证 HTTP） ----------

@app.post("/api/agent/v3/projects/{project_id}/deliveries/prepare")
def agent_delivery_prepare(
    project_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(
        conn, identity, origin, "delivery.prepare", project_id, body,
        lambda caller: delivery_flow.prepare_delivery(
            conn, project_id, body, caller=caller
        ),
    )


@app.post("/api/agent/v3/projects/{project_id}/deliveries/preflight")
def agent_delivery_preflight(
    project_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(
        conn, identity, origin, "delivery.preflight", project_id, body,
        lambda caller: delivery_flow.preflight_delivery(
            conn, project_id, body, caller=caller
        ),
    )


@app.post("/api/agent/v3/projects/{project_id}/deliveries")
def agent_delivery_seal(
    project_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(
        conn, identity, origin, "delivery.seal", project_id, body,
        lambda caller: delivery_flow.seal_delivery(
            conn, project_id, body, caller=caller, origin=origin
        ),
    )


@app.get("/api/agent/v3/projects/{project_id}/deliveries/by-version/{version_id}")
def agent_delivery_by_version(
    project_id: str,
    version_id: str,
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    conn: sqlite3.Connection = Depends(get_conn),
):
    return _work_read(
        conn, identity,
        lambda caller: delivery_flow.get_delivery_by_version(
            conn, project_id, version_id, caller
        ),
    )


@app.get("/api/agent/v3/projects/{project_id}/deliveries/{delivery_id}")
def agent_delivery_show(
    project_id: str,
    delivery_id: str,
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    conn: sqlite3.Connection = Depends(get_conn),
):
    return _work_read(
        conn, identity,
        lambda caller: delivery_flow.get_delivery(conn, project_id, delivery_id, caller),
    )


@app.get("/api/agent/v3/projects/{project_id}/deliveries/{delivery_id}/artifact")
def agent_delivery_artifact(
    project_id: str,
    delivery_id: str,
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    conn: sqlite3.Connection = Depends(get_conn),
):
    try:
        caller = auth.resolve_caller(
            conn, api_key=identity[1], agent_id=identity[0], allow_legacy=False
        )
    except auth.AuthError as exc:
        return JSONResponse(status_code=401, content={"result": "failed", "error": str(exc)})
    try:
        result = delivery_flow.read_artifact(conn, project_id, delivery_id, caller)
    except write_service.WriteError as exc:
        return JSONResponse(
            status_code=getattr(exc, "status", 400),
            content={"result": "failed", "error": str(exc)},
        )
    filename = str(result["filename"]).replace('"', "")
    return Response(
        content=result["content"],
        media_type="application/octet-stream",
        headers={
            "X-Artifact-Digest": result["digest"],
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )


@app.post("/api/agent/v3/projects/{project_id}/deliveries/{delivery_id}/events")
def agent_delivery_event(
    project_id: str,
    delivery_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(
        conn, identity, origin, "delivery.event", f"{project_id}/{delivery_id}", body,
        lambda caller: delivery_flow.append_event(
            conn, project_id, delivery_id, body, caller=caller
        ),
    )


@app.post("/api/agent/v3/projects/{project_id}/deliveries/{delivery_id}/release")
def agent_delivery_release(
    project_id: str,
    delivery_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(
        conn, identity, origin, "delivery.release", f"{project_id}/{delivery_id}", body,
        lambda caller: delivery_flow.release_delivery(
            conn, project_id, delivery_id, body, caller=caller, origin=origin
        ),
    )

# ---------- 075 用户实测尝试、阻塞与缺陷否决（认证 HTTP） ----------

@app.get("/api/agent/v3/projects/{project_id}/deliveries/{delivery_id}/target")
def agent_delivery_target(
    project_id: str,
    delivery_id: str,
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    conn: sqlite3.Connection = Depends(get_conn),
):
    return _work_read(
        conn, identity,
        lambda caller: journey_flow.get_target(conn, project_id, delivery_id, caller),
    )


@app.get("/api/agent/v3/projects/{project_id}/deliveries/{delivery_id}/checklist")
def agent_delivery_checklist(
    project_id: str,
    delivery_id: str,
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    conn: sqlite3.Connection = Depends(get_conn),
):
    return _work_read(
        conn, identity,
        lambda caller: journey_flow.get_checklist(conn, project_id, delivery_id, caller),
    )


@app.get("/api/agent/v3/projects/{project_id}/deliveries/{delivery_id}/journey")
def agent_delivery_journey(
    project_id: str,
    delivery_id: str,
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    conn: sqlite3.Connection = Depends(get_conn),
):
    return _work_read(
        conn, identity,
        lambda caller: journey_flow.get_journey(conn, project_id, delivery_id, caller),
    )


@app.post("/api/agent/v3/projects/{project_id}/deliveries/{delivery_id}/attempts")
def agent_delivery_attempt(
    project_id: str,
    delivery_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(
        conn, identity, origin, "journey.attempt", f"{project_id}/{delivery_id}", body,
        lambda caller: journey_flow.record_attempt(
            conn, project_id, delivery_id, body, caller=caller, origin=origin
        ),
    )


@app.post("/api/agent/v3/projects/{project_id}/deliveries/{delivery_id}/blocks")
def agent_delivery_block(
    project_id: str,
    delivery_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(
        conn, identity, origin, "journey.block", f"{project_id}/{delivery_id}", body,
        lambda caller: journey_flow.report_block(
            conn, project_id, delivery_id, body, caller=caller, origin=origin
        ),
    )


@app.post("/api/agent/v3/projects/{project_id}/deliveries/{delivery_id}/blocks/{block_id}/resolve")
def agent_delivery_block_resolve(
    project_id: str,
    delivery_id: str,
    block_id: int,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(
        conn, identity, origin, "journey.resolve", f"{project_id}/{delivery_id}/{block_id}",
        body,
        lambda caller: journey_flow.resolve_block(
            conn, project_id, delivery_id, block_id, body, caller=caller
        ),
    )


# ---------- 076 后继承接、继承范围与部署/回执（认证 HTTP） ----------

@app.get("/api/agent/v3/projects/{project_id}/deliveries/{delivery_id}/successors")
def agent_delivery_successors(
    project_id: str,
    delivery_id: str,
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    conn: sqlite3.Connection = Depends(get_conn),
):
    return _work_read(
        conn, identity,
        lambda caller: successor_flow.get_successors(conn, project_id, delivery_id, caller),
    )


@app.get("/api/agent/v3/projects/{project_id}/deliveries/{delivery_id}/inheritance")
def agent_delivery_inheritance(
    project_id: str,
    delivery_id: str,
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    conn: sqlite3.Connection = Depends(get_conn),
):
    return _work_read(
        conn, identity,
        lambda caller: successor_flow.get_inheritance(conn, project_id, delivery_id, caller),
    )


@app.get("/api/agent/v3/projects/{project_id}/deliveries/{delivery_id}/deployments")
def agent_delivery_deployments(
    project_id: str,
    delivery_id: str,
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    conn: sqlite3.Connection = Depends(get_conn),
):
    return _work_read(
        conn, identity,
        lambda caller: successor_flow.get_deployments(conn, project_id, delivery_id, caller),
    )


@app.post("/api/agent/v3/projects/{project_id}/deliveries/{delivery_id}/deployments")
def agent_delivery_deployment(
    project_id: str,
    delivery_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _handle(
        conn, identity, origin, "successor.deployment", f"{project_id}/{delivery_id}", body,
        lambda caller: successor_flow.record_deployment(
            conn, project_id, delivery_id, body, caller=caller, origin=origin
        ),
    )



# ---------- 111/113 项目身份模型与角色边界 ----------

@app.get("/api/agent/projects/{project_id}/confirmations/{confirmation_id}")
def agent_confirmation_status(
    project_id: str,
    confirmation_id: str,
    identity_headers: tuple[str | None, str | None] = Depends(caller_headers),
    conn: sqlite3.Connection = Depends(get_conn),
):
    """FIX-156-002/157-002：只读查询确认单成功/失败/未提交状态，供同主体幂等重放核对。"""
    try:
        caller = auth.resolve_caller(
            conn,
            api_key=identity_headers[1],
            agent_id=identity_headers[0],
            allow_legacy=False,
        )
    except auth.AuthError as exc:
        return JSONResponse(status_code=401, content={"result": "failed", "error": str(exc)})
    if caller.project_id and caller.project_id != project_id:
        return JSONResponse(
            status_code=403,
            content={"result": "failed", "error": f"该 API Key 未绑定项目 {project_id}"},
        )
    if conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
        return JSONResponse(status_code=404, content={"result": "failed", "error": f"项目不存在：{project_id}"})
    data = confirmation.confirmation_status(
        conn, project_id, confirmation_id, actor=caller.actor,
    )
    return {"result": "success", "data": data}


@app.get("/api/projects/{project_id}/identity")
def get_project_identity(project_id: str, conn: sqlite3.Connection = Depends(get_conn)):
    if conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
        return JSONResponse(status_code=404, content={"result": "failed", "error": f"项目不存在：{project_id}"})
    return identity.identity_view(conn, project_id)


def _identity_admin_init(conn: sqlite3.Connection, project_id: str, body: dict[str, Any], x_admin_token: str | None, origin: str):
    try:
        admin.verify_admin(x_admin_token)
    except admin.AdminDisabled as exc:
        return JSONResponse(status_code=503, content={"result": "failed", "error": str(exc)})
    except admin.AdminError as exc:
        return JSONResponse(status_code=401, content={"result": "failed", "error": str(exc)})
    try:
        result = identity.init_identity_project(conn, project_id, body)
    except write_service.WriteError as exc:
        conn.rollback()
        write_service.record_auth_failure(
            conn, agent_id="admin", origin=origin, action="identity.init",
            target=project_id, payload=write_service._payload_text(body), error=str(exc),
        )
        status = 503 if getattr(exc, "unknown", False) else getattr(exc, "status", 400)
        content = {"result": "failed", "error": str(exc)}
        if getattr(exc, "code", None):
            content["error_code"] = exc.code
        return JSONResponse(status_code=status, content=content)
    return {"result": "success", **result}


@app.post("/api/admin/projects/{project_id}/identity/init")
def admin_identity_init(
    project_id: str,
    body: dict[str, Any] = Body(default={}),
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _identity_admin_init(conn, project_id, body, x_admin_token, origin)


@app.post("/api/agent/projects/{project_id}/identity/init")
def agent_identity_init(
    project_id: str,
    body: dict[str, Any] = Body(default={}),
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    return _identity_admin_init(conn, project_id, body, x_admin_token, origin)


@app.post("/api/admin/projects/{project_id}/agents/{agent_id}/reissue-key")
def admin_reissue_identity_key(
    project_id: str,
    agent_id: str,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    try:
        admin.verify_admin(x_admin_token)
    except admin.AdminDisabled as exc:
        return JSONResponse(status_code=503, content={"result": "failed", "error": str(exc)})
    except admin.AdminError as exc:
        return JSONResponse(status_code=401, content={"result": "failed", "error": str(exc)})
    try:
        result = identity.reissue_agent_key(conn, project_id, agent_id)
    except write_service.WriteError as exc:
        conn.rollback()
        status = 503 if getattr(exc, "unknown", False) else getattr(exc, "status", 400)
        return JSONResponse(status_code=status, content={"result": "failed", "error": str(exc)})
    return {"result": "success", **result}


@app.get("/api/projects/{project_id}/template-upgrade/preview")
def get_template_upgrade_preview(
    project_id: str,
    conn: sqlite3.Connection = Depends(get_conn),
):
    """159：同契约历史 board@8 项目模板语义只读识别/预览/差异检查（零写入）。"""
    try:
        data = template_upgrade.preview(conn, project_id)
    except write_service.WriteError as exc:
        content = {"result": "failed", "error": str(exc)}
        if getattr(exc, "code", None):
            content["error_code"] = exc.code
        return JSONResponse(status_code=getattr(exc, "status", 400), content=content)
    return {"result": "success", "data": data, **data}


@app.get("/api/projects/{project_id}/template-upgrade/status")
def get_template_upgrade_status(
    project_id: str,
    conn: sqlite3.Connection = Depends(get_conn),
):
    """159：只读查看项目模板语义状态与备份/升级/回退记录。"""
    try:
        data = template_upgrade.status(conn, project_id)
    except write_service.WriteError as exc:
        content = {"result": "failed", "error": str(exc)}
        if getattr(exc, "code", None):
            content["error_code"] = exc.code
        return JSONResponse(status_code=getattr(exc, "status", 400), content=content)
    return {"result": "success", "data": data, **data}


def _run_template_upgrade_action(
    conn: sqlite3.Connection,
    project_id: str,
    x_admin_token: str | None,
    origin: str,
    action: str,
    body: dict[str, Any],
    operation,
):
    try:
        admin.verify_admin(x_admin_token)
    except admin.AdminDisabled as exc:
        return JSONResponse(status_code=503, content={"result": "failed", "error": str(exc)})
    except admin.AdminError as exc:
        return JSONResponse(status_code=401, content={"result": "failed", "error": str(exc)})
    try:
        result = operation()
    except write_service.WriteError as exc:
        conn.rollback()
        error_text = str(exc)
        if getattr(exc, "unknown", False):
            error_text = "执行结果未知，请先回读模板配置/备份状态对账"
        write_service.record_auth_failure(
            conn, agent_id="admin", origin=origin, action=action,
            target=project_id, payload=write_service._payload_text(body), error=error_text,
        )
        content = {"result": "failed", "error": error_text}
        if isinstance(exc, write_service.WriteError) and getattr(exc, "unknown", False):
            # unknown: 不覆盖为 failed，保留按原状态回读对账语义
            content["result"] = "unknown"
        if getattr(exc, "code", None):
            content["error_code"] = exc.code
        return JSONResponse(status_code=getattr(exc, "status", 400), content=content)
    except Exception:  # noqa: BLE001 - 未预期失败整事务回滚并留脱敏审计
        conn.rollback()
        logger.exception("模板语义升级操作失败（事务已回滚）：action=%s project=%s", action, project_id)
        error_text = "操作失败，已整事务回滚（详情见服务日志）"
        write_service.record_auth_failure(
            conn, agent_id="admin", origin=origin, action=action,
            target=project_id, payload=write_service._payload_text(body), error=error_text,
        )
        return JSONResponse(
            status_code=409,
            content={"result": "failed", "error": error_text, "error_code": "template_upgrade_failed"},
        )
    return {"result": "success", "data": result, **result}


@app.post("/api/admin/projects/{project_id}/template-upgrade/backup")
def admin_template_upgrade_backup(
    project_id: str,
    body: dict[str, Any] = Body(default={}),
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    """159：显式授权后生成模板语义升级备份（备份失败不进入升级写入）。"""
    return _run_template_upgrade_action(
        conn, project_id, x_admin_token, origin, "template.upgrade.backup", body,
        lambda: template_upgrade.prepare_backup(conn, project_id, body, actor="admin"),
    )


@app.post("/api/admin/projects/{project_id}/template-upgrade/apply")
def admin_template_upgrade_apply(
    project_id: str,
    body: dict[str, Any] = Body(default={}),
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    """159：显式执行模板语义升级（授权/预览未过期/备份有效，失败整事务回滚）。"""
    return _run_template_upgrade_action(
        conn, project_id, x_admin_token, origin, "template.upgrade.apply", body,
        lambda: template_upgrade.apply_upgrade(conn, project_id, body, actor="admin"),
    )


@app.post("/api/admin/projects/{project_id}/template-upgrade/rollback")
def admin_template_upgrade_rollback(
    project_id: str,
    body: dict[str, Any] = Body(default={}),
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    """159：基于完整备份显式回退模板语义（失败整事务零写入）。"""
    return _run_template_upgrade_action(
        conn, project_id, x_admin_token, origin, "template.upgrade.rollback", body,
        lambda: template_upgrade.rollback_upgrade(conn, project_id, body, actor="admin"),
    )


@app.get("/api/admin/projects/{project_id}/template-upgrade/backups")
def admin_template_upgrade_backups(
    project_id: str,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
    conn: sqlite3.Connection = Depends(get_conn),
):
    try:
        admin.verify_admin(x_admin_token)
    except admin.AdminDisabled as exc:
        return JSONResponse(status_code=503, content={"result": "failed", "error": str(exc)})
    except admin.AdminError as exc:
        return JSONResponse(status_code=401, content={"result": "failed", "error": str(exc)})
    try:
        data = template_upgrade.list_backups(conn, project_id)
    except write_service.WriteError as exc:
        content = {"result": "failed", "error": str(exc)}
        if getattr(exc, "code", None):
            content["error_code"] = exc.code
        return JSONResponse(status_code=getattr(exc, "status", 400), content=content)
    return {"result": "success", "data": data, **data}


@app.get("/api/admin/projects/{project_id}/template-upgrade/backups/{backup_id}")
def admin_template_upgrade_backup_detail(
    project_id: str,
    backup_id: int,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
    conn: sqlite3.Connection = Depends(get_conn),
):
    try:
        admin.verify_admin(x_admin_token)
    except admin.AdminDisabled as exc:
        return JSONResponse(status_code=503, content={"result": "failed", "error": str(exc)})
    except admin.AdminError as exc:
        return JSONResponse(status_code=401, content={"result": "failed", "error": str(exc)})
    try:
        data = template_upgrade.get_backup(conn, project_id, backup_id)
    except write_service.WriteError as exc:
        content = {"result": "failed", "error": str(exc)}
        if getattr(exc, "code", None):
            content["error_code"] = exc.code
        return JSONResponse(status_code=getattr(exc, "status", 400), content=content)
    return {"result": "success", "data": data, **data}


@app.post("/api/admin/projects/{project_id}/contract-migration/preflight")
def admin_migration_preflight(
    project_id: str,
    body: dict[str, Any] = Body(default={}),
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    try:
        admin.verify_admin(x_admin_token)
    except admin.AdminDisabled as exc:
        return JSONResponse(status_code=503, content={"result": "failed", "error": str(exc)})
    except admin.AdminError as exc:
        return JSONResponse(status_code=401, content={"result": "failed", "error": str(exc)})
    try:
        target = body.get("target") or contract_binding.IDENTITY_CONTRACT
        result = project_migration.preflight(conn, project_id, target)
    except write_service.WriteError as exc:
        conn.rollback()
        write_service.record_auth_failure(
            conn, agent_id="admin", origin=origin,
            action="contract.migration.preflight", target=project_id,
            payload=write_service._payload_text(body), error=str(exc),
        )
        content = {"result": "failed", "error": str(exc)}
        if getattr(exc, "code", None):
            content["error_code"] = exc.code
        return JSONResponse(status_code=getattr(exc, "status", 400), content=content)
    return {"result": "success", **result}


@app.post("/api/admin/projects/{project_id}/contract-migration/begin")
def admin_migration_begin(
    project_id: str,
    body: dict[str, Any] = Body(default={}),
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    try:
        admin.verify_admin(x_admin_token)
    except admin.AdminDisabled as exc:
        return JSONResponse(status_code=503, content={"result": "failed", "error": str(exc)})
    except admin.AdminError as exc:
        return JSONResponse(status_code=401, content={"result": "failed", "error": str(exc)})
    try:
        target = body.get("target") or contract_binding.IDENTITY_CONTRACT
        result = project_migration.begin_migration(conn, project_id, target)
    except write_service.WriteError as exc:
        conn.rollback()
        write_service.record_auth_failure(
            conn, agent_id="admin", origin=origin,
            action="contract.migration.begin", target=project_id,
            payload=write_service._payload_text(body), error=str(exc),
        )
        content = {"result": "failed", "error": str(exc)}
        if getattr(exc, "code", None):
            content["error_code"] = exc.code
        return JSONResponse(status_code=getattr(exc, "status", 400), content=content)
    return {"result": "success", **result}


@app.post("/api/admin/projects/{project_id}/contract-migration/{migration_id}/apply")
def admin_migration_apply(
    project_id: str,
    migration_id: str,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    try:
        admin.verify_admin(x_admin_token)
    except admin.AdminDisabled as exc:
        return JSONResponse(status_code=503, content={"result": "failed", "error": str(exc)})
    except admin.AdminError as exc:
        return JSONResponse(status_code=401, content={"result": "failed", "error": str(exc)})
    try:
        mig = conn.execute(
            "SELECT project_id FROM project_migrations WHERE id = ?", (migration_id,)
        ).fetchone()
        if mig is None:
            raise write_service.WriteError(f"迁移不存在：{migration_id}", status=404)
        if mig["project_id"] != project_id:
            raise write_service.WriteError("迁移不属于当前项目", status=404)
        result = project_migration.apply_migration(conn, migration_id)
        if result.get("project_id") != project_id:
            raise write_service.WriteError("迁移不属于当前项目", status=404)
    except write_service.WriteError as exc:
        conn.rollback()
        write_service.record_auth_failure(
            conn, agent_id="admin", origin=origin,
            action="contract.migration.apply", target=f"{project_id}/{migration_id}",
            payload=None, error=str(exc),
        )
        content = {"result": "failed", "error": str(exc)}
        if getattr(exc, "code", None):
            content["error_code"] = exc.code
        return JSONResponse(status_code=getattr(exc, "status", 400), content=content)
    return {"result": "success", **result}


@app.post("/api/admin/projects/{project_id}/contract-migration/{migration_id}/rollback")
def admin_migration_rollback(
    project_id: str,
    migration_id: str,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    try:
        admin.verify_admin(x_admin_token)
    except admin.AdminDisabled as exc:
        return JSONResponse(status_code=503, content={"result": "failed", "error": str(exc)})
    except admin.AdminError as exc:
        return JSONResponse(status_code=401, content={"result": "failed", "error": str(exc)})
    try:
        mig = conn.execute(
            "SELECT project_id FROM project_migrations WHERE id = ?", (migration_id,)
        ).fetchone()
        if mig is None:
            raise write_service.WriteError(f"迁移不存在：{migration_id}", status=404)
        if mig["project_id"] != project_id:
            raise write_service.WriteError("迁移不属于当前项目", status=404)
        result = project_migration.rollback_migration(conn, migration_id)
        if result.get("project_id") != project_id:
            raise write_service.WriteError("迁移不属于当前项目", status=404)
    except write_service.WriteError as exc:
        conn.rollback()
        write_service.record_auth_failure(
            conn, agent_id="admin", origin=origin,
            action="contract.migration.rollback", target=f"{project_id}/{migration_id}",
            payload=None, error=str(exc),
        )
        content = {"result": "failed", "error": str(exc)}
        if getattr(exc, "code", None):
            content["error_code"] = exc.code
        return JSONResponse(status_code=getattr(exc, "status", 400), content=content)
    except Exception:  # noqa: BLE001 - 回退失败整事务零写入并留脱敏审计
        conn.rollback()
        logger.exception("回退迁移失败（事务已回滚）：migration=%s", migration_id)
        error = "回退事务失败，已整事务回滚（详情见服务日志）"
        write_service.record_auth_failure(
            conn, agent_id="admin", origin=origin,
            action="contract.migration.rollback", target=f"{project_id}/{migration_id}",
            payload=None, error=error,
        )
        return JSONResponse(
            status_code=409,
            content={
                "result": "failed",
                "error": error,
                "error_code": "migration_rollback_failed",
            },
        )
    return {"result": "success", **result}

@app.post("/api/agent/projects/{project_id}/versions/{version_id}/carry-over")
def agent_carry_over(
    project_id: str,
    version_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    """119：未闭环双状态对象显式顺延到目标版本，留目标/原因与历史。"""
    return _handle(
        conn, identity, origin, "version.carry_over", f"{project_id}/{version_id}", body,
        lambda caller: carry_flow.carry_over(
            conn, project_id, version_id, body, caller=caller, origin=origin
        ),
        require_key=True,
    )


@app.post("/api/agent/projects/{project_id}/versions/{version_id}/remount")
def agent_remount_object(
    project_id: str,
    version_id: str,
    body: dict[str, Any] = Body(default={}),
    identity: tuple[str | None, str | None] = Depends(caller_headers),
    origin: str = Depends(origin_header),
    conn: sqlite3.Connection = Depends(get_write_conn),
):
    """133：未通过对象由用户显式触发重新挂载到后续 alive 版本。"""
    return _handle(
        conn, identity, origin, "version.remount", f"{project_id}/{version_id}", body,
        lambda caller: carry_flow.remount(
            conn, project_id, version_id, body, caller=caller, origin=origin
        ),
        require_key=True,
    )


@app.get("/api/projects/{project_id}/versions/{version_id}/progress")
def get_version_progress(
    project_id: str,
    version_id: str,
    conn: sqlite3.Connection = Depends(get_conn),
):
    """DEP-26：版本四类进度指标（开发完成/测试通过/原计划完成/有效交付范围完成）与有效 na。"""
    data = progress.version_progress(conn, project_id, version_id)
    if data is None:
        return JSONResponse(
            status_code=404, content={"result": "failed", "error": "项目或版本不存在"}
        )
    return {"result": "success", "data": data, **data}


@app.get("/api/projects/{project_id}/progress")
def get_project_progress(
    project_id: str,
    version: str | None = Query(default=None),
    version_id: str | None = Query(default=None),
    conn: sqlite3.Connection = Depends(get_conn),
):
    """DEP-26：项目/指定版本进度读接口；未指定版本时返回全部版本只读指标。"""
    data = progress.project_progress(conn, project_id, version or version_id)
    if data is None:
        return JSONResponse(
            status_code=404, content={"result": "failed", "error": "项目或版本不存在"}
        )
    return {"result": "success", "data": data, **data}


@app.get("/api/projects/{project_id}/versions/{version_id}/carry-overs")
def get_version_carry_overs(
    project_id: str,
    version_id: str,
    conn: sqlite3.Connection = Depends(get_conn),
):
    if conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
        return JSONResponse(status_code=404, content={"result": "failed", "error": "项目不存在"})
    return {"result": "success", "data": carry_flow.list_carry_overs(conn, project_id, version_id)}

# 生产部署：前端构建产物挂在根路径，前后端同端口（开发时不设该变量，走 vite）。
# 必须放在所有 API 路由注册之后，否则 Mount("/") 会遮蔽 /api/**（BUG-104）。
_static_dir = os.environ.get("TABLEFLOW_STATIC_DIR")
if _static_dir and Path(_static_dir).is_dir():
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=_static_dir, html=True), name="ui")

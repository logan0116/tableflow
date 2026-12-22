"""073 第四灯一次封版与交付凭证（DEP-15-BR）。

核心约束：
- 每个项目 + 正式版本号最多一份交付；封版在单个事务内完成「冻结清单 + 第四灯 +
  唯一主验收待办」，构建与归档在事务外先完成并由服务端校验回执、归档可读与摘要。
- 封版后所有写入口共同拒绝同号重建、改范围/配置契约/验收清单、退灯、删原件、
  撤销分工等旁路；后两灯只允许前进，测试事件只追加。
- 发布只能提升封存原件：归档或请求摘要与清单不一致即拒绝，二次签名/重打只能开新版本。
- 旧项目不调用封版入口时仍走旧写协议；封版限制只对该版本生效。
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import config, init_flow, version_stage, work_flow
from .errors import WriteError

TZ = timezone(timedelta(hours=8))
ROLE_LABEL = {"dev": "开发", "test": "验收"}
SEAL_KEYS = frozenset({
    "version_id", "operation_id", "expected_revision", "source_commit",
    "default_line", "base_line", "build_receipt", "artifact_ref",
    "artifact_digest", "config_contract", "acceptance_minimum", "promises",
})
PREFLIGHT_KEYS = frozenset({
    "version_id", "source_commit", "default_line", "base_line",
    "build_receipt", "artifact_ref", "artifact_digest", "config_contract",
    "acceptance_minimum", "promises", "operation_id", "expected_revision",
})
PREPARE_KEYS = frozenset({
    "version_id", "operation_id", "expected_revision", "default_line",
    "base_line", "actual_revision", "contributors", "differences", "dev_evidence",
})
EVENT_KEYS = frozenset({
    "operation_id", "expected_revision", "kind", "body", "new_subject",
    "new_entry", "note",
})
RELEASE_KEYS = frozenset({
    "operation_id", "expected_revision", "artifact_digest", "note",
})
DELIVERY_ACTIONS = frozenset({
    "delivery.prepare", "delivery.preflight", "delivery.seal",
    "delivery.event", "delivery.release",
})
FROZEN_TEST_FIELDS = frozenset({"测试", "测试验收"})
TRANSFER_KINDS = frozenset({"transfer"})


def _now_dt() -> datetime:
    return datetime.now(TZ)


def _now() -> str:
    return _now_dt().isoformat(timespec="seconds")


def _load(raw: object, default: Any) -> Any:
    if raw is None or raw == "":
        return default
    if isinstance(raw, (dict, list)):
        return raw
    try:
        return json.loads(str(raw))
    except (TypeError, ValueError):
        return default


def _dumps(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _canonical(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
    return "sha256:" + digest.hexdigest(), size


def _subject(caller) -> str:
    return (getattr(caller, "subject_id", None) or getattr(caller, "actor", None) or "").strip()


def require_delivery_caller(caller, project_id: str, purpose: str = "交付操作") -> str:
    if caller is None or getattr(caller, "key_id", None) is None or getattr(caller, "auth_mode", None) != "key":
        raise WriteError(f"{purpose}需要有效 API Key（不接受旧 X-Agent-Id 标签回退）")
    if caller.project_id and caller.project_id != project_id:
        raise WriteError(f"该凭据属于项目 {caller.project_id}，不能用于项目 {project_id}")
    if caller.scope is not None and "*" not in caller.scope and not (
        {"delivery", "work", "init"} & set(caller.scope)
    ):
        raise WriteError("该凭据的有效范围不含交付封版操作（需要 scope 含 delivery）")
    subject = _subject(caller)
    if not subject:
        raise WriteError("凭据缺少主体标识（subject_id 或 label）")
    return subject


def _project_exists(conn: sqlite3.Connection, project_id: str) -> None:
    if conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
        raise WriteError(f"项目不存在：{project_id}", status=404)


def _fields(conn: sqlite3.Connection, table_id: str) -> dict[str, sqlite3.Row]:
    rows = conn.execute(
        'SELECT * FROM fields WHERE table_id = ? ORDER BY "order", id', (table_id,)
    ).fetchall()
    return {row["id"]: row for row in rows}


def _version_table(conn: sqlite3.Connection, project_id: str) -> tuple[str, dict[str, sqlite3.Row]]:
    tables = conn.execute(
        'SELECT id FROM tables WHERE project_id = ? ORDER BY "order", id', (project_id,)
    ).fetchall()
    for table in tables:
        fields = _fields(conn, table["id"])
        if version_stage.stage_nodes(fields) is not None:
            return table["id"], fields
    raise WriteError(f"项目 {project_id} 缺少版本表")


def _field_by_name(fields: dict[str, sqlite3.Row], name: str) -> sqlite3.Row | None:
    return next((f for f in fields.values() if f["name"] == name), None)


def _row_data(conn: sqlite3.Connection, table_id: str, row_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table_id, row_id)
    ).fetchone()
    if row is None:
        return None
    return _load(row["data"], {}) or {}


def _normalized(fields: dict[str, sqlite3.Row], values: dict[str, Any]) -> dict[str, Any]:
    return {field["name"]: values.get(field["id"]) for field in fields.values()}


def _relation_target(field: sqlite3.Row) -> str | None:
    options = _load(field["options"], {})
    if isinstance(options, dict):
        target = options.get("table_id")
        return str(target) if target else None
    return None


def _relation_ids(values: dict[str, Any], field: sqlite3.Row | None) -> list[str]:
    if field is None:
        return []
    raw = values.get(field["id"])
    if isinstance(raw, str):
        return [raw] if raw else []
    if isinstance(raw, list):
        return [str(item) for item in raw if isinstance(item, str)]
    return []


def _snapshot_related(
    conn: sqlite3.Connection,
    version_fields: dict[str, sqlite3.Row],
    version_values: dict[str, Any],
) -> dict[str, Any]:
    relations: dict[str, Any] = {}
    tables_by_role: dict[str, tuple[str, dict[str, sqlite3.Row]]] = {}
    for name, role in (
        ("独立需求管理", "specs"),
        ("依赖需求管理", "deps"),
        ("测试用例", "runs"),
        ("关联的已知bug", "known_bugs"),
        ("本版发现", "found_bugs"),
    ):
        field = _field_by_name(version_fields, name)
        if field is None or field["type"] != "relation":
            continue
        target = _relation_target(field)
        ids = _relation_ids(version_values, field)
        if target is None:
            continue
        tfields = _fields(conn, target)
        snap: dict[str, Any] = {}
        for row_id in ids:
            data = _row_data(conn, target, row_id) or {}
            snap[row_id] = _normalized(tfields, data)
        relations[role] = {
            "table_id": target,
            "ids": list(ids),
            "rows": snap,
        }
        tables_by_role[role] = (target, tfields)
    # R06：封版按设计清单保存用例与必测项；无设计清单时回退由 run 关联推导。
    cases: dict[str, Any] = {}
    case_table_id: str | None = None
    manifest_field = _field_by_name(version_fields, "用例清单")
    manifest_ids = (
        _relation_ids(version_values, manifest_field)
        if manifest_field is not None and manifest_field["type"] == "relation"
        else []
    )
    if manifest_field is not None and manifest_ids:
        target = _relation_target(manifest_field)
        if target is not None:
            tfields = _fields(conn, target)
            names = {f["name"] for f in tfields.values()}
            if "用例号" in names and "用例名" in names:
                case_table_id = target
                for case_id in manifest_ids:
                    data = _row_data(conn, target, case_id) or {}
                    cases[case_id] = _normalized(tfields, data)
    if not cases:
        run_info = tables_by_role.get("runs")
        if run_info is not None:
            run_table_id, run_fields = run_info
            runs_snap = relations["runs"]["rows"]
            for field in run_fields.values():
                if field["type"] != "relation":
                    continue
                target = _relation_target(field)
                if target is None:
                    continue
                tfields = _fields(conn, target)
                names = {f["name"] for f in tfields.values()}
                if "用例号" not in names or "用例名" not in names:
                    continue
                case_table_id = target
                for run_row in runs_snap.values():
                    raw = run_row.get(field["name"])
                    ids = raw if isinstance(raw, list) else [raw] if isinstance(raw, str) else []
                    for case_id in ids:
                        if not isinstance(case_id, str):
                            continue
                        data = _row_data(conn, target, case_id) or {}
                        cases[case_id] = _normalized(tfields, data)
                break
    return {
        "relations": relations,
        "cases": cases,
        "table_ids": {role: value[0] for role, value in tables_by_role.items()}
        | ({"cases": case_table_id} if case_table_id else {}),
    }


def _delegation_snapshot(
    conn: sqlite3.Connection, project_id: str, version_id: str
) -> dict[str, Any]:
    state = init_flow._load_state(conn, project_id)
    row = init_flow._latest_delegation(conn, project_id, version_id)
    contributors = sorted(init_flow._contributions(conn, project_id, version_id))
    return {
        "present": row is not None,
        "delegation": dict(row) if row is not None else None,
        "contributors": contributors,
        "project_revision": state["config_revision"],
        "managed_pilot": bool(state["managed_pilot"]),
    }


def _prep_row(conn: sqlite3.Connection, project_id: str, version_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM delivery_prep WHERE project_id = ? AND version_id = ?",
        (project_id, version_id),
    ).fetchone()
    if row is None:
        return None
    return {
        "revision": int(row["revision"]),
        "version_id": version_id,
        "default_line": row["default_line"],
        "base_line": row["base_line"],
        "actual_revision": row["actual_revision"],
        "contributors": _load(row["contributors"], []),
        "differences": row["differences"],
        "dev_evidence": _load(row["dev_evidence"], row["dev_evidence"]),
        "updated_at": row["updated_at"],
        "updated_by": row["updated_by"],
    }


def _delivery_row(conn: sqlite3.Connection, project_id: str, delivery_id: str) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM deliveries WHERE id = ? AND project_id = ?",
        (delivery_id, project_id),
    ).fetchone()
    if row is None:
        raise WriteError(f"交付不存在：{delivery_id}", status=404)
    return row


def _delivery_by_version(
    conn: sqlite3.Connection, project_id: str, version_id: str
) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM deliveries WHERE project_id = ? AND version_id = ?",
        (project_id, version_id),
    ).fetchone()


def _artifact_root() -> Path:
    return config.release_dir()


def _resolve_artifact(ref: str) -> Path:
    text = ref.strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    if text.startswith("release/"):
        text = text[len("release/"):]
    if not text or text.startswith("/") or ".." in Path(text).parts:
        raise WriteError("artifact_ref 必须是归档根目录下的相对路径，不能是绝对路径或包含 ..")
    root = _artifact_root().resolve()
    path = (root / text).resolve()
    if path != root and root not in path.parents:
        raise WriteError("artifact_ref 越出归档根目录")
    return path


def _normalize_digest(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().lower()
    if text.startswith("sha256:"):
        text = text[len("sha256:"):]
    if len(text) != 64 or any(ch not in "0123456789abcdef" for ch in text):
        return None
    return "sha256:" + text


def _fingerprint(action: str, project_id: str, target: str, body: dict[str, Any]) -> str:
    payload = {"action": action, "project_id": project_id, "target": target, "body": body}
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


def _begin_operation(
    conn: sqlite3.Connection, project_id: str, body: dict[str, Any],
    allowed: frozenset[str], action: str, target: str, subject: str,
) -> tuple[str, int, str, dict[str, Any] | None]:
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - allowed)
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}；{action} 只接受 {sorted(allowed)}")
    operation_id = body.get("operation_id")
    if not isinstance(operation_id, str) or not operation_id.strip():
        raise WriteError("operation_id 必须是非空字符串")
    operation_id = operation_id.strip()
    if len(operation_id) > 64:
        raise WriteError("operation_id 不能超过 64 字符")
    expected = body.get("expected_revision")
    if isinstance(expected, bool) or not isinstance(expected, int):
        raise WriteError("expected_revision 必须是整数")
    fingerprint = _fingerprint(action, project_id, target, body)
    row = conn.execute(
        "SELECT * FROM delivery_operations WHERE project_id = ? AND operation_id = ?",
        (project_id, operation_id),
    ).fetchone()
    if row is not None:
        if (
            row["action"] != action
            or row["fingerprint"] != fingerprint
            or (row["subject_id"] and row["subject_id"] != subject)
        ):
            raise WriteError(
                f"operation_id 冲突：{operation_id} 已用于其他请求、动作或主体",
                status=409,
            )
        return operation_id, expected, fingerprint, _load(row["result"], {})
    return operation_id, expected, fingerprint, None


def _store_operation(
    conn: sqlite3.Connection, project_id: str, operation_id: str, action: str,
    fingerprint: str, subject: str, result: dict[str, Any],
) -> None:
    conn.execute(
        "INSERT INTO delivery_operations"
        " (project_id, operation_id, action, fingerprint, subject_id, result, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (project_id, operation_id, action, fingerprint, subject, _dumps(result), _now()),
    )


def _check_revision(actual: int, expected: int, label: str) -> None:
    if actual != expected:
        raise WriteError(
            f"{label}修订冲突：当前是 {actual}，提交基于 {expected}；请重新读取当前状态",
            status=409,
        )


def _now_str() -> str:
    return _now()


# ---------- 准备事实（默认线 / 实际基线 / 实际修订 / 贡献者 / 差异） ----------

def _validate_prepare_fields(body: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in ("default_line", "base_line", "actual_revision", "differences"):
        if key in body and body[key] is not None:
            if not isinstance(body[key], str):
                raise WriteError(f"{key} 必须是字符串")
            out[key] = body[key].strip()
    if "contributors" in body and body["contributors"] is not None:
        contributors = body["contributors"]
        if not isinstance(contributors, list) or any(
            not isinstance(item, str) or not item.strip() for item in contributors
        ):
            raise WriteError("contributors 必须是字符串数组")
        out["contributors"] = sorted(dict.fromkeys(item.strip() for item in contributors))
    if "dev_evidence" in body and body["dev_evidence"] is not None:
        out["dev_evidence"] = body["dev_evidence"]
    return out


def prepare_delivery(
    conn: sqlite3.Connection, project_id: str, body: dict[str, Any], *, caller
) -> dict[str, Any]:
    subject = require_delivery_caller(caller, project_id, "记录交付前置")
    _project_exists(conn, project_id)
    operation_id, expected, fingerprint, replay = _begin_operation(
        conn, project_id, body, PREPARE_KEYS, "delivery.prepare", "-", subject
    )
    if replay is not None:
        return replay
    version_id = body.get("version_id")
    if not isinstance(version_id, str) or not version_id.strip():
        raise WriteError("version_id 必须是非空字符串")
    version_id = version_id.strip()
    current_delivery = _delivery_by_version(conn, project_id, version_id)
    if current_delivery is not None:
        raise WriteError(
            f"版本 {version_id} 已封版，不能修改默认线、基线、修订或贡献者",
            status=409,
        )
    table_id, fields = _version_table(conn, project_id)
    if _row_data(conn, table_id, version_id) is None:
        raise WriteError(f"版本不存在：{version_id}", status=404)
    existing = _prep_row(conn, project_id, version_id)
    current_revision = existing["revision"] if existing else 0
    _check_revision(current_revision, expected, "交付准备")
    values = _validate_prepare_fields(body)
    merged = {
        "default_line": values.get("default_line", existing["default_line"] if existing else None),
        "base_line": values.get("base_line", existing["base_line"] if existing else None),
        "actual_revision": values.get(
            "actual_revision", existing["actual_revision"] if existing else None
        ),
        "contributors": values.get(
            "contributors", existing["contributors"] if existing else []
        ),
        "differences": values.get("differences", existing["differences"] if existing else None),
        "dev_evidence": values.get("dev_evidence", existing["dev_evidence"] if existing else None),
    }
    revision = current_revision + 1
    now = _now()
    conn.execute(
        "INSERT INTO delivery_prep"
        " (project_id, version_id, revision, default_line, base_line, actual_revision,"
        "  contributors, differences, dev_evidence, updated_at, updated_by)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        " ON CONFLICT(project_id, version_id) DO UPDATE SET"
        "  revision = excluded.revision, default_line = excluded.default_line,"
        "  base_line = excluded.base_line, actual_revision = excluded.actual_revision,"
        "  contributors = excluded.contributors, differences = excluded.differences,"
        "  dev_evidence = excluded.dev_evidence, updated_at = excluded.updated_at,"
        "  updated_by = excluded.updated_by",
        (
            project_id, version_id, revision, merged["default_line"], merged["base_line"],
            merged["actual_revision"], _dumps(merged["contributors"]),
            merged["differences"], _dumps(merged["dev_evidence"]), now, subject,
        ),
    )
    result = {
        "version_id": version_id,
        "revision": revision,
        **merged,
        "updated_at": now,
        "updated_by": subject,
    }
    _store_operation(
        conn, project_id, operation_id, "delivery.prepare", fingerprint, subject, result
    )
    return result


# ---------- 封版预检 ----------

def _stage_map(fields: dict[str, sqlite3.Row], values: dict[str, Any]) -> dict[str, Any]:
    nodes = version_stage.stage_nodes(fields) or []
    return {
        key or field["name"]: {
            "name": field["name"], "value": values.get(field["id"]),
        }
        for field, key in nodes
    }


def _preflight_core(
    conn: sqlite3.Connection, project_id: str, body: dict[str, Any], subject: str
) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise WriteError("请求体必须是对象")
    unknown = sorted(set(body) - PREFLIGHT_KEYS)
    if unknown:
        raise WriteError(f"请求体含未知顶层键：{unknown}")
    problems: list[str] = []
    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            problems.append(detail)

    version_id = body.get("version_id")
    if not isinstance(version_id, str) or not version_id.strip():
        raise WriteError("version_id 必须是非空字符串")
    version_id = version_id.strip()
    table_id, vfields = _version_table(conn, project_id)
    vdata = _row_data(conn, table_id, version_id)
    if vdata is None:
        raise WriteError(f"版本不存在：{version_id}", status=404)
    check("版本存在", True, version_id)
    dangling = version_stage.dangling_reference_problems(
        conn, table_id, version_id, vfields, vdata
    )
    check(
        "版本范围/本版发现无悬空引用",
        not dangling,
        "版本范围与本版发现引用对象均存在"
        if not dangling
        else "版本范围/本版发现存在悬空引用：" + "；".join(dangling),
    )

    existing = _delivery_by_version(conn, project_id, version_id)
    if existing is not None:
        problems.append(f"版本 {version_id} 已封版：同一正式版本不能再次交付")
        checks.append({
            "name": "尚未封版", "ok": False,
            "detail": f"已有交付 {existing['id']}",
        })

    status_field = _field_by_name(vfields, "发布状态")
    current_status = vdata.get(status_field["id"]) if status_field else None
    check(
        "版本为 planned 且未发布",
        current_status == "planned",
        f"发布状态={current_status}",
    )
    stages = _stage_map(vfields, vdata)
    for key in ("plan", "test_design", "dev"):
        item = stages.get(key)
        value = item["value"] if item else None
        check(f"前序节点 {key} 已 done", value == "done", f"{item['name'] if item else key}={value}")
    accept = stages.get("dev_accept")
    if accept is not None:
        check(
            "开发验收未失败",
            accept["value"] != "failed",
            f"{accept['name']}={accept['value']}",
        )

    cache: dict[tuple[str, str | None], dict[str, Any]] = {}
    info = work_flow._delegation_info(conn, project_id, version_id, cache)
    delegation_ok = info["status"] == "effective"
    detail = (
        f"{ROLE_LABEL.get('dev', '开发')} {info.get('dev_agent')} / "
        f"{ROLE_LABEL.get('test', '验收')} {info.get('test_agent')}"
        if delegation_ok
        else "；".join(info.get("problems") or [info["status"]])
    )
    check("本版委派已生效", delegation_ok, detail)
    if delegation_ok and subject != info.get("dev_agent"):
        check(
            "封版执行主体为开发主体",
            False,
            f"当前凭据主体为 {subject}，本版开发主体为 {info.get('dev_agent')}",
        )
    elif delegation_ok:
        check("封版执行主体为开发主体", True, f"{subject}")

    prep = _prep_row(conn, project_id, version_id)
    default_line = body.get("default_line")
    if not (isinstance(default_line, str) and default_line.strip()):
        default_line = (prep or {}).get("default_line")
    base_line = body.get("base_line")
    if not (isinstance(base_line, str) and base_line.strip()):
        base_line = (prep or {}).get("base_line")
    check(
        "默认线已记录",
        isinstance(default_line, str) and bool(default_line.strip()),
        f"默认线={default_line or '缺失'}",
    )
    check(
        "实际基线已记录",
        isinstance(base_line, str) and bool(base_line.strip()),
        f"实际基线={base_line or '缺失'}",
    )
    source_commit = body.get("source_commit")
    if not isinstance(source_commit, str) or not source_commit.strip():
        source_commit = None
    check(
        "源码提交已声明",
        bool(source_commit),
        f"source_commit={source_commit or '缺失'}",
    )

    receipt = body.get("build_receipt")
    receipt_ok = False
    receipt_detail = "缺失"
    if isinstance(receipt, dict) and receipt:
        receipt_ok = True
        receipt_detail = "已提供"
        if source_commit and isinstance(receipt.get("commit"), str) and receipt["commit"].strip():
            if receipt["commit"].strip() != source_commit.strip():
                receipt_ok = False
                receipt_detail = "构建回执的 commit 与 source_commit 不一致"
        if receipt_ok and not any(
            isinstance(v, str) and v.strip() for v in receipt.values()
        ):
            receipt_ok = False
            receipt_detail = "构建回执为空对象"
    elif receipt is not None:
        receipt_detail = "构建回执必须是对象"
    check("构建回执已提供", receipt_ok, f"构建回执{receipt_detail}")

    artifact_ref_raw = body.get("artifact_ref")
    artifact_ref: str | None = None
    artifact_path: Path | None = None
    artifact_digest: str | None = None
    artifact_size: int | None = None
    if not isinstance(artifact_ref_raw, str) or not artifact_ref_raw.strip():
        check("制品归档引用", False, "缺少制品归档引用（artifact_ref）")
    else:
        artifact_ref = artifact_ref_raw.strip()
        try:
            artifact_path = _resolve_artifact(artifact_ref)
        except WriteError as exc:
            check("制品归档引用", False, str(exc))
            artifact_path = None
        if artifact_path is not None:
            if not artifact_path.is_file():
                check("制品归档可读", False, f"制品缺失或测试侧无权取包：{artifact_ref}")
            elif not os.access(artifact_path, os.R_OK):
                check("制品归档可读", False, f"测试侧无权读取归档：{artifact_ref}")
            else:
                computed, size = _sha256_file(artifact_path)
                artifact_digest = computed
                artifact_size = size
                check("制品归档可读", True, f"{artifact_ref}（{size} bytes）")
                given = body.get("artifact_digest")
                if given is not None:
                    normalized = _normalize_digest(given)
                    if normalized is None:
                        check(
                            "制品摘要一致",
                            False,
                            "artifact_digest 格式应为 sha256:<64位十六进制>",
                        )
                    elif normalized != computed:
                        check(
                            "制品摘要一致",
                            False,
                            f"制品摘要不一致：清单 {normalized}，归档实际 {computed}",
                        )
                    else:
                        check("制品摘要一致", True, normalized)
                else:
                    check("制品摘要一致", True, f"未提供摘要，按归档计算 {computed}")

    config_contract = body.get("config_contract")
    if config_contract is not None:
        try:
            json.dumps(config_contract, ensure_ascii=False)
        except (TypeError, ValueError):
            check("配置契约可冻结", False, "config_contract 不是可序列化的 JSON")
        else:
            check("配置契约可冻结", True, "已记录")
    else:
        config_contract = {}

    for key in ("acceptance_minimum", "promises"):
        value = body.get(key)
        if value is not None:
            try:
                json.dumps(value, ensure_ascii=False)
            except (TypeError, ValueError):
                check(f"{key} 可冻结", False, f"{key} 不是可序列化的 JSON")

    context = {
        "version_id": version_id,
        "version_table_id": table_id,
        "version_fields": vfields,
        "version_values": vdata,
        "prep": prep,
        "info": info,
        "default_line": default_line,
        "base_line": base_line,
        "source_commit": source_commit,
        "build_receipt": receipt,
        "artifact_ref": artifact_ref,
        "artifact_path": artifact_path,
        "artifact_digest": artifact_digest,
        "artifact_size": artifact_size,
        "config_contract": config_contract,
        "acceptance_minimum": body.get("acceptance_minimum"),
        "promises": body.get("promises"),
    }
    return {"ok": not problems, "problems": problems, "checks": checks, "context": context}


def preflight_delivery(
    conn: sqlite3.Connection, project_id: str, body: dict[str, Any], *, caller
) -> dict[str, Any]:
    subject = require_delivery_caller(caller, project_id, "封版预检")
    _project_exists(conn, project_id)
    operation_id = body.get("operation_id") if isinstance(body, dict) else None
    if isinstance(operation_id, str) and operation_id.strip():
        row = conn.execute(
            "SELECT * FROM delivery_operations WHERE project_id = ? AND operation_id = ?",
            (project_id, operation_id.strip()),
        ).fetchone()
        if row is not None and row["action"] == "delivery.seal":
            fingerprint = _fingerprint("delivery.seal", project_id, "-", body)
            if row["fingerprint"] == fingerprint and (
                not row["subject_id"] or row["subject_id"] == subject
            ):
                return {
                    "ok": True,
                    "problems": [],
                    "checks": [{
                        "name": "已封版可重放",
                        "ok": True,
                        "detail": "同操作号重放将返回原交付回执，不产生第二份交付",
                    }],
                    "replay": True,
                }
            return {
                "ok": False,
                "problems": ["operation_id 冲突：该操作号已被其他封版请求使用"],
                "checks": [{
                    "name": "operation_id 未冲突", "ok": False,
                    "detail": "该操作号已被其他封版请求使用",
                }],
            }
    result = _preflight_core(conn, project_id, body, subject)
    return {
        "ok": result["ok"],
        "problems": result["problems"],
        "checks": result["checks"],
    }


# ---------- 封版（唯一交付、第四灯、唯一主验收待办同一事务） ----------

def _build_manifest(
    conn: sqlite3.Connection, project_id: str, context: dict[str, Any],
    *, subject: str, work_id: str, delivery_id: str, now: str,
) -> tuple[dict[str, Any], dict[str, Any], list[tuple[str, str, str]]]:
    table_id = context["version_table_id"]
    vfields = context["version_fields"]
    vdata = _row_data(conn, table_id, context["version_id"]) or {}
    related = _snapshot_related(conn, vfields, vdata)
    delegation = _delegation_snapshot(conn, project_id, context["version_id"])
    artifact = {
        "ref": context["artifact_ref"],
        "digest": context["artifact_digest"],
        "size": context["artifact_size"],
    }
    manifest = {
        "project_id": project_id,
        "version_id": context["version_id"],
        "delivery_id": delivery_id,
        "work_id": work_id,
        "frozen_at": now,
        "frozen_by": subject,
        "source": {
            "source_commit": context["source_commit"],
            "default_line": context["default_line"],
            "base_line": context["base_line"],
        },
        "version": _normalized(vfields, vdata),
        "scope": {
            role: {
                "table_id": item["table_id"],
                "ids": item["ids"],
            }
            for role, item in related["relations"].items()
        },
        "rows": {
            role: item["rows"] for role, item in related["relations"].items()
        },
        "cases": related["cases"],
        "acceptance_minimum": (
            context["acceptance_minimum"]
            if context["acceptance_minimum"] is not None
            else sorted(related["cases"].keys())
        ),
        "promises": context["promises"] if context["promises"] is not None else [],
        "delegation": delegation,
        "prep": context["prep"],
        "artifact": artifact,
        "build_receipt": context["build_receipt"],
        "config_contract": context["config_contract"],
    }
    frozen_rows: list[tuple[str, str, str]] = [(table_id, context["version_id"], "version")]
    # 只冻结承诺/范围来源与验收清单（规格、变更单、用例）；run 与 bug 是测试事实，
    # 后两灯仍需追加执行结果与缺陷，不能冻结成不可写。
    for role, row_role in (("specs", "spec"), ("deps", "dep")):
        item = related["relations"].get(role)
        if item is None:
            continue
        for row_id in item["ids"]:
            frozen_rows.append((item["table_id"], row_id, row_role))
    case_table_id = related["table_ids"].get("cases")
    if case_table_id:
        for case_id in related["cases"]:
            frozen_rows.append((case_table_id, case_id, "case"))
    return manifest, related, frozen_rows


def seal_delivery(
    conn: sqlite3.Connection, project_id: str, body: dict[str, Any], *, caller,
    origin: str = "agent",
) -> dict[str, Any]:
    subject = require_delivery_caller(caller, project_id, "封版交付")
    _project_exists(conn, project_id)
    operation_id, expected, fingerprint, replay = _begin_operation(
        conn, project_id, body, SEAL_KEYS, "delivery.seal", "-", subject
    )
    if replay is not None:
        return replay
    version_id = body.get("version_id")
    if not isinstance(version_id, str) or not version_id.strip():
        raise WriteError("version_id 必须是非空字符串")
    version_id = version_id.strip()
    existing = _delivery_by_version(conn, project_id, version_id)
    if existing is not None:
        raise WriteError(
            f"版本 {version_id} 已封版（交付 {existing['id']}）：同一正式版不能再次交付，"
            "同号重建、换包或补签都会被拒绝；请另开正式版本",
            status=409,
        )
    if expected != 0:
        raise WriteError(
            f"版本尚未封版，expected_revision 应为 0，当前提交 {expected}", status=409
        )
    preflight = _preflight_core(conn, project_id, body, subject)
    if not preflight["ok"]:
        raise WriteError("封版预检未通过：" + "；".join(preflight["problems"]))
    context = preflight["context"]

    # 1) 第四灯：在事务内走正常版本写入口，随后才能读取冻结快照。
    table_id = context["version_table_id"]
    vfields = context["version_fields"]
    vdata = _row_data(conn, table_id, version_id) or {}
    stages = version_stage.stage_nodes(vfields) or []
    accept_field = next(
        (field for field, key in stages if key == "dev_accept"), None
    )
    test_version_field = _field_by_name(vfields, "测试版本号")
    update_values: dict[str, Any] = {}
    if accept_field is not None and vdata.get(accept_field["id"]) != "done":
        update_values[accept_field["id"]] = "done"
    if test_version_field is not None:
        current = vdata.get(test_version_field["id"])
        if not current:
            update_values[test_version_field["id"]] = f"{version_id}test"
    if update_values:
        from . import write_service

        try:
            write_service.update_row(
                conn, table_id, version_id, {"values": update_values},
                actor=caller.actor, origin=origin, key_id=caller.key_id,
                subject=subject, caller_project_id=caller.project_id,
            )
        except WriteError as exc:
            raise WriteError(f"封版不能完成第四灯：{exc}", status=getattr(exc, "status", 400)) from exc
    vdata = _row_data(conn, table_id, version_id) or {}
    if accept_field is not None and vdata.get(accept_field["id"]) != "done":
        raise WriteError("封版未完成第四灯：开发验收未置 done", status=409)

    now = _now()
    token = hashlib.sha256(f"{project_id}:{version_id}".encode("utf-8")).hexdigest()[:16]
    delivery_id = f"DL-{token}"
    work_id = f"W-dlv-{token[:12]}"
    if conn.execute("SELECT 1 FROM work_items WHERE id = ?", (work_id,)).fetchone():
        raise WriteError(f"验收待办 {work_id} 已存在，拒绝重复生成", status=409)
    manifest, related, frozen_rows = _build_manifest(
        conn, project_id, context, subject=subject, work_id=work_id,
        delivery_id=delivery_id, now=now,
    )
    from . import successor_flow

    inherited = successor_flow.inheritance_for_version(conn, project_id, version_id)
    if inherited:
        manifest["successor_inheritance"] = inherited
    manifest_digest = _sha256_bytes(_canonical(manifest).encode("utf-8"))
    artifact = manifest["artifact"]
    materials = [{
        "kind": "delivery",
        "delivery_id": delivery_id,
        "version_id": version_id,
        "manifest_digest": manifest_digest,
        "artifact_ref": artifact["ref"],
        "artifact_digest": artifact["digest"],
        "source_commit": context["source_commit"],
        "artifact_url": f"/api/agent/v3/projects/{project_id}/deliveries/{delivery_id}/artifact",
    }]
    if inherited:
        materials[0]["inherited_successor"] = inherited
    allowed_actions = ["claim", "renew", "unclaim", "checkpoint", "ask"]
    conn.execute(
        "INSERT INTO work_items"
        " (id, project_id, version_id, kind, title, summary, required_role, status,"
        "  source, materials, allowed_actions, checkpoint, priority, revision,"
        "  created_at, created_by, updated_at, updated_by)"
        " VALUES (?, ?, ?, 'work', ?, ?, 'test', 'ready', 'delivery', ?, ?, ?, 5,"
        "  1, ?, 'system', ?, 'system')",
        (
            work_id, project_id, version_id,
            f"验收 {version_id} 封版交付",
            "版本已一次封版：领取后按交付摘要核对唯一成品与验收清单。",
            _dumps(materials), _dumps(allowed_actions),
            _dumps({
                "delivery_id": delivery_id,
                "manifest_digest": manifest_digest,
                "artifact_digest": artifact["digest"],
            }),
            now, now,
        ),
    )
    conn.execute(
        "INSERT INTO work_events"
        " (work_id, kind, author_subject, author_actor, key_id, body, created_at)"
        " VALUES (?, 'created', 'system', 'system', NULL, ?, ?)",
        (
            work_id,
            _dumps({
                "source": "delivery", "delivery_id": delivery_id,
                "version_id": version_id, "manifest_digest": manifest_digest,
                "artifact_digest": artifact["digest"],
            }),
            now,
        ),
    )
    conn.execute(
        "INSERT INTO deliveries"
        " (id, project_id, version_id, status, manifest, manifest_digest,"
        "  artifact_ref, artifact_digest, artifact_size, work_id, revision,"
        "  created_at, created_by)"
        " VALUES (?, ?, ?, 'sealed', ?, ?, ?, ?, ?, ?, 1, ?, ?)",
        (
            delivery_id, project_id, version_id, _dumps(manifest), manifest_digest,
            artifact["ref"], artifact["digest"], artifact["size"], work_id,
            now, subject,
        ),
    )
    conn.execute(
        "INSERT INTO delivery_events"
        " (delivery_id, kind, subject_id, actor, body, created_at)"
        " VALUES (?, 'sealed', ?, ?, ?, ?)",
        (
            delivery_id, subject, caller.actor,
            _dumps({
                "manifest_digest": manifest_digest, "artifact_digest": artifact["digest"],
                "artifact_ref": artifact["ref"], "work_id": work_id,
                "source_commit": context["source_commit"],
            }),
            now,
        ),
    )
    for frozen_table, frozen_row, role in frozen_rows:
        conn.execute(
            "INSERT OR IGNORE INTO delivery_frozen_rows"
            " (delivery_id, table_id, row_id, role) VALUES (?, ?, ?, ?)",
            (delivery_id, frozen_table, frozen_row, role),
        )
    nodes = {
        item["name"]: item["value"] for item in _stage_map(vfields, vdata).values()
    }
    result = {
        "delivery_id": delivery_id,
        "work_id": work_id,
        "version_id": version_id,
        "status": "sealed",
        "revision": 1,
        "manifest_digest": manifest_digest,
        "artifact_ref": artifact["ref"],
        "artifact_digest": artifact["digest"],
        "source_commit": context["source_commit"],
        "nodes": nodes,
    }
    _store_operation(
        conn, project_id, operation_id, "delivery.seal", fingerprint, subject, result
    )
    return result


# ---------- 事件追加（只追加事实，不改清单） ----------

def _events(conn: sqlite3.Connection, delivery_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM delivery_events WHERE delivery_id = ? ORDER BY id", (delivery_id,)
    ).fetchall()
    return [
        {
            "id": row["id"],
            "kind": row["kind"],
            "subject_id": row["subject_id"],
            "actor": row["actor"],
            "body": _load(row["body"], {}),
            "created_at": row["created_at"],
        }
        for row in rows
    ]


def append_event(
    conn: sqlite3.Connection, project_id: str, delivery_id: str,
    body: dict[str, Any], *, caller,
) -> dict[str, Any]:
    subject = require_delivery_caller(caller, project_id, "追加交付事件")
    _project_exists(conn, project_id)
    operation_id, expected, fingerprint, replay = _begin_operation(
        conn, project_id, body, EVENT_KEYS, "delivery.event", delivery_id, subject
    )
    if replay is not None:
        return replay
    row = _delivery_row(conn, project_id, delivery_id)
    _check_revision(int(row["revision"]), expected, "交付")
    kind = body.get("kind")
    if not isinstance(kind, str) or not kind.strip():
        raise WriteError("kind 必须是非空字符串")
    kind = kind.strip()
    if kind in ("sealed", "released"):
        raise WriteError(f"事件类型「{kind}」由服务端维护，不能人工追加")
    detail = body.get("body")
    if detail is not None:
        try:
            json.dumps(detail, ensure_ascii=False)
        except (TypeError, ValueError) as exc:
            raise WriteError("body 不是可序列化的 JSON") from exc
    new_subject = body.get("new_subject")
    new_entry = body.get("new_entry")
    if kind in TRANSFER_KINDS:
        if not isinstance(new_subject, str) or not new_subject.strip():
            raise WriteError("移交必须给出 new_subject（合格的新验收主体）")
        if not isinstance(new_entry, str) or not new_entry.strip():
            raise WriteError("移交必须给出 new_entry（新主体入口）")
        new_subject = new_subject.strip()
        new_entry = new_entry.strip()
        state = init_flow._load_state(conn, project_id)
        agents = {item["id"] for item in state.get("agents") or []}
        entries = {
            item["id"]: item for item in state.get("entries") or []
        }
        if agents and new_subject not in agents:
            raise WriteError(f"移交主体不在项目名册：{new_subject}")
        entry = entries.get(new_entry)
        if entries and (entry is None or entry.get("agent_id") != new_subject):
            raise WriteError(f"移交入口 {new_entry} 不存在或不属于主体 {new_subject}")
        manifest = _load(row["manifest"], {})
        contributors = set((manifest.get("delegation") or {}).get("contributors") or [])
        if new_subject in contributors:
            raise WriteError(f"主体 {new_subject} 参与过本版开发贡献，不能接手验收")
    note = body.get("note")
    if note is not None and not isinstance(note, str):
        raise WriteError("note 必须是字符串")
    event_body: dict[str, Any] = {"detail": detail if detail is not None else {}}
    if note is not None:
        event_body["note"] = note
    if new_subject is not None:
        event_body["new_subject"] = new_subject
        event_body["new_entry"] = new_entry
    now = _now()
    cursor = conn.execute(
        "INSERT INTO delivery_events"
        " (delivery_id, kind, subject_id, actor, body, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (delivery_id, kind, subject, caller.actor, _dumps(event_body), now),
    )
    event_id = int(cursor.lastrowid)
    new_revision = int(row["revision"]) + 1
    conn.execute(
        "UPDATE deliveries SET revision = ? WHERE id = ? AND revision = ?",
        (new_revision, delivery_id, int(row["revision"])),
    )
    result = {
        "delivery_id": delivery_id,
        "event_id": event_id,
        "kind": kind,
        "revision": new_revision,
        "status": row["status"],
        "manifest_digest": row["manifest_digest"],
        "artifact_digest": row["artifact_digest"],
    }
    _store_operation(
        conn, project_id, operation_id, "delivery.event", fingerprint, subject, result
    )
    return result


# ---------- 发布：只允许提升封存原件 ----------

def release_delivery(
    conn: sqlite3.Connection, project_id: str, delivery_id: str,
    body: dict[str, Any], *, caller, origin: str = "agent",
) -> dict[str, Any]:
    subject = require_delivery_caller(caller, project_id, "发布交付")
    _project_exists(conn, project_id)
    operation_id, expected, fingerprint, replay = _begin_operation(
        conn, project_id, body, RELEASE_KEYS, "delivery.release", delivery_id, subject
    )
    if replay is not None:
        return replay
    row = _delivery_row(conn, project_id, delivery_id)
    _check_revision(int(row["revision"]), expected, "交付")
    if row["status"] != "sealed":
        raise WriteError(
            f"交付 {delivery_id} 已处于 {row['status']} 状态，不能重复发布", status=409
        )
    from . import journey_flow
    eligibility = journey_flow.delivery_eligibility_problems(conn, row)
    if eligibility:
        raise WriteError("发布被拒绝：" + "；".join(eligibility), status=409)
    stored_manifest_digest = row["manifest_digest"]
    artifact_ref = row["artifact_ref"]
    given_digest = body.get("artifact_digest")
    if given_digest is not None:
        normalized = _normalize_digest(given_digest)
        if normalized is None:
            raise WriteError("artifact_digest 格式应为 sha256:<64位十六进制>")
        if normalized != row["artifact_digest"]:
            raise WriteError(
                "发布只能提升封存原件：请求的制品摘要与封版清单不一致；"
                "二次签名或重新打包必须由新的正式版本重新验收",
                status=409,
            )
    artifact_ref = row["artifact_ref"]
    try:
        artifact_path = _resolve_artifact(artifact_ref)
    except WriteError as exc:
        raise WriteError(f"归档原件不可取用：{exc}", status=409) from exc
    if not artifact_path.is_file() or not os.access(artifact_path, os.R_OK):
        raise WriteError(f"归档原件缺失或不可读：{artifact_ref}", status=409)
    current_digest, _size = _sha256_file(artifact_path)
    if current_digest != row["artifact_digest"]:
        raise WriteError(
            "归档原件摘要已变化：发布只能提升封存成品，重新签名或打包必须开新版本",
            status=409,
        )

    version_id = row["version_id"]
    table_id, vfields = _version_table(conn, project_id)
    vdata = _row_data(conn, table_id, version_id)
    if vdata is None:
        raise WriteError(f"版本不存在：{version_id}", status=409)
    status_field = _field_by_name(vfields, "发布状态")
    if status_field is None:
        raise WriteError("版本表缺少发布状态字段", status=409)
    if vdata.get(status_field["id"]) != "planned":
        raise WriteError(
            f"版本 {version_id} 发布状态为 {vdata.get(status_field['id'])}，不能重复发布",
            status=409,
        )
    stages = _stage_map(vfields, vdata)
    unfinished = [
        f"{item['name']}={item['value']}"
        for item in stages.values()
        if item["value"] != "done"
    ]
    if unfinished:
        raise WriteError(
            "发布条件未满足：六节点未全部完成（" + "、".join(unfinished) + "）",
            status=409,
        )
    dangling = version_stage.dangling_reference_problems(
        conn, table_id, version_id, vfields, vdata
    )
    if dangling:
        raise WriteError(
            "发布条件未满足：版本范围/本版发现存在悬空引用：" + "；".join(dangling),
            status=409,
            code="dangling_reference",
        )
    found_problem = version_stage.found_bug_problem(
        conn, table_id, version_id, vfields, vdata
    )
    if found_problem:
        raise WriteError(f"发布条件未满足：{found_problem}", status=409)
    from . import successor_flow

    blockers = successor_flow.release_blockers(conn, project_id, delivery_id)
    if blockers:
        raise WriteError("发布条件未满足：" + "；".join(blockers), status=409)

    from . import write_service

    try:
        write_service.update_row(
            conn, table_id, version_id,
            {"values": {status_field["id"]: "released"}},
            actor=caller.actor, origin=origin, key_id=caller.key_id,
            subject=subject, caller_project_id=caller.project_id, internal=True,
        )
    except WriteError as exc:
        raise WriteError(f"发布被拒绝：{exc}", status=getattr(exc, "status", 400)) from exc
    now = _now()
    new_revision = int(row["revision"]) + 1
    conn.execute(
        "UPDATE deliveries SET status = 'released', revision = ?"
        " WHERE id = ? AND revision = ?",
        (new_revision, delivery_id, int(row["revision"])),
    )
    released_links = successor_flow.on_release(
        conn, project_id, delivery_id, caller=caller, origin=origin, subject=subject
    )
    conn.execute(
        "INSERT INTO delivery_events"
        " (delivery_id, kind, subject_id, actor, body, created_at)"
        " VALUES (?, 'released', ?, ?, ?, ?)",
        (
            delivery_id, subject, caller.actor,
            _dumps({
                "artifact_digest": row["artifact_digest"],
                "manifest_digest": stored_manifest_digest,
                "version_id": version_id,
                "note": body.get("note"),
            }),
            now,
        ),
    )
    result = {
        "delivery_id": delivery_id,
        "version_id": version_id,
        "status": "released",
        "revision": new_revision,
        "manifest_digest": stored_manifest_digest,
        "artifact_digest": row["artifact_digest"],
        "version_status": "released",
        "successor_links_released": released_links,
    }
    _store_operation(
        conn, project_id, operation_id, "delivery.release", fingerprint, subject, result
    )
    return result


# ---------- 只读查询与取件 ----------

def _delivery_view(row: sqlite3.Row, conn: sqlite3.Connection) -> dict[str, Any]:
    manifest = _load(row["manifest"], {})
    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "version_id": row["version_id"],
        "status": row["status"],
        "revision": int(row["revision"]),
        "manifest_digest": row["manifest_digest"],
        "artifact": {
            "ref": row["artifact_ref"],
            "digest": row["artifact_digest"],
            "size": row["artifact_size"],
            "url": (
                f"/api/agent/v3/projects/{row['project_id']}/deliveries/"
                f"{row['id']}/artifact"
            ),
        },
        "work_id": row["work_id"],
        "created_at": row["created_at"],
        "created_by": row["created_by"],
        "manifest": manifest,
        "events": _events(conn, row["id"]),
    }


def get_delivery(
    conn: sqlite3.Connection, project_id: str, delivery_id: str, caller
) -> dict[str, Any]:
    require_delivery_caller(caller, project_id, "读取交付")
    _project_exists(conn, project_id)
    return _delivery_view(_delivery_row(conn, project_id, delivery_id), conn)


def get_delivery_by_version(
    conn: sqlite3.Connection, project_id: str, version_id: str, caller
) -> dict[str, Any]:
    require_delivery_caller(caller, project_id, "读取版本交付")
    _project_exists(conn, project_id)
    row = _delivery_by_version(conn, project_id, version_id)
    if row is None:
        raise WriteError(f"版本 {version_id} 尚未封版", status=404)
    return _delivery_view(row, conn)


def read_artifact(
    conn: sqlite3.Connection, project_id: str, delivery_id: str, caller
) -> dict[str, Any]:
    require_delivery_caller(caller, project_id, "读取交付成品")
    _project_exists(conn, project_id)
    row = _delivery_row(conn, project_id, delivery_id)
    try:
        path = _resolve_artifact(row["artifact_ref"])
    except WriteError as exc:
        raise WriteError(f"归档原件不可取用：{exc}", status=409) from exc
    if not path.is_file() or not os.access(path, os.R_OK):
        raise WriteError(f"归档原件缺失或不可读：{row['artifact_ref']}", status=409)
    data = path.read_bytes()
    digest = _sha256_bytes(data)
    if digest != row["artifact_digest"]:
        raise WriteError("归档原件摘要与封版清单不一致，拒绝提供", status=409)
    return {
        "content": data,
        "digest": digest,
        "filename": path.name,
        "size": len(data),
    }


def list_deliveries(conn: sqlite3.Connection, project_id: str) -> dict[str, Any] | None:
    """人侧只读交付摘要；不返回清单全文。"""
    if conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
        return None
    rows = conn.execute(
        "SELECT id, version_id, status, manifest_digest, artifact_ref, artifact_digest,"
        " work_id, revision, created_at, created_by FROM deliveries"
        " WHERE project_id = ? ORDER BY created_at, id",
        (project_id,),
    ).fetchall()
    return {
        "project_id": project_id,
        "deliveries": [
            {
                "delivery_id": row["id"],
                "version_id": row["version_id"],
                "status": row["status"],
                "manifest_digest": row["manifest_digest"],
                "artifact_digest": row["artifact_digest"],
                "artifact_ref": row["artifact_ref"],
                "work_id": row["work_id"],
                "revision": int(row["revision"]),
                "created_at": row["created_at"],
                "created_by": row["created_by"],
            }
            for row in rows
        ],
    }


# ---------- 封版后的写入口共同约束 ----------

def _project_of_table(conn: sqlite3.Connection, table_id: str) -> str | None:
    row = conn.execute(
        "SELECT project_id FROM tables WHERE id = ?", (table_id,)
    ).fetchone()
    return row["project_id"] if row is not None else None


def _frozen_roles(conn: sqlite3.Connection, table_id: str, row_id: str) -> set[str]:
    rows = conn.execute(
        "SELECT role FROM delivery_frozen_rows WHERE table_id = ? AND row_id = ?",
        (table_id, row_id),
    ).fetchall()
    return {row["role"] for row in rows}


def validate_row_write(
    conn: sqlite3.Connection,
    table_id: str,
    row_id: str,
    fields: dict[str, sqlite3.Row],
    merged: dict[str, Any],
    previous: dict[str, Any],
    *,
    internal: bool = False,
    allow_sealed_test_runs: bool = False,
) -> None:
    """封版版本与冻结范围的所有写入口共同校验；内部系统同步（发现缺陷聚合）豁免。

    R06/103：授权测试执行命令（version.test_runs.materialize）可在封版后把
    闭合设计清单的执行记录追加到版本.测试用例；通用写不得借该放行改其他字段。
    """
    if internal:
        return
    roles = _frozen_roles(conn, table_id, row_id)
    if not roles:
        return
    if roles == {"version"} or "version" in roles:
        changed: list[sqlite3.Row] = []
        for field in fields.values():
            if merged.get(field["id"]) != previous.get(field["id"]):
                changed.append(field)
        allowed_names = set(FROZEN_TEST_FIELDS)
        if allow_sealed_test_runs:
            allowed_names.add("测试用例")
        bad = [field["name"] for field in changed if field["name"] not in allowed_names]
        if bad:
            raise WriteError(
                f"版本 {row_id} 已封版：交付范围、配置契约、验收清单、分工与开发证据只读，"
                f"不能修改 {'、'.join(bad)}；同号重建、换包、补签或退灯均被拒绝，"
                "变更请另开正式版本",
                status=409,
            )
        for field in changed:
            if previous.get(field["id"]) == "done" and merged.get(field["id"]) != "done":
                raise WriteError(
                    f"版本 {row_id} 已封版：已完成节点「{field['name']}」不得回退",
                    status=409,
                )
        return
    raise WriteError(
        f"行 {row_id} 属于已封版交付的冻结范围（{'、'.join(sorted(roles))}）：原件只读，"
        "只允许追加后两灯执行与测试事实；修改承诺或清单请另开正式版本",
        status=409,
    )


def validate_delete(conn: sqlite3.Connection, table_id: str, row_id: str) -> None:
    roles = _frozen_roles(conn, table_id, row_id)
    if roles:
        raise WriteError(
            f"行 {row_id} 属于已封版交付的冻结范围（{'、'.join(sorted(roles))}），"
            "不得删除；原件与历史证据只读",
            status=409,
        )


def reject_frozen_row(
    conn: sqlite3.Connection, table_id: str, row_id: str, action: str = "修改"
) -> None:
    roles = _frozen_roles(conn, table_id, row_id)
    if roles:
        raise WriteError(
            f"行 {row_id} 属于已封版交付的冻结范围（{'、'.join(sorted(roles))}），"
            f"不得{action}；首次封版后不得摘除交付、拆走范围或清理原件",
            status=409,
        )


def validate_table_delete(conn: sqlite3.Connection, table_id: str) -> None:
    row = conn.execute(
        "SELECT 1 FROM delivery_frozen_rows WHERE table_id = ? LIMIT 1", (table_id,)
    ).fetchone()
    if row is not None:
        raise WriteError(
            "该表承载已封版交付的冻结原件，不得删除；原件只读保留",
            status=409,
        )


def validate_project_delete(conn: sqlite3.Connection, project_id: str) -> None:
    row = conn.execute(
        "SELECT 1 FROM deliveries WHERE project_id = ? LIMIT 1", (project_id,)
    ).fetchone()
    if row is not None:
        raise WriteError(
            "项目存在已封版交付原件，不得删除；已封版事实与交付清单只读",
            status=409,
        )


def reject_version_change(conn: sqlite3.Connection, project_id: str, version_id: str) -> None:
    if _delivery_by_version(conn, project_id, version_id) is not None:
        raise WriteError(
            f"版本 {version_id} 已封版：委派快照已冻结，不能修改分工或验收主体；"
            "验收人变更只能追加移交记录",
            status=409,
        )

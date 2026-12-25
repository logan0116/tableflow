"""159-AR：同契约历史 board@8 项目的模板/计算配置语义升级机制。

只处理显式指定项目的模板/计算配置语义识别、只读预览、可校验备份、显式升级与
显式回退；不自动修改任何存量项目，不推断线上项目受影响，不替代既有契约迁移
账本/写后禁止回退约束，不重写业务对象原始字段、测试结论或历史事实。

升级只更新模板语义相关计算字段的 options（如版本表原计划完成率计算配置），
不新增/删除业务字段，不改行值/契约绑定/迁移账本；备份保存在受控元数据表
``project_template_upgrades`` 中，仅用于识别、备份与回退，不作为业务数据源。
"""

from __future__ import annotations

import copy
import hashlib
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from . import calculation, contract_binding, templates
from .errors import WriteError

TZ = timezone(timedelta(hours=8))
TEMPLATE_VERSION = "board8-current-template-v1"
LEGACY_TEMPLATE_VERSION = "board8-legacy-template-pre-dep26"
TARGET_FIELD_NAMES = (
    "独立需求已完成/总数",
    "独立需求是否完成",
    "依赖需求已完成/总数",
    "依赖需求是否完成",
    "Bug已修复/总数",
    "Bug是否清空",
)
SEMANTIC_KEYS = ("kind", "source", "where", "field_id", "aggregate", "equals", "progress")


def _now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _loads(raw: Any) -> Any:
    if raw is None:
        return None
    if not isinstance(raw, str):
        return raw
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return raw


def _sha256(value: Any) -> str:
    return hashlib.sha256(_dumps(value).encode("utf-8")).hexdigest()


def _authorized(body: dict[str, Any] | None) -> bool:
    if not isinstance(body, dict):
        return False
    for key in ("authorized", "confirm"):
        value = body.get(key)
        if value is True:
            return True
        if isinstance(value, str) and value.strip().lower() in {
            "true", "1", "yes", "authorized", "confirmed", "user_authorized", "explicit",
        }:
            return True
    auth = body.get("authorization")
    if auth is True:
        return True
    if isinstance(auth, dict) and any(
        auth.get(key) is True for key in ("authorized", "confirmed", "user_authorized", "explicit")
    ):
        return True
    if isinstance(auth, str) and auth.strip().lower() in {
        "authorized", "confirmed", "user_authorized", "explicit", "approved", "yes",
    }:
        return True
    return False


def _require_authorized(body: dict[str, Any] | None) -> None:
    if not _authorized(body):
        raise WriteError(
            "模板语义升级/回退需要明确授权：必须在请求中显式提供 authorized=true "
            "（或 authorization=confirmed 等确认标记）；不得因识别到需要升级自动执行",
            status=403,
            code="template_upgrade_unauthorized",
        )


def _project(conn: sqlite3.Connection, project_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT id, name FROM projects WHERE id = ?", (project_id,)).fetchone()
    if row is None:
        raise WriteError(f"项目不存在：{project_id}", status=404)
    return row


def _project_fields(conn: sqlite3.Connection, project_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        'SELECT f.id, f.table_id, f.name, f.type, f.options, f."order", f.visible'
        " FROM fields f JOIN tables t ON t.id = f.table_id"
        " WHERE t.project_id = ? ORDER BY f.table_id, f.\"order\", f.id",
        (project_id,),
    ).fetchall()
    out = []
    for row in rows:
        out.append({
            "id": row["id"],
            "table_id": row["table_id"],
            "name": row["name"],
            "type": row["type"],
            "options": _loads(row["options"]),
            "options_json": row["options"],
            "order": row["order"],
            "visible": row["visible"],
        })
    return out


def _snapshot(conn: sqlite3.Connection, project_id: str) -> dict[str, Any]:
    """配置/契约快照：用于预览令牌、过期检测与备份摘要。

    不包含 computed_values（重算派生缓存不应改变配置语义快照），包含契约绑定及
    write_epoch 以识别预览后的业务写入/契约变化。
    """
    tables = [
        {"id": row["id"], "name": row["name"], "order": row["order"], "kind": row["kind"]}
        for row in conn.execute(
            'SELECT id, name, "order", kind FROM tables WHERE project_id = ? ORDER BY "order", id',
            (project_id,),
        ).fetchall()
    ]
    fields = _project_fields(conn, project_id)
    binding = contract_binding.binding(conn, project_id)
    binding_snapshot = {
        "contract": binding["contract"],
        "contract_revision": binding["revision"],
        "contract_digest": binding["digest"],
        "bound_at": binding["bound_at"],
        "migration_id": binding["migration_id"],
        "write_epoch": binding["write_epoch"],
        "explicit": binding["explicit"],
    }
    payload = {
        "project_id": project_id,
        "tables": tables,
        "fields": [
            {
                "id": f["id"],
                "table_id": f["table_id"],
                "name": f["name"],
                "type": f["type"],
                "options": f["options"],
                "order": f["order"],
                "visible": f["visible"],
            }
            for f in fields
        ],
        "binding": binding_snapshot,
    }
    return payload


def _snapshot_token(conn: sqlite3.Connection, project_id: str) -> str:
    return _sha256(_snapshot(conn, project_id))


def _semantic(options: Any) -> dict[str, Any]:
    if not isinstance(options, dict):
        return {}
    return {key: options.get(key) for key in SEMANTIC_KEYS if key in options or key in SEMANTIC_KEYS}


def _remap(value: Any, id_map: dict[str, str]) -> Any:
    if isinstance(value, str):
        return id_map.get(value, value)
    if isinstance(value, list):
        return [_remap(item, id_map) for item in value]
    if isinstance(value, dict):
        return {key: _remap(item, id_map) for key, item in value.items()}
    return value


def _template_targets(conn: sqlite3.Connection, project_id: str) -> tuple[dict[str, Any], list[str]]:
    """把当前 board@8 模板语义按项目实际表/字段 id 映射成目标 options。"""
    project_tables = {
        row["name"]: row["id"]
        for row in conn.execute(
            "SELECT id, name FROM tables WHERE project_id = ?", (project_id,)
        ).fetchall()
    }
    project_fields: dict[str, dict[str, sqlite3.Row]] = {}
    for row in conn.execute(
        "SELECT f.id, f.table_id, f.name, f.type, f.options FROM fields f"
        " JOIN tables t ON t.id = f.table_id WHERE t.project_id = ?",
        (project_id,),
    ).fetchall():
        project_fields.setdefault(row["table_id"], {})[row["name"]] = row
    tpl = templates.template_board8.build_tables("bp", "bp") if hasattr(templates, "template_board8") else None
    if tpl is None:  # pragma: no cover - 兼容导入路径
        from .templates import template_board8

        tpl = template_board8.build_tables("bp", "bp")
    id_map: dict[str, str] = {}
    missing: list[str] = []
    tpl_fields: dict[str, dict[str, tuple[Any, ...]]] = {}
    for table in tpl:
        actual_tid = project_tables.get(table["name"])
        if actual_tid is None:
            missing.append(f"缺少业务表：{table['name']}")
            continue
        id_map[str(table["id"])] = actual_tid
        tpl_fields[actual_tid] = {}
        for item in table["fields"]:
            fid, name, ftype, options = item
            tpl_fields[actual_tid][name] = item
            actual_field = project_fields.get(actual_tid, {}).get(name)
            if actual_field is not None:
                id_map[str(fid)] = actual_field["id"]
    version_table = project_tables.get("版本管理")
    targets: dict[str, dict[str, Any]] = {}
    if version_table is None:
        missing.append("缺少版本管理表")
        return {"version_table_id": None, "targets": {}, "fields": {}}, missing
    for name in TARGET_FIELD_NAMES:
        tpl_item = tpl_fields.get(version_table, {}).get(name)
        actual = project_fields.get(version_table, {}).get(name)
        if tpl_item is None:
            continue
        _, _, ftype, options = tpl_item
        remapped = _remap(copy.deepcopy(options), id_map)
        targets[name] = {
            "table_id": version_table,
            "field_id": actual["id"] if actual is not None else None,
            "field_type": actual["type"] if actual is not None else None,
            "target_options": remapped,
            "target_type": ftype,
            "target_semantics": _semantic(remapped),
        }
    return {"version_table_id": version_table, "targets": targets, "fields": project_fields}, missing


def _semantics_examples() -> dict[str, Any]:
    return {
        "sample": {
            "original_total": 10,
            "dev_done": 8,
            "dev_pending": 2,
            "test_passed": 8,
            "test_failed": 2,
            "remount_counts": [0, 1, 2],
            "remounted_dev_done": True,
        },
        "legacy": {
            "policy": "开发完成/是否重挂决定完成率（旧模板）",
            "results": {"0": "8/10", "1": "7/10", "2": "6/10"},
            "display": "8/10 → 7/10（随已开发完成项重挂数量变化）",
            "formula": "旧模板按开发 done 判定，重挂/顺延后有效范围剔除已顺延对象，分子随范围变化",
        },
        "current": {
            "policy": "原计划需求开发 done 快照（BUG-v1.23.39-01：需求不再设测试状态）",
            "results": {"0": "8/10", "1": "8/10", "2": "8/10"},
            "display": "始终 8/10（不随重挂变化）",
            "formula": "原计划完成只看开发状态 done；分母恒为原计划 10 项；来源版本使用首次结论快照，不因顺延/重挂缩减",
        },
    }


def preview(conn: sqlite3.Connection, project_id: str) -> dict[str, Any]:
    """只读识别/预览/差异检查：不写业务行、配置、契约绑定或历史元数据。"""
    project = _project(conn, project_id)
    binding = contract_binding.binding(conn, project_id)
    snapshot = _snapshot(conn, project_id)
    token = _sha256(snapshot)
    base: dict[str, Any] = {
        "project": {"id": project["id"], "name": project["name"]},
        "project_id": project_id,
        "contract": binding["contract"],
        "binding": {
            "contract": binding["contract"],
            "contract_revision": binding["revision"],
            "contract_digest": binding["digest"],
            "bound_at": binding["bound_at"],
            "migration_id": binding["migration_id"],
            "write_epoch": binding["write_epoch"],
            "explicit": binding["explicit"],
        },
        "template_version": TEMPLATE_VERSION,
        "preview_token": token,
        "snapshot_hash": token,
        "read_only": True,
        "online_projects_inferred": False,
        "scope_note": (
            "只读预览仅陈述本次明确指定的项目/本地夹具实际读取事实；"
            "不推断、不宣称任何具体线上/生产项目已受影响或需要立即升级；"
            "本轮未授权且不会自动对任何存量项目执行升级。"
        ),
        "semantics_diff": _semantics_examples(),
    }
    if binding["contract"] != contract_binding.IDENTITY_CONTRACT:
        category = (
            "migrated_legacy_contract" if binding["migration_id"] else "legacy_contract"
        )
        return {
            **base,
            "category": category,
            "project_category": category,
            "status": "legacy_contract",
            "template_semantics": "legacy_contract_compat",
            "need_upgrade": False,
            "needs_upgrade": False,
            "upgrade_required": False,
            "upgrade_supported": False,
            "upgrade_applicable": False,
            "requires_manual_review": False,
            "version_table_id": None,
            "affected_fields": [],
            "unknown_fields": [],
            "differences": [],
            "reason": (
                f"当前绑定为 {binding['contract']}，属于旧契约/显式迁移兼容项目；"
                "保持原绑定、旧字段与旧语义只读兼容，不误套 board@8 当前模板升级，不静默改绑/补写"
            ),
        }
    template_info, missing_problems = _template_targets(conn, project_id)
    version_table_id = template_info.get("version_table_id")
    project_fields = template_info.get("fields") or {}
    # 版本表字段名→id（用于识别旧条件引用的开发状态字段）
    actual_field_names: dict[str, str] = {}
    if version_table_id:
        for row in conn.execute(
            "SELECT id, name FROM fields WHERE table_id = ?", (version_table_id,)
        ).fetchall():
            actual_field_names[row["name"]] = row["id"]
    # 需求表的开发/旧状态字段 id 供 legacy 识别
    object_dev_ids: set[str] = set()
    for tname in ("独立规格需求", "依赖变更需求", "缺陷"):
        trow = conn.execute(
            "SELECT id FROM tables WHERE project_id = ? AND name = ?", (project_id, tname)
        ).fetchone()
        if trow is None:
            continue
        for row in conn.execute(
            "SELECT id, name FROM fields WHERE table_id = ?", (trow["id"],)
        ).fetchall():
            if row["name"] in ("开发状态", "验收状态", "回归状态", "状态"):
                object_dev_ids.add(row["id"])
    affected: list[dict[str, Any]] = []
    unknown: list[dict[str, Any]] = []
    differences: list[dict[str, Any]] = []
    for name in TARGET_FIELD_NAMES:
        target = (template_info.get("targets") or {}).get(name)
        if target is None:
            continue
        actual = (project_fields.get(version_table_id, {}) or {}).get(name)
        if actual is None:
            unknown.append({
                "field_name": name,
                "name": name,
                "table_id": version_table_id,
                "reason": "缺少计算配置字段，无法确认模板语义（不自动补齐）",
                "source": "fields",
            })
            continue
        actual_options = _loads(actual["options"])
        target_opts = target["target_options"]
        if _semantic(actual_options) == _semantic(target_opts):
            continue
        # 识别历史旧模板配置；无法识别的差异按未知报告，不猜测/不静默覆盖。
        legacy_ok = target["field_type"] == "computed" and actual["type"] == "computed"
        if legacy_ok and isinstance(actual_options, dict):
            kind = actual_options.get("kind")
            if kind in ("ratio", "rollup"):
                # 重新按对象表状态字段判断（独立/依赖用开发状态；缺陷旧口径用旧状态/测试状态）
                cond = actual_options.get("where") if kind == "ratio" else {
                    "field_id": actual_options.get("field_id"),
                    "equals": actual_options.get("equals"),
                }
                fid = cond.get("field_id") if isinstance(cond, dict) else None
                equals = cond.get("equals") if isinstance(cond, dict) else None
                # 旧模板缺 progress，且按开发/旧状态完成值判定
                legacy_ok = (
                    "progress" not in actual_options
                    and fid in object_dev_ids
                    and equals in ("done", "accepted", "passed", "closed")
                )
                if kind == "rollup" and actual_options.get("aggregate") not in ("all", "any", "none"):
                    legacy_ok = False
                if kind == "ratio" and actual_options.get("source") is None:
                    legacy_ok = False
            else:
                legacy_ok = False
        entry = {
            "table_id": version_table_id,
            "table_name": "版本管理",
            "field_id": actual["id"],
            "field_name": name,
            "name": name,
            "type": actual["type"],
            "current_options": actual_options,
            "target_options": target_opts,
            "current_semantics": _semantic(actual_options),
            "target_semantics": target["target_semantics"],
            "source": f"fields/{actual['id']}.options",
            "reason": (
                "历史旧模板计算配置：按开发完成/旧状态判定，缺少原计划开发 done 首次结论快照口径"
                if legacy_ok
                else "当前计算配置与当前模板语义不一致且指纹未知，需人工确认"
            ),
        }
        differences.append(entry)
        if legacy_ok:
            affected.append(entry)
        else:
            unknown.append(entry)
    if missing_problems:
        status = "unknown"
        for problem in missing_problems:
            unknown.append({
                "reason": problem,
                "source": "tables/fields",
            })
    elif unknown and not affected:
        status = "unknown"
    elif unknown and affected:
        status = "partial"
    elif affected:
        status = "needs_upgrade"
    else:
        status = "current_template"
    applicable = status == "needs_upgrade"
    category = "migrated_board8" if binding["migration_id"] else "board8"
    return {
        **base,
        "category": category,
        "project_category": category,
        "status": status,
        "template_semantics": TEMPLATE_VERSION if status == "current_template" else (
            LEGACY_TEMPLATE_VERSION if status == "needs_upgrade" else "unknown"
        ),
        "need_upgrade": status in ("needs_upgrade", "unknown", "partial"),
        "needs_upgrade": status in ("needs_upgrade", "unknown", "partial"),
        "upgrade_needed": status in ("needs_upgrade", "unknown", "partial"),
        "requires_upgrade": status in ("needs_upgrade", "unknown", "partial"),
        "upgrade_required": status == "needs_upgrade",
        "upgrade_supported": True,
        "upgrade_applicable": applicable,
        "requires_manual_review": status in ("unknown", "partial"),
        "version_table_id": version_table_id,
        "affected_fields": affected,
        "unknown_fields": unknown,
        "differences": differences,
        "reason": {
            "current_template": "当前模板语义（无需升级）",
            "needs_upgrade": "同契约历史 board@8 项目使用旧模板计算配置，需要显式升级（先预览/备份）",
            "unknown": "模板配置部分匹配/未知指纹/缺失字段，如实报告差异，不猜测、不自动补齐",
            "partial": "部分字段为旧模板语义、部分配置未知，需人工确认后重新预览",
        }[status],
        "accounted_fields": [entry["field_name"] for entry in affected],
    }


def preview_payload(conn: sqlite3.Connection, project_id: str) -> dict[str, Any]:
    """兼容别名：返回只读预览结果（不包 result 壳）。"""
    return preview(conn, project_id)


def _latest_upgrade_time(conn: sqlite3.Connection, project_id: str) -> None:
    _ = project_id
    _ = conn


def prepare_backup(
    conn: sqlite3.Connection,
    project_id: str,
    body: dict[str, Any] | None,
    *,
    actor: str = "admin",
) -> dict[str, Any]:
    """显式升级前准备：校验授权/目标/契约/预览快照未过期并持久生成完整备份。"""
    body = body or {}
    _require_authorized(body)
    contract_binding.assert_not_frozen(conn, project_id)
    project = _project(conn, project_id)
    preview_data = preview(conn, project_id)
    preview_token = body.get("preview_token") or body.get("snapshot_token")
    if not preview_token or str(preview_token) != preview_data["preview_token"]:
        raise WriteError(
            "预览快照已过期或未提供有效 preview_token：项目配置/契约/写入代次可能已变化，"
            "请重新执行只读预览并确认后再备份/升级；未写入任何数据",
            status=409,
            code="preview_expired",
        )
    if preview_data["status"] == "current_template":
        raise WriteError(
            "目标项目已经是当前模板语义，无需升级/备份（幂等零写入）",
            status=409,
            code="template_current",
        )
    if not preview_data.get("upgrade_applicable"):
        raise WriteError(
            "目标项目模板配置无法确认需升级（状态=" + str(preview_data.get("status"))
            + "）；需人工确认/重新预览，不自动补齐或覆盖配置",
            status=409,
            code="template_upgrade_not_applicable",
        )
    backup_at = _now()
    fields = _project_fields(conn, project_id)
    affected_names = [
        entry["field_name"] for entry in preview_data.get("affected_fields") or []
    ]
    affected_fields = [
        {**field, "field_id": field["id"]}
        for field in fields if field["name"] in affected_names
    ]
    payload = {
        "kind": "board8_template_semantic_upgrade_backup",
        "project": {"id": project["id"], "name": project["name"]},
        "project_id": project_id,
        "contract": preview_data["contract"],
        "binding": preview_data["binding"],
        "template_version": TEMPLATE_VERSION,
        "previous_template_version": preview_data["template_semantics"],
        "preview_token": preview_token,
        "backup_at": backup_at,
        "affected_fields": affected_fields,
        "fields": fields,
        "affected_field_names": affected_names,
        "semantics_diff": preview_data["semantics_diff"],
    }
    digest = _sha256(payload)
    payload_text = _dumps(payload)
    try:
        cur = conn.execute(
            "INSERT INTO project_template_upgrades"
            " (project_id, contract, state, preview_token, before_fingerprint,"
            "  backup_payload, backup_digest, backup_at, created_by)"
            " VALUES (?, ?, 'backed_up', ?, ?, ?, ?, ?, ?)",
            (
                project_id,
                preview_data["contract"],
                preview_token,
                preview_data["preview_token"],
                payload_text,
                digest,
                backup_at,
                actor,
            ),
        )
        backup_id = int(cur.lastrowid)
        conn.execute(
            "INSERT INTO write_audit (agent_id, origin, action, target, payload, result, created_at)"
            " VALUES (?, 'human-request', 'template.upgrade.backup', ?, ?, 'success', ?)",
            (
                actor,
                f"{project_id}/{backup_id}",
                _dumps({
                    "project_id": project_id,
                    "backup_id": backup_id,
                    "backup_digest": digest,
                    "affected_fields": affected_names,
                    "authorized": True,
                }),
                backup_at,
            ),
        )
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        raise WriteError(
            "模板语义升级备份生成/校验失败，未进入升级写入，项目保持原配置与旧语义",
            status=409,
            code="template_backup_failed",
        ) from exc
    return {
        "project_id": project_id,
        "backup_id": backup_id,
        "backup_digest": digest,
        "backup_at": backup_at,
        "backup_path": None,
        "backup_storage": "project_template_upgrades",
        "preview_token": preview_token,
        "contract": preview_data["contract"],
        "project": preview_data["project"],
        "template_version": TEMPLATE_VERSION,
        "previous_template_version": preview_data["template_semantics"],
        "affected_fields": affected_fields,
        "affected_field_names": affected_names,
        "backup": payload,
        "checksum": {"algorithm": "sha256", "digest": digest},
        "state": "backed_up",
        "zero_business_writes": True,
    }


def _load_backup_row(
    conn: sqlite3.Connection, project_id: str, backup_id: int | None
) -> sqlite3.Row:
    if backup_id is None:
        row = conn.execute(
            "SELECT * FROM project_template_upgrades WHERE project_id = ?"
            " ORDER BY id DESC LIMIT 1",
            (project_id,),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT * FROM project_template_upgrades WHERE id = ? AND project_id = ?",
            (backup_id, project_id),
        ).fetchone()
    if row is None:
        raise WriteError(
            "缺少该项目的模板语义升级备份（备份不存在或不属于当前项目），拒绝猜测/恢复",
            status=404,
            code="template_backup_missing",
        )
    return row


def _verify_backup(row: sqlite3.Row, current_contract: str) -> dict[str, Any]:
    if row["contract"] != current_contract:
        raise WriteError(
            f"备份契约 {row['contract']} 与当前项目契约 {current_contract} 不匹配，拒绝",
            status=409,
            code="template_backup_mismatch",
        )
    try:
        payload = json.loads(row["backup_payload"])
    except (TypeError, ValueError) as exc:
        raise WriteError(
            "升级备份损坏/无法解析，拒绝回退或执行",
            status=409,
            code="template_backup_corrupt",
        ) from exc
    if not isinstance(payload, dict):
        raise WriteError(
            "升级备份格式损坏，拒绝回退或执行",
            status=409,
            code="template_backup_corrupt",
        )
    actual_digest = _sha256(payload)
    if actual_digest != row["backup_digest"]:
        raise WriteError(
            "升级备份摘要校验失败（可能被篡改/损坏），拒绝回退或执行",
            status=409,
            code="template_backup_corrupt",
        )
    if payload.get("project_id") != row["project_id"]:
        raise WriteError(
            "备份项目标识与当前项目不匹配，拒绝",
            status=409,
            code="template_backup_mismatch",
        )
    if payload.get("contract") != current_contract:
        raise WriteError(
            f"备份契约 {payload.get('contract')} 与当前项目契约 {current_contract} 不匹配，拒绝",
            status=409,
            code="template_backup_mismatch",
        )
    if payload.get("template_version") != TEMPLATE_VERSION:
        raise WriteError(
            "备份模板版本与当前升级机制不匹配，拒绝",
            status=409,
            code="template_backup_mismatch",
        )
    return payload


def apply_upgrade(
    conn: sqlite3.Connection,
    project_id: str,
    body: dict[str, Any] | None,
    *,
    actor: str = "admin",
) -> dict[str, Any]:
    """显式执行模板语义升级：预览未过期、备份成功且授权有效才切换配置语义。"""
    body = body or {}
    _require_authorized(body)
    contract_binding.assert_not_frozen(conn, project_id)
    project = _project(conn, project_id)
    preview_data = preview(conn, project_id)
    current_contract = preview_data["contract"]
    current_token = preview_data["preview_token"]
    backup_id = body.get("backup_id")
    if backup_id is not None:
        try:
            backup_id = int(backup_id)
        except (TypeError, ValueError) as exc:
            raise WriteError("backup_id 必须是整数", status=400) from exc
    # 已完成升级项目的重复显式执行：幂等返回，不生成新备份、不二次写业务/配置。
    latest = conn.execute(
        "SELECT * FROM project_template_upgrades WHERE project_id = ? ORDER BY id DESC LIMIT 1",
        (project_id,),
    ).fetchone()
    if (
        preview_data["status"] == "current_template"
        and latest is not None
        and latest["state"] == "applied"
        and (latest["after_fingerprint"] or "") == current_token
    ):
        return {
            "project_id": project_id,
            "state": "applied",
            "already_applied": True,
            "idempotent_replay": True,
            "backup_id": latest["id"],
            "backup_digest": latest["backup_digest"],
            "preview_token": current_token,
            "affected_fields": [],
            "zero_writes": True,
            "contract": current_contract,
            "project": preview_data["project"],
        }
    if preview_data["status"] in ("legacy_contract", "current_template"):
        if preview_data["status"] == "current_template":
            return {
                "project_id": project_id,
                "state": "current_template",
                "already_applied": True,
                "idempotent_replay": False,
                "preview_token": current_token,
                "contract": current_contract,
                "project": preview_data["project"],
                "affected_fields": [],
                "zero_writes": True,
            }
        raise WriteError(
            "旧契约/迁移兼容项目不适用 board@8 同契约模板语义升级",
            status=409,
            code="template_upgrade_not_applicable",
        )
    row = _load_backup_row(conn, project_id, backup_id)
    if row["state"] == "applied" and (row["after_fingerprint"] or "") == current_token:
        return {
            "project_id": project_id,
            "state": "applied",
            "already_applied": True,
            "idempotent_replay": True,
            "backup_id": row["id"],
            "backup_digest": row["backup_digest"],
            "preview_token": current_token,
            "affected_fields": [],
            "zero_writes": True,
            "contract": current_contract,
            "project": preview_data["project"],
        }
    if row["state"] != "backed_up":
        raise WriteError(
            f"备份 {row['id']} 当前状态为 {row['state']}，不能再次用于升级；"
            "请重新预览并生成新备份",
            status=409,
            code="template_backup_state_invalid",
        )
    payload = _verify_backup(row, current_contract)
    preview_token = body.get("preview_token") or body.get("snapshot_token")
    if not preview_token or str(preview_token) != current_token:
        raise WriteError(
            "预览快照已过期（项目配置/契约/写入代次在预览后发生变化），"
            "请重新读取、重新预览并确认；未写入任何配置/业务数据",
            status=409,
            code="preview_expired",
        )
    if payload.get("preview_token") != preview_token:
        raise WriteError(
            "备份对应的预览快照与本次升级请求不一致，拒绝升级",
            status=409,
            code="preview_expired",
        )
    if not preview_data.get("upgrade_applicable") or not preview_data.get("affected_fields"):
        raise WriteError(
            "目标项目模板配置当前不可确认升级（状态="
            + str(preview_data.get("status"))
            + "）；需人工确认/重新预览，不自动补齐或覆盖",
            status=409,
            code="template_upgrade_not_applicable",
        )
    # 备份之后项目字段/配置若发生变化，token 已经不一致；再做逐字段快照核对。
    backup_affected = {
        item["field_id"]: item for item in (payload.get("affected_fields") or [])
        if isinstance(item, dict) and item.get("field_id")
    }
    updates: list[dict[str, Any]] = []
    for entry in preview_data["affected_fields"]:
        fid = entry["field_id"]
        if fid not in backup_affected:
            raise WriteError(
                f"备份缺少受影响字段 {entry['field_name']} 的原始配置，拒绝部分升级",
                status=409,
                code="template_backup_corrupt",
            )
        updates.append(entry)
    timestamp = _now()
    try:
        for entry in updates:
            target_options = entry["target_options"]
            cur = conn.execute(
                "UPDATE fields SET options = ? WHERE id = ? AND table_id = ?",
                (_dumps(target_options), entry["field_id"], entry["table_id"]),
            )
            if cur.rowcount != 1:
                raise WriteError(
                    f"升级字段 {entry['field_name']} 失败（字段不存在或结构已变化），整事务回滚",
                    status=409,
                    code="template_upgrade_failed",
                )
        after_preview = preview(conn, project_id)
        if after_preview["status"] != "current_template":
            raise WriteError(
                "升级后复核仍存在模板语义差异/未知配置，整事务回滚："
                + str([item.get("field_name") for item in after_preview.get("differences") or []]),
                status=409,
                code="template_upgrade_failed",
            )
        version_table_id = after_preview.get("version_table_id")
        recompute_summary: dict[str, Any] = {}
        if version_table_id:
            recompute_summary = calculation.recompute_for_write(
                conn, version_table_id, actor=actor, origin="human-request"
            )
        after_token = after_preview["preview_token"]
        binding_now = contract_binding.binding(conn, project_id)
        conn.execute(
            "UPDATE project_template_upgrades"
            " SET state = 'applied', applied_at = ?, after_fingerprint = ?,"
            " applied_write_epoch = ?, note = ?"
            " WHERE id = ?",
            (
                timestamp,
                after_token,
                int(binding_now["write_epoch"]),
                "explicit template semantic upgrade",
                row["id"],
            ),
        )
        conn.execute(
            "INSERT INTO write_audit (agent_id, origin, action, target, payload, result, created_at)"
            " VALUES (?, 'human-request', 'template.upgrade.apply', ?, ?, 'success', ?)",
            (
                actor,
                f"{project_id}/{row['id']}",
                _dumps({
                    "project_id": project_id,
                    "backup_id": row["id"],
                    "backup_digest": row["backup_digest"],
                    "preview_token": preview_token,
                    "after_token": after_token,
                    "affected_fields": [entry["field_name"] for entry in updates],
                    "authorized": True,
                }),
                timestamp,
            ),
        )
        conn.commit()
    except WriteError:
        conn.rollback()
        raise
    except sqlite3.Error as exc:
        conn.rollback()
        raise WriteError(
            "模板语义升级执行失败，整事务已回滚零写入；项目保持升级前配置与旧语义",
            status=409,
            code="template_upgrade_failed",
        ) from exc
    except Exception as exc:  # noqa: BLE001 - 任何中途失败整事务回滚
        conn.rollback()
        raise WriteError(
            "模板语义升级执行失败，整事务已回滚零写入；项目保持升级前配置与旧语义",
            status=409,
            code="template_upgrade_failed",
        ) from exc
    return {
        "project_id": project_id,
        "project": {"id": project["id"], "name": project["name"]},
        "contract": current_contract,
        "state": "applied",
        "already_applied": False,
        "backup_id": row["id"],
        "backup_digest": row["backup_digest"],
        "backup_at": row["backup_at"],
        "preview_token": preview_token,
        "after_token": after_token,
        "template_version": TEMPLATE_VERSION,
        "affected_fields": [entry["field_name"] for entry in updates],
        "changed_fields": [entry["field_name"] for entry in updates],
        "recomputed": recompute_summary,
        "zero_business_row_writes": True,
        "applied_at": timestamp,
    }


def rollback_upgrade(
    conn: sqlite3.Connection,
    project_id: str,
    body: dict[str, Any] | None,
    *,
    actor: str = "admin",
) -> dict[str, Any]:
    """基于完整备份显式回退到升级前模板语义；失败整事务零写入。"""
    body = body or {}
    _require_authorized(body)
    contract_binding.assert_not_frozen(conn, project_id)
    project = _project(conn, project_id)
    binding = contract_binding.binding(conn, project_id)
    backup_id = body.get("backup_id")
    if backup_id is not None:
        try:
            backup_id = int(backup_id)
        except (TypeError, ValueError) as exc:
            raise WriteError("backup_id 必须是整数", status=400) from exc
    row = _load_backup_row(conn, project_id, backup_id)
    payload = _verify_backup(row, binding["contract"])
    if row["state"] == "rolled_back":
        return {
            "project_id": project_id,
            "project": {"id": project["id"], "name": project["name"]},
            "contract": binding["contract"],
            "state": "rolled_back",
            "already_rolled_back": True,
            "idempotent_replay": True,
            "backup_id": row["id"],
            "backup_digest": row["backup_digest"],
            "affected_fields": [],
            "zero_writes": True,
        }
    if row["state"] != "applied":
        raise WriteError(
            f"备份 {row['id']} 当前状态为 {row['state']}，未升级的项目不能回退模板语义",
            status=409,
            code="template_backup_state_invalid",
        )
    if row["applied_write_epoch"] is not None and int(binding["write_epoch"]) != int(row["applied_write_epoch"]):
        raise WriteError(
            "模板语义升级后已有新业务写入（write_epoch 已变化），不能直接回退旧模板配置；"
            "请停止写入、对账后向前修复；未写入任何配置/业务数据",
            status=409,
            code="template_upgrade_new_writes",
        )
    current_token = _snapshot_token(conn, project_id)
    if (row["after_fingerprint"] or "") != current_token:
        raise WriteError(
            "当前项目配置/契约与升级后快照不一致（可能又被修改或契约变化），"
            "不能基于旧备份直接回退；请重新核对并重新预览",
            status=409,
            code="template_config_changed",
        )
    backup_affected = [
        item for item in (payload.get("affected_fields") or [])
        if isinstance(item, dict) and item.get("field_id")
    ]
    if not backup_affected:
        raise WriteError(
            "升级备份缺少受影响字段定义，拒绝猜测默认值回退",
            status=409,
            code="template_backup_corrupt",
        )
    timestamp = _now()
    version_table_id = conn.execute(
        "SELECT id FROM tables WHERE project_id = ? AND name = ?",
        (project_id, "版本管理"),
    ).fetchone()
    try:
        for field in backup_affected:
            raw_options = field.get("options_json")
            if raw_options is None:
                raw_options = (
                    _dumps(field.get("options")) if field.get("options") is not None else None
                )
            cur = conn.execute(
                "UPDATE fields SET options = ? WHERE id = ? AND table_id = ?",
                (raw_options, field["field_id"], field["table_id"]),
            )
            if cur.rowcount != 1:
                raise WriteError(
                    f"回退字段 {field.get('name') or field['field_id']} 失败（结构已变化），整事务回滚",
                    status=409,
                    code="template_rollback_failed",
                )
        recompute_summary: dict[str, Any] = {}
        if version_table_id is not None:
            recompute_summary = calculation.recompute_for_write(
                conn, str(version_table_id["id"]), actor=actor, origin="human-request"
            )
        conn.execute(
            "UPDATE project_template_upgrades"
            " SET state = 'rolled_back', rolled_back_at = ?, note = ? WHERE id = ?",
            (timestamp, "explicit template semantic rollback", row["id"]),
        )
        conn.execute(
            "INSERT INTO write_audit (agent_id, origin, action, target, payload, result, created_at)"
            " VALUES (?, 'human-request', 'template.upgrade.rollback', ?, ?, 'success', ?)",
            (
                actor,
                f"{project_id}/{row['id']}",
                _dumps({
                    "project_id": project_id,
                    "backup_id": row["id"],
                    "backup_digest": row["backup_digest"],
                    "affected_fields": [
                        field.get("name") for field in backup_affected
                    ],
                    "authorized": True,
                }),
                timestamp,
            ),
        )
        conn.commit()
    except WriteError:
        conn.rollback()
        raise
    except sqlite3.Error as exc:
        conn.rollback()
        raise WriteError(
            "模板语义回退失败，整事务已回滚零写入；项目保持回退前配置与旧语义",
            status=409,
            code="template_rollback_failed",
        ) from exc
    except Exception as exc:  # noqa: BLE001
        conn.rollback()
        raise WriteError(
            "模板语义回退失败，整事务已回滚零写入；项目保持回退前配置与旧语义",
            status=409,
            code="template_rollback_failed",
        ) from exc
    return {
        "project_id": project_id,
        "project": {"id": project["id"], "name": project["name"]},
        "contract": binding["contract"],
        "state": "rolled_back",
        "already_rolled_back": False,
        "backup_id": row["id"],
        "backup_digest": row["backup_digest"],
        "restored_fields": [field.get("name") for field in backup_affected],
        "affected_fields": [field.get("name") for field in backup_affected],
        "recomputed": recompute_summary,
        "zero_business_row_writes": True,
        "rolled_back_at": timestamp,
    }


def list_backups(conn: sqlite3.Connection, project_id: str) -> dict[str, Any]:
    """只读列出某项目模板升级备份/升级/回退记录（不含完整备份大字段）。"""
    _project(conn, project_id)
    rows = conn.execute(
        "SELECT id, project_id, contract, state, preview_token, before_fingerprint,"
        " after_fingerprint, backup_digest, backup_at, applied_at, rolled_back_at,"
        " applied_write_epoch, created_by, note"
        " FROM project_template_upgrades WHERE project_id = ? ORDER BY id",
        (project_id,),
    ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        items.append(item)
    return {"project_id": project_id, "backups": items, "count": len(items)}


def get_backup(
    conn: sqlite3.Connection, project_id: str, backup_id: int
) -> dict[str, Any]:
    """只读读取某条备份完整内容并校验摘要。"""
    _project(conn, project_id)
    row = conn.execute(
        "SELECT * FROM project_template_upgrades WHERE id = ? AND project_id = ?",
        (backup_id, project_id),
    ).fetchone()
    if row is None:
        raise WriteError("备份不存在或不属于当前项目", status=404, code="template_backup_missing")
    payload = _verify_backup(row, row["contract"])
    return {
        **dict(row),
        "backup_payload": payload,
        "checksum_valid": True,
    }


def status(conn: sqlite3.Connection, project_id: str) -> dict[str, Any]:
    """项目模板语义当前状态与备份/升级记录摘要（只读）。"""
    preview_data = preview(conn, project_id)
    backups = list_backups(conn, project_id)
    return {
        "project_id": project_id,
        "preview": preview_data,
        "upgrade": backups["backups"][-1] if backups["backups"] else None,
        "backups": backups["backups"],
        "count": backups["count"],
    }

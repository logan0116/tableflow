#!/usr/bin/env python3
"""155 生产重建：把旧库（board@5 旧结构）作为只读快照迁移到新受管项目（board@6）。

前提：目标库已用 v1.20.25 启动并由 `provision_155_projects.py` 完成 10 个新项目
（创建项目、onboard 设备/开发测试 Agent/项目绑 Key、connect、建六表）。
本工具只处理业务数据快照：
- 字段映射：case 来源规格→来源独立需求 并补空 来源依赖需求/来源bug；ver 补 用例清单
  （从旧 run→case 回填）、关闭理由、关闭时间；忽略旧额外字段；
- bug 来源按 082 口径收口（ms_case→test；prod/review→manual；历史自动生成标题→test；
  空/未知→manual 并记录）；
- 版本：released 保持 released；dropped 保持 dropped 并补齐关闭信息；
  planned 全部转 dropped（关闭理由“155 生产重建：planned 过程稿归档”）；
- 本版发现按 bug 发现版本重建；计算字段不搬运旧缓存，按新引擎重算；
- 不迁移旧 api_keys / write_audit / project_inits / computed_values 旧缓存。

用法：
    backend/.venv/bin/python backend/scripts/migrate_155_snapshot.py \
        --old-db release/_prod-155-migration/pre-155.db \
        --new-db release/_prod-155-migration/rehearsal-new.db --dry-run
    ... --apply --backup-dir <dir> --report <json>
    ... --verify-only --report <json>
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent


def _detect_repo_root() -> Path:
    env_root = os.environ.get("LEGACY_155_REPO_ROOT")
    candidates = ([Path(env_root)] if env_root else []) + [Path("/app"), SCRIPT_DIR.parent.parent]
    for candidate in candidates:
        if (candidate / "data" / "template_board5.py").is_file():
            return candidate
    return SCRIPT_DIR.parent.parent


REPO_ROOT = _detect_repo_root()
BACKEND_DIR = REPO_ROOT / "backend"
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
if str(BACKEND_DIR / "src") not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR / "src"))

from _legacy_155 import (  # noqa: E402
    DROPPED_SNAPSHOT_REASON,
    IGNORED_OLD_FIELDS,
    LEGACY_FIELD_ALIASES,
    MIGRATION_ACTOR,
    PLANNED_DROP_REASON,
    PROJECTS,
)
from tableflow import calculation, contract_binding  # noqa: E402
from tableflow.db import connect_write, init_schema  # noqa: E402

TZ = timezone(timedelta(hours=8))
HISTORICAL_TEST_TITLE = re.compile(r"^\[v[^\]]+\] (执行结果未通过|变更回归未通过)")
TEMPLATE_FILE = REPO_ROOT / "data" / "template_board5.py"
TABLE_NAMES = ("版本管理", "独立规格需求", "依赖变更需求", "测试用例", "用例执行情况", "缺陷")
RECOMPUTE_ORDER = ("独立规格需求", "依赖变更需求", "缺陷", "测试用例", "用例执行情况", "版本管理")


def now_iso() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _load_template():
    spec = importlib.util.spec_from_file_location("template_board5", TEMPLATE_FILE)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


TEMPLATE = _load_template()


def _loads(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except (TypeError, ValueError):
        return {}


def _as_ids(value: Any) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [str(item) for item in value if item not in (None, "")]
    return [str(value)]


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return str(value[0]) if value else ""
    return str(value)


def _get_table(conn: sqlite3.Connection, project_id: str, name: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT id, name, kind, \"order\" FROM tables WHERE project_id = ? AND name = ?",
        (project_id, name),
    ).fetchone()


def _fields(conn: sqlite3.Connection, table_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT id, table_id, name, type, options, \"order\", visible FROM fields WHERE table_id = ? ORDER BY \"order\", id",
        (table_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def _field_by_name(fields: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    return next((f for f in fields if f["name"] == name), None)


def _rows(conn: sqlite3.Connection, table_id: str) -> dict[str, dict[str, Any]]:
    return {
        row["id"]: _loads(row["data"])
        for row in conn.execute("SELECT id, data FROM row_records WHERE table_id = ?", (table_id,))
    }


def _template_defs(mapping: dict[str, str]) -> list[dict[str, Any]]:
    return TEMPLATE.build_tables(mapping["table_prefix"], mapping["field_prefix"])


def _template_table(mapping: dict[str, str], name: str) -> dict[str, Any]:
    for table in _template_defs(mapping):
        if table["name"] == name:
            return table
    raise RuntimeError(f"模板缺少表：{name}")


def _check_new_project(new_conn: sqlite3.Connection, mapping: dict[str, str]) -> dict[str, Any]:
    new_id = mapping["new_id"]
    project = new_conn.execute("SELECT id, name FROM projects WHERE id = ?", (new_id,)).fetchone()
    if project is None:
        raise RuntimeError(f"新项目不存在：{new_id}（请先运行 provision_155_projects.py）")
    binding = contract_binding.binding(new_conn, new_id)
    if binding.get("contract") != contract_binding.NEW_CONTRACT:
        raise RuntimeError(f"新项目 {new_id} 未绑定 {contract_binding.NEW_CONTRACT}：{binding.get('contract')}")
    init_row = new_conn.execute(
        "SELECT managed_pilot, agents, devices, entries FROM project_inits WHERE project_id = ?", (new_id,)
    ).fetchone()
    if init_row is None or not bool(init_row["managed_pilot"]):
        raise RuntimeError(f"新项目 {new_id} 尚未完成受管 onboard（project_inits/managed_pilot）")
    def _json_list(raw: Any) -> list[Any]:
        if isinstance(raw, list):
            return raw
        if not raw:
            return []
        try:
            data = json.loads(raw)
            return data if isinstance(data, list) else []
        except (TypeError, ValueError):
            return []

    agents = _json_list(init_row["agents"])
    roles = sorted(item.get("role", "") for item in agents if isinstance(item, dict))
    if roles != ["dev", "test"]:
        raise RuntimeError(f"新项目 {new_id} Agent 角色不符合 {roles}（应为 dev/test）")
    devices = _json_list(init_row["devices"])
    entries = _json_list(init_row["entries"])
    if not devices or not entries or len(entries) != 2:
        raise RuntimeError(f"新项目 {new_id} 设备/入口未就绪（devices={len(devices or [])} entries={len(entries or [])}）")
    conn_count = 0
    try:
        conn_count = int(new_conn.execute(
            "SELECT COUNT(*) FROM init_connectivity_checks WHERE project_id = ?", (new_id,)
        ).fetchone()[0])
    except sqlite3.Error:
        pass
    return {"project": new_id, "contract": binding.get("contract"), "managed": True,
            "agents": roles, "entries": len(entries), "connectivity_checks": conn_count}


def _resolve_plan(old_conn: sqlite3.Connection, new_conn: sqlite3.Connection,
                  mapping: dict[str, str]) -> dict[str, Any]:
    old_id, new_id = mapping["old_id"], mapping["new_id"]
    meta = _check_new_project(new_conn, mapping)
    tables: dict[str, dict[str, Any]] = {}
    for name in TABLE_NAMES:
        old_t = _get_table(old_conn, old_id, name)
        new_t = _get_table(new_conn, new_id, name)
        if old_t is None:
            raise RuntimeError(f"旧项目 {old_id} 缺少表 {name}")
        if new_t is None:
            raise RuntimeError(f"新项目 {new_id} 缺少表 {name}")
        expected_fields = _template_table(mapping, name)["fields"]
        expected = {(fid, fname, ftype) for fid, fname, ftype, _options in expected_fields}
        new_fields = _fields(new_conn, new_t["id"])
        actual = {(f["id"], f["name"], f["type"]) for f in new_fields}
        if actual != expected:
            missing = sorted(expected - actual)
            extra = sorted(actual - expected)
            raise RuntimeError(
                f"新项目 {new_id} 表 {name} 字段结构与模板不一致：missing={missing[:5]} extra={extra[:5]}"
            )
        old_fields = _fields(old_conn, old_t["id"])
        new_by_name = {f["name"]: f for f in new_fields}
        old_to_new: dict[str, tuple[str, str, str]] = {}
        skipped_old_fields: list[str] = []
        for field in old_fields:
            mapped_name = LEGACY_FIELD_ALIASES.get(field["name"], field["name"])
            target = new_by_name.get(mapped_name)
            if target is not None:
                old_to_new[field["id"]] = (target["id"], target["type"], target["name"])
            elif field["name"] in IGNORED_OLD_FIELDS:
                skipped_old_fields.append(field["name"])
            else:
                raise RuntimeError(f"旧项目 {old_id} 表 {name} 字段无法映射：{field['name']}（{field['id']}）")
        new_without_old = [
            f["name"] for f in new_fields
            if not any(target[0] == f["id"] for target in old_to_new.values())
        ]
        tables[name] = {
            "old_tid": old_t["id"], "new_tid": new_t["id"],
            "old_fields": old_fields, "new_fields": new_fields,
            "old_to_new": old_to_new, "skipped_old_fields": skipped_old_fields,
            "new_fields_without_old": new_without_old,
        }
    return {"meta": meta, "tables": tables}


def _build_expected(old_conn: sqlite3.Connection, mapping: dict[str, str],
                    plan: dict[str, Any], now_text: str) -> dict[str, Any]:
    old_id, new_id = mapping["old_id"], mapping["new_id"]
    tables = plan["tables"]
    stats: dict[str, Any] = {
        "rows": {}, "stale_keys_dropped": 0, "computed_keys_dropped": 0,
        "skipped_old_fields": {}, "new_fields_without_old": {},
        "bug_sources": {}, "bug_source_blank_or_unknown": 0,
        "version_status": {"before": {}, "after": {}},
        "planned_to_dropped": 0, "dropped_close_filled": 0,
        "manifest_backfilled": 0, "manifest_nonempty": 0,
        "found_links": 0, "found_versions": 0,
        "warnings": [], "conflicts": [],
    }
    expected: dict[str, dict[str, dict[str, Any]]] = {}
    old_rows_cache: dict[str, dict[str, dict[str, Any]]] = {}
    for name in TABLE_NAMES:
        ctx = tables[name]
        old_rows_cache[name] = _rows(old_conn, ctx["old_tid"])
        stats["skipped_old_fields"][name] = ctx["skipped_old_fields"]
        stats["new_fields_without_old"][name] = ctx["new_fields_without_old"]
        out_rows: dict[str, dict[str, Any]] = {}
        for row_id, old_data in old_rows_cache[name].items():
            new_data: dict[str, Any] = {}
            for key, value in old_data.items():
                target = ctx["old_to_new"].get(key)
                if target is None:
                    stats["stale_keys_dropped"] += 1
                    continue
                nfid, ntype, _nname = target
                if ntype == "computed":
                    stats["computed_keys_dropped"] += 1
                    continue
                if nfid in new_data and new_data[nfid] != value:
                    stats["conflicts"].append(f"{name}/{row_id} 字段 {nfid} 多来源值冲突")
                    continue
                new_data[nfid] = value
            out_rows[row_id] = new_data
        expected[name] = out_rows
        stats["rows"][name] = len(out_rows)

    # bug 来源收口（082 口径；旧库空值/未知值按 manual 并记录）
    bug_ctx = tables["缺陷"]
    bug_fields_new = {f["name"]: f["id"] for f in bug_ctx["new_fields"]}
    bug_fields_old = {f["name"]: f["id"] for f in bug_ctx["old_fields"]}
    source_new_fid = bug_fields_new.get("来源")
    title_new_fid = bug_fields_new.get("标题")
    old_source_fid = bug_fields_old.get("来源")
    old_title_fid = bug_fields_old.get("标题")
    bug_sources: dict[str, int] = {}
    for row_id, new_data in expected["缺陷"].items():
        old_data = old_rows_cache["缺陷"][row_id]
        raw_source = old_data.get(old_source_fid) if old_source_fid else None
        raw_title = old_data.get(old_title_fid) if old_title_fid else new_data.get(title_new_fid)
        value = str(raw_source or "").strip()
        if value == "test":
            mapped = "test"; reason = "already_test"
        elif value == "manual":
            mapped = "manual"; reason = "already_manual"
        elif value == "ms_case":
            mapped = "test"; reason = "ms_case_to_test"
        elif HISTORICAL_TEST_TITLE.match(str(raw_title or "").strip()):
            mapped = "test"; reason = "historical_test_title_to_test"
        elif value in ("prod", "review"):
            mapped = "manual"; reason = f"{value}_to_manual"
        else:
            mapped = "manual"; reason = "blank_or_unknown_to_manual"
            stats["bug_source_blank_or_unknown"] += 1
        if source_new_fid:
            new_data[source_new_fid] = mapped
        bug_sources[f"{value or '<空>'}->{mapped}"] = bug_sources.get(f"{value or '<空>'}->{mapped}", 0) + 1
        if reason == "blank_or_unknown_to_manual":
            stats["warnings"].append(f"缺陷 {row_id} 来源为空/未知，快照按 manual 收口")
    stats["bug_sources"] = bug_sources

    # 版本状态快照 + 用例清单回填
    ver_ctx = tables["版本管理"]
    ver_new_by_name = {f["name"]: f["id"] for f in ver_ctx["new_fields"]}
    ver_old_by_name = {f["name"]: f["id"] for f in ver_ctx["old_fields"]}
    status_fid = ver_new_by_name.get("发布状态")
    reason_fid = ver_new_by_name.get("关闭理由")
    closed_at_fid = ver_new_by_name.get("关闭时间")
    manifest_fid = ver_new_by_name.get("用例清单")
    old_status_fid = ver_old_by_name.get("发布状态")
    old_runs_fid = ver_old_by_name.get("测试用例")
    for name in ("发布状态", "关闭理由", "关闭时间", "用例清单"):
        if ver_new_by_name.get(name) is None:
            raise RuntimeError(f"新版本表缺少字段：{name}")

    run_ctx = tables["用例执行情况"]
    run_old_by_name = {f["name"]: f["id"] for f in run_ctx["old_fields"]}
    run_case_no_fid = run_old_by_name.get("用例号")
    run_case_fid = run_old_by_name.get("用例")
    old_case_ids = set(old_rows_cache["测试用例"])
    old_runs = old_rows_cache["用例执行情况"]
    for row_id, new_data in expected["版本管理"].items():
        old_data = old_rows_cache["版本管理"][row_id]
        status = _text(new_data.get(status_fid)) if status_fid else ""
        stats["version_status"]["before"][status] = stats["version_status"]["before"].get(status, 0) + 1
        if status == "planned":
            new_data[status_fid] = "dropped"
            new_data[reason_fid] = PLANNED_DROP_REASON
            new_data[closed_at_fid] = now_text
            stats["planned_to_dropped"] += 1
            stats["dropped_close_filled"] += 1
        elif status == "dropped":
            if not _text(new_data.get(reason_fid)):
                new_data[reason_fid] = DROPPED_SNAPSHOT_REASON
                stats["dropped_close_filled"] += 1
            if not _text(new_data.get(closed_at_fid)):
                new_data[closed_at_fid] = now_text
                stats["dropped_close_filled"] += 1
        elif status == "released":
            pass
        else:
            stats["warnings"].append(f"版本 {row_id} 发布状态未知：{status!r}，按快照保留")
        # 用例清单回填（旧版本无该字段，从旧 run 清单回填）
        if not _as_ids(new_data.get(manifest_fid)):
            run_ids = _as_ids(old_data.get(old_runs_fid)) if old_runs_fid else []
            mapped_cases: list[str] = []
            for run_id in run_ids:
                run_data = old_runs.get(run_id) or {}
                case_no = ""
                if run_case_fid and run_data:
                    case_no = _text(run_data.get(run_case_fid))
                if not case_no and run_case_no_fid and run_data:
                    case_no = _text(run_data.get(run_case_no_fid))
                if not case_no and "--" in run_id:
                    case_no = run_id.split("--", 1)[1]
                if case_no and case_no in old_case_ids and case_no not in mapped_cases:
                    mapped_cases.append(case_no)
            if mapped_cases:
                new_data[manifest_fid] = mapped_cases
                stats["manifest_backfilled"] += 1
        if _as_ids(new_data.get(manifest_fid)):
            stats["manifest_nonempty"] += 1
        after = _text(new_data.get(status_fid))
        stats["version_status"]["after"][after] = stats["version_status"]["after"].get(after, 0) + 1

    # 本版发现：按 bug 发现版本号关系重建
    found_fid = ver_new_by_name.get("本版发现")
    old_bug_found_fid = bug_fields_old.get("发现版本号")
    old_ver_ids = set(expected["版本管理"])
    found_map: dict[str, list[str]] = {}
    for bug_id, old_data in old_rows_cache["缺陷"].items():
        if not old_bug_found_fid:
            break
        for ver_id in _as_ids(old_data.get(old_bug_found_fid)):
            if ver_id in old_ver_ids:
                found_map.setdefault(ver_id, []).append(bug_id)
            else:
                stats["warnings"].append(f"缺陷 {bug_id} 发现版本号指向不存在的版本：{ver_id}")
    if found_fid:
        for row_id, new_data in expected["版本管理"].items():
            ids = sorted(set(found_map.get(row_id, [])))
            new_data[found_fid] = ids
            if ids:
                stats["found_versions"] += 1
                stats["found_links"] += len(ids)
    else:
        stats["warnings"].append("新版本表缺少 本版发现 字段，无法重建发现关系")

    # 关系悬空检查（仅报告，不阻断历史快照）
    for name in TABLE_NAMES:
        template_table = _template_table(mapping, name)
        rel_fields = []
        for fid, fname, ftype, options in template_table["fields"]:
            if ftype == "relation" and isinstance(options, dict) and options.get("table_id"):
                target_table_id = options["table_id"]
                target_name = next((n for n in TABLE_NAMES
                                    if _template_table(mapping, n)["id"] == target_table_id), None)
                if target_name:
                    rel_fields.append((fname, target_name))
        for row_id, new_data in expected[name].items():
            for fname, target_name in rel_fields:
                tfield = next((f for f in template_table["fields"] if f[1] == fname), None)
                if not tfield:
                    continue
                nfid = tfield[0]
                for ref in _as_ids(new_data.get(nfid)):
                    if ref not in expected[target_name]:
                        stats["warnings"].append(f"{name}/{row_id}.{fname} 引用不存在的 {target_name}/{ref}")

    return {"expected": expected, "stats": stats, "old_rows": old_rows_cache}


def _backup_db(new_db: Path, backup_dir: Path) -> dict[str, Any]:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(TZ).strftime("%Y%m%d-%H%M%S")
    target = backup_dir / f"pre-155-snapshot-{stamp}.db"
    src = sqlite3.connect(str(new_db))
    dst = sqlite3.connect(str(target))
    try:
        src.backup(dst)
        check = dst.execute("PRAGMA integrity_check").fetchone()[0]
        if check != "ok":
            raise RuntimeError(f"新库备份完整性检查失败：{check}")
    finally:
        dst.close()
        src.close()
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    os.chmod(target, 0o600)
    return {"path": str(target), "size": target.stat().st_size, "sha256": digest, "integrity": "ok"}


def _target_rows(conn: sqlite3.Connection, plan: dict[str, Any], name: str) -> dict[str, dict[str, Any]]:
    return _rows(conn, plan["tables"][name]["new_tid"])


def _compare_rows(existing: dict[str, dict[str, Any]], expected: dict[str, dict[str, Any]]) -> dict[str, Any]:
    missing = sorted(set(expected) - set(existing))
    extra = sorted(set(existing) - set(expected))
    changed = sorted(rid for rid in expected if rid in existing and existing[rid] != expected[rid])
    return {"missing": missing[:10], "missing_count": len(missing),
            "extra": extra[:10], "extra_count": len(extra),
            "changed": changed[:10], "changed_count": len(changed),
            "equal": not missing and not extra and not changed}


def _reuse_existing_closed_at(new_conn: sqlite3.Connection, plan: dict[str, Any],
                              built: dict[str, Any]) -> None:
    """幂等/回读：已迁移的 dropped 行沿用既有 关闭时间，避免每次重跑时间戳漂移。"""
    ver_ctx = plan["tables"]["版本管理"]
    closed_fid = next((f["id"] for f in ver_ctx["new_fields"] if f["name"] == "关闭时间"), None)
    if not closed_fid:
        return
    existing = _rows(new_conn, ver_ctx["new_tid"])
    for row_id, expected_data in built["expected"]["版本管理"].items():
        old = existing.get(row_id)
        if old and expected_data.get(closed_fid) and old.get(closed_fid):
            expected_data[closed_fid] = old[closed_fid]


def _apply_project(new_db: Path, old_conn: sqlite3.Connection, mapping: dict[str, str],
                   plan: dict[str, Any], built: dict[str, Any], *, replace: bool,
                   now_text: str) -> dict[str, Any]:
    expected = built["expected"]
    stats = built["stats"]
    new_conn = connect_write(new_db)
    try:
        init_schema(new_conn)
        for name in TABLE_NAMES:
            existing = _target_rows(new_conn, plan, name)
            if existing:
                cmp = _compare_rows(existing, expected[name])
                if not cmp["equal"]:
                    if not replace:
                        raise RuntimeError(
                            f"{mapping['new_id']}/{name} 目标表非空且与预期不符（changed={cmp['changed_count']} "
                            f"missing={cmp['missing_count']} extra={cmp['extra_count']}）；如需重放请显式 --replace"
                        )
        all_existing = {name: _target_rows(new_conn, plan, name) for name in TABLE_NAMES}
        if not replace and all(
            _compare_rows(all_existing[name], expected[name])["equal"] for name in TABLE_NAMES
        ):
            return {"inserted_rows": 0, "skipped_tables": len(TABLE_NAMES),
                    "recomputed": {}, "idempotent_skipped": True}
        if replace:
            tids = [plan["tables"][name]["new_tid"] for name in TABLE_NAMES]
            marks = ",".join("?" for _ in tids)
            new_conn.execute(f"DELETE FROM computed_values WHERE table_id IN ({marks})", tids)
            new_conn.execute(f"DELETE FROM row_records WHERE table_id IN ({marks})", tids)
            try:
                new_conn.execute(f"DELETE FROM business_changes WHERE table_id IN ({marks})", tids)
            except sqlite3.Error:
                pass
            new_conn.commit()

        inserted = 0
        skipped_tables = 0
        for name in TABLE_NAMES:
            existing = _target_rows(new_conn, plan, name)
            cmp = _compare_rows(existing, expected[name])
            if cmp["equal"] and existing:
                skipped_tables += 1
                continue
            tid = plan["tables"][name]["new_tid"]
            for row_id, data in expected[name].items():
                if row_id in existing:
                    continue
                new_conn.execute(
                    "INSERT INTO row_records (id, table_id, data) VALUES (?, ?, ?)",
                    (row_id, tid, json.dumps(data, ensure_ascii=False)),
                )
                inserted += 1
            new_conn.commit()

        # 计算字段重算（不搬运旧缓存）
        recomputed: dict[str, Any] = {}
        for name in RECOMPUTE_ORDER:
            tid = plan["tables"][name]["new_tid"]
            result = calculation.recompute_table(
                new_conn, tid, actor=MIGRATION_ACTOR, origin="seed",
                reason="155 生产重建快照重算",
            )
            recomputed[name] = result
        new_conn.commit()

        # 迁移审计摘要（不含任何凭据）
        summary_payload = {
            "old_id": mapping["old_id"], "new_id": mapping["new_id"],
            "rows": stats["rows"], "planned_to_dropped": stats["planned_to_dropped"],
            "manifest_backfilled": stats["manifest_backfilled"],
            "found_links": stats["found_links"],
            "stale_keys_dropped": stats["stale_keys_dropped"],
            "computed_keys_dropped": stats["computed_keys_dropped"],
            "bug_sources": stats["bug_sources"],
            "skipped_old_fields": stats["skipped_old_fields"],
        }
        new_conn.execute(
            "INSERT INTO write_audit (agent_id, origin, action, target, payload, result, error, created_at, key_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)",
            (
                MIGRATION_ACTOR, "seed", "migration.snapshot155", mapping["new_id"],
                json.dumps(summary_payload, ensure_ascii=False), "success", None, now_text,
            ),
        )
        new_conn.commit()
        return {"inserted_rows": inserted, "skipped_tables": skipped_tables,
                "recomputed": recomputed}
    except Exception:
        new_conn.rollback()
        raise
    finally:
        new_conn.close()


def _verify_project(old_conn: sqlite3.Connection, new_conn: sqlite3.Connection,
                    mapping: dict[str, str], plan: dict[str, Any], built: dict[str, Any]) -> dict[str, Any]:
    expected = built["expected"]
    stats = built["stats"]
    problems: list[str] = []
    tables_report: dict[str, Any] = {}
    for name in TABLE_NAMES:
        new_rows = _target_rows(new_conn, plan, name)
        cmp = _compare_rows(new_rows, expected[name])
        tables_report[name] = {
            "old_rows": len(expected[name]), "new_rows": len(new_rows), **cmp,
        }
        if cmp["missing_count"] or cmp["changed_count"]:
            problems.append(f"{name} 缺失 {cmp['missing_count']} 行 / 不一致 {cmp['changed_count']} 行")
    # 版本状态核对
    ver_new_fields = {f["name"]: f["id"] for f in plan["tables"]["版本管理"]["new_fields"]}
    new_ver_rows = _target_rows(new_conn, plan, "版本管理")
    status_fid = ver_new_fields["发布状态"]
    after_counts: dict[str, int] = {}
    dropped_missing_close = []
    reason_fid = ver_new_fields["关闭理由"]
    closed_at_fid = ver_new_fields["关闭时间"]
    for rid, data in new_ver_rows.items():
        st = _text(data.get(status_fid))
        after_counts[st] = after_counts.get(st, 0) + 1
        if st == "dropped" and (not _text(data.get(reason_fid)) or not _text(data.get(closed_at_fid))):
            dropped_missing_close.append(rid)
    before = stats["version_status"]["before"]
    if after_counts.get("planned", 0) != 0:
        problems.append(f"新库仍有 {after_counts.get('planned')} 个 planned 版本")
    if after_counts.get("released", 0) != before.get("released", 0):
        problems.append(f"released 数量不一致：旧 {before.get('released', 0)} 新 {after_counts.get('released', 0)}")
    expected_dropped = before.get("dropped", 0) + before.get("planned", 0)
    if after_counts.get("dropped", 0) != expected_dropped:
        problems.append(f"dropped 数量不一致：期望 {expected_dropped} 新 {after_counts.get('dropped', 0)}")
    if dropped_missing_close:
        problems.append(f"dropped 版本缺关闭理由/时间：{dropped_missing_close[:5]}")
    # bug 来源核对
    bug_new_fields = {f["name"]: f["id"] for f in plan["tables"]["缺陷"]["new_fields"]}
    source_fid = bug_new_fields["来源"]
    source_counts: dict[str, int] = {}
    bad_sources = []
    for rid, data in _target_rows(new_conn, plan, "缺陷").items():
        val = _text(data.get(source_fid))
        source_counts[val] = source_counts.get(val, 0) + 1
        if val not in ("test", "manual"):
            bad_sources.append((rid, val))
    if bad_sources:
        problems.append(f"缺陷来源未收口：{bad_sources[:5]}")
    # 本版发现核对
    found_fid = ver_new_fields.get("本版发现")
    after_found_links = 0
    if found_fid:
        for data in new_ver_rows.values():
            after_found_links += len(_as_ids(data.get(found_fid)))
    if after_found_links != stats["found_links"]:
        problems.append(f"本版发现关系数不一致：期望 {stats['found_links']} 新 {after_found_links}")
    # 用例清单核对
    manifest_fid = ver_new_fields["用例清单"]
    after_manifest_nonempty = sum(1 for d in new_ver_rows.values() if _as_ids(d.get(manifest_fid)))
    if after_manifest_nonempty != stats["manifest_nonempty"]:
        problems.append(f"用例清单非空版本数不一致：期望 {stats['manifest_nonempty']} 新 {after_manifest_nonempty}")
    # 计算值核对（新旧同名计算字段，仅报告差异）
    computed_cmp: dict[str, Any] = {"common_fields": [], "matched": 0, "mismatched": 0, "samples": []}
    old_cv_rows = old_conn.execute(
        "SELECT cv.table_id, cv.row_id, cv.field_id, cv.value, f.name AS field_name"
        " FROM computed_values cv JOIN fields f ON f.table_id = cv.table_id AND f.id = cv.field_id"
    ).fetchall()
    new_cv_rows = new_conn.execute(
        "SELECT cv.table_id, cv.row_id, cv.field_id, cv.value, f.name AS field_name"
        " FROM computed_values cv JOIN fields f ON f.table_id = cv.table_id AND f.id = cv.field_id"
    ).fetchall()
    old_tids = {ctx["old_tid"]: name for name, ctx in plan["tables"].items()}
    new_tids = {ctx["new_tid"]: name for name, ctx in plan["tables"].items()}
    old_cv = {}
    for row in old_cv_rows:
        name = old_tids.get(row["table_id"])
        if name:
            old_cv[(name, row["row_id"], row["field_name"])] = _decode(row["value"])
    new_cv = {}
    for row in new_cv_rows:
        name = new_tids.get(row["table_id"])
        if name:
            new_cv[(name, row["row_id"], row["field_name"])] = _decode(row["value"])
    common = sorted(set(item[2] for item in old_cv) & set(item[2] for item in new_cv))
    computed_cmp["common_fields"] = common
    for name in TABLE_NAMES:
        common_old = {k[2] for k in old_cv if k[0] == name} & {k[2] for k in new_cv if k[0] == name}
        for field_name in sorted(common_old):
            for rid in expected[name]:
                old_val = old_cv.get((name, rid, field_name))
                new_val = new_cv.get((name, rid, field_name))
                if old_val == new_val:
                    computed_cmp["matched"] += 1
                else:
                    computed_cmp["mismatched"] += 1
                    if len(computed_cmp["samples"]) < 8:
                        computed_cmp["samples"].append(
                            {"table": name, "row": rid, "field": field_name, "old": old_val, "new": new_val}
                        )
    # 新字段结构/初始化/旧 Key 不迁移
    meta = plan["meta"]
    audit_rows = new_conn.execute(
        "SELECT COUNT(*) FROM write_audit WHERE agent_id = ? AND action = 'migration.snapshot155' AND target = ?",
        (MIGRATION_ACTOR, mapping["new_id"]),
    ).fetchone()[0]
    computed_values_count = 0
    try:
        computed_values_count = int(new_conn.execute(
            "SELECT COUNT(*) FROM computed_values WHERE table_id IN (%s)"
            % ",".join("?" for _ in TABLE_NAMES),
            [plan["tables"][name]["new_tid"] for name in TABLE_NAMES],
        ).fetchone()[0])
    except sqlite3.Error:
        pass
    result = {
        "old_id": mapping["old_id"], "new_id": mapping["new_id"],
        "ok": not problems,
        "problems": problems,
        "meta": meta,
        "tables": tables_report,
        "version_status": {"old": before, "new": after_counts},
        "dropped_missing_close": len(dropped_missing_close),
        "bug_source_counts": source_counts,
        "bug_source_mapping": stats["bug_sources"],
        "found_links": after_found_links,
        "manifest_nonempty": after_manifest_nonempty,
        "planned_to_dropped": stats["planned_to_dropped"],
        "computed": computed_cmp,
        "computed_values_rows": computed_values_count,
        "migration_audit_rows": audit_rows,
        "stale_keys_dropped": stats["stale_keys_dropped"],
        "computed_keys_dropped": stats["computed_keys_dropped"],
        "warnings_count": len(stats["warnings"]),
        "warnings_sample": stats["warnings"][:10],
    }
    return result


def _decode(raw: Any) -> Any:
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return raw


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="155 旧库→新受管项目只读快照迁移")
    parser.add_argument("--old-db", type=Path, required=True)
    parser.add_argument("--new-db", type=Path, required=True)
    parser.add_argument("--project", action="append", default=[], help="旧项目 id（可重复；默认全部 10 个）")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--replace", action="store_true", help="apply 时清空目标项目业务行后重放（仅重建/复演用）")
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--backup-dir", type=Path, default=None)
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args(argv)

    if not args.old_db.is_file():
        parser.error(f"旧库不存在：{args.old_db}")
    if not args.new_db.is_file():
        parser.error(f"新库不存在：{args.new_db}（请先运行 provision/init-db）")
    if args.replace and not args.apply:
        parser.error("--replace 只能与 --apply 一起使用")

    mappings = [p for p in PROJECTS if not args.project or p["old_id"] in set(args.project)]
    if not mappings:
        parser.error("未匹配任何项目")

    now_text = now_iso()
    old_conn = sqlite3.connect(f"file:{args.old_db}?mode=ro", uri=True)
    old_conn.row_factory = sqlite3.Row
    new_read = connect_write(args.new_db)
    init_schema(new_read)
    new_read.close()
    new_conn = sqlite3.connect(str(args.new_db))
    new_conn.row_factory = sqlite3.Row
    try:
        old_integrity = old_conn.execute("PRAGMA integrity_check").fetchone()[0]
        if old_integrity != "ok":
            raise RuntimeError(f"旧库完整性检查失败：{old_integrity}")
        dry_run = not args.apply and not args.verify_only
        mode = "verify-only" if args.verify_only else ("apply" if args.apply else "dry-run")
        report: dict[str, Any] = {
            "action": "migrate-155-snapshot", "mode": mode, "timestamp": now_text,
            "old_db": str(args.old_db), "new_db": str(args.new_db),
            "projects": [], "success": 0, "failed": 0,
        }
        backup_info = None
        if args.apply and not args.verify_only:
            backup_dir = args.backup_dir or (args.new_db.parent / "backups")
            backup_info = _backup_db(args.new_db, backup_dir)
            report["backup"] = backup_info
        for mapping in mappings:
            item: dict[str, Any] = {"old_id": mapping["old_id"], "new_id": mapping["new_id"]}
            try:
                plan = _resolve_plan(old_conn, new_conn, mapping)
                built = _build_expected(old_conn, mapping, plan, now_text)
                _reuse_existing_closed_at(new_conn, plan, built)
                item["stats"] = {
                    "rows": built["stats"]["rows"],
                    "planned_to_dropped": built["stats"]["planned_to_dropped"],
                    "dropped_close_filled": built["stats"]["dropped_close_filled"],
                    "manifest_backfilled": built["stats"]["manifest_backfilled"],
                    "manifest_nonempty": built["stats"]["manifest_nonempty"],
                    "found_links": built["stats"]["found_links"],
                    "bug_sources": built["stats"]["bug_sources"],
                    "bug_source_blank_or_unknown": built["stats"]["bug_source_blank_or_unknown"],
                    "version_status_before": built["stats"]["version_status"]["before"],
                    "version_status_after": built["stats"]["version_status"]["after"],
                    "stale_keys_dropped": built["stats"]["stale_keys_dropped"],
                    "computed_keys_dropped": built["stats"]["computed_keys_dropped"],
                    "skipped_old_fields": built["stats"]["skipped_old_fields"],
                    "warnings_count": len(built["stats"]["warnings"]),
                }
                item["warnings_sample"] = built["stats"]["warnings"][:10]
                if dry_run:
                    checks = {}
                    for name in TABLE_NAMES:
                        existing = _target_rows(new_conn, plan, name)
                        if existing:
                            checks[name] = _compare_rows(existing, built["expected"][name])
                    item["target_state"] = "empty" if not checks else ("identical" if all(
                        c["equal"] for c in checks.values()) else "non-empty-diff")
                    item["target_checks"] = {k: {"equal": v["equal"], "changed": v["changed_count"],
                                                  "missing": v["missing_count"], "extra": v["extra_count"]}
                                             for k, v in checks.items()}
                    item["result"] = "preview"
                elif args.verify_only:
                    verify = _verify_project(old_conn, new_conn, mapping, plan, built)
                    item["verify"] = verify
                    item["result"] = "success" if verify["ok"] else "failed"
                else:
                    applied = _apply_project(
                        args.new_db, old_conn, mapping, plan, built,
                        replace=bool(args.replace), now_text=now_text,
                    )
                    new_conn.close()
                    new_conn = sqlite3.connect(str(args.new_db))
                    new_conn.row_factory = sqlite3.Row
                    verify = _verify_project(old_conn, new_conn, mapping, plan, built)
                    item["apply"] = applied
                    item["verify"] = verify
                    item["result"] = "success" if verify["ok"] else "failed"
            except Exception as exc:  # noqa: BLE001
                item["result"] = "failed"
                item["error"] = str(exc)[:600]
            report["projects"].append(item)
            if item["result"] == "failed":
                report["failed"] += 1
            else:
                report["success"] += 1
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({
            "action": report["action"], "mode": report["mode"],
            "success": report["success"], "failed": report["failed"],
            "backup": report.get("backup", {}).get("path") if report.get("backup") else None,
        }, ensure_ascii=False))
        for item in report["projects"]:
            extra = ""
            if item.get("error"):
                extra = f" error={item['error'][:180]}"
            elif item.get("verify"):
                v = item["verify"]
                extra = (f" rows={sum(t['new_rows'] for t in v['tables'].values())}"
                         f" versions={v['version_status']['new']}"
                         f" computed_mismatch={v['computed']['mismatched']}"
                         f" warnings={v['warnings_count']}")
            print(f"- {item['old_id']} -> {item['new_id']}: {item['result']}{extra}")
        return 0 if report["failed"] == 0 else 1
    finally:
        old_conn.close()
        try:
            new_conn.close()
        except Exception:  # noqa: BLE001
            pass


if __name__ == "__main__":
    raise SystemExit(main())

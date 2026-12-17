#!/usr/bin/env python3
"""088：用例来源字段与版本用例清单迁移（幂等，直接 SQLite）。

迁移内容（按项目）：
1. 用例来源：旧 ``来源规格`` 改名为 ``来源独立需求``（保留字段 id 与值）；
   若新字段与旧桥接字段同时存在，合并旧值到新字段，并移除旧字段。
2. 补齐用例 ``来源依赖需求``（relation→dep）与 ``来源bug``（relation→bug）。
3. 补齐版本 ``用例清单``（relation→case）。
4. 旧版本 ``用例清单`` 为空且存在 ``测试用例``（run 清单）时，按 run→case 回填；
   已有用例清单不覆盖。
5. 默认移除旧 ``来源规格`` 桥接字段（``--keep-legacy-bridge`` 可保留并镜像，
   仅用于尚未部署新后端的过渡期）。

用法：
    python3 backend/scripts/migrate_case_fields_088.py --db /data/tableflow.db --project tableflow2 --dry-run
    python3 backend/scripts/migrate_case_fields_088.py --db /data/tableflow.db --project tableflow2 --apply
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

TZ = timezone(timedelta(hours=8))


def _loads(raw) -> dict:
    if not raw:
        return {}
    if isinstance(raw, dict):
        return raw
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except (TypeError, ValueError):
        return {}


def _list(value) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [str(v) for v in value if v not in (None, "")]
    return [str(value)]


def _fields(conn: sqlite3.Connection, table_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        'SELECT * FROM fields WHERE table_id = ? ORDER BY "order", id', (table_id,)
    ).fetchall()


def _field_by_name(fields: list[sqlite3.Row], name: str) -> sqlite3.Row | None:
    for field in fields:
        if field["name"] == name:
            return field
    return None


def _table_map(conn: sqlite3.Connection, project_id: str) -> dict[str, str]:
    rows = conn.execute("SELECT id FROM tables WHERE project_id = ?", (project_id,)).fetchall()
    return {str(row["id"]).rsplit("-", 1)[-1]: row["id"] for row in rows}


def _relation_options(
    conn: sqlite3.Connection,
    target_table_id: str,
    display_name: str,
    status_name: str | None = None,
) -> dict:
    target_fields = _fields(conn, target_table_id)
    display = _field_by_name(target_fields, display_name)
    if display is None:
        # 取目标表第一个 text 字段做展示列
        display = next((f for f in target_fields if f["type"] == "text"), None)
    if display is None:
        raise RuntimeError(f"目标表 {target_table_id} 没有可用的展示字段")
    options: dict = {
        "table_id": target_table_id,
        "display_field": display["id"],
        "constraints": {"relation_must_exist": True},
    }
    if status_name:
        status = _field_by_name(target_fields, status_name)
        if status is not None:
            options["status_field"] = status["id"]
    return options


def _new_field_id(conn: sqlite3.Connection, table_id: str, stem: str) -> str:
    prefix = table_id.rsplit("-", 1)[0] if "-" in table_id else table_id
    base = f"{prefix}-{stem}"
    existing = {row[0] for row in conn.execute("SELECT id FROM fields")}
    candidate = base
    n = 2
    while candidate in existing:
        candidate = f"{base}-{n}"
        n += 1
    return candidate


def _backup(db_path: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(TZ).strftime("%Y%m%d-%H%M%S")
    target = backup_dir / f"case-fields-088-{stamp}.db"
    src = sqlite3.connect(str(db_path))
    dst = sqlite3.connect(str(target))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return target


def _migrate_project(conn: sqlite3.Connection, project_id: str, *, keep_legacy: bool) -> dict:
    tables = _table_map(conn, project_id)
    plan: dict = {
        "project": project_id, "actions": [], "warnings": [], "conflicts": [],
        "counts": {"backfilled_versions": 0, "merged_cases": 0, "added_fields": 0},
    }
    if "case" not in tables or "ver" not in tables:
        plan["warnings"].append("项目缺少case或ver表，跳过")
        return plan
    case_id, ver_id = tables["case"], tables["ver"]
    case_fields = _fields(conn, case_id)
    ver_fields = _fields(conn, ver_id)
    case_rows = {
        row["id"]: _loads(row["data"])
        for row in conn.execute("SELECT id, data FROM row_records WHERE table_id = ?", (case_id,))
    }
    ver_rows = {
        row["id"]: _loads(row["data"])
        for row in conn.execute("SELECT id, data FROM row_records WHERE table_id = ?", (ver_id,))
    }

    legacy = _field_by_name(case_fields, "来源规格")
    new_indep = _field_by_name(case_fields, "来源独立需求")

    # 1) 来源规格 → 来源独立需求（改名或合并后移除）
    if new_indep is None and legacy is not None:
        plan["actions"].append({"op": "rename_field", "field_id": legacy["id"],
                                "from": "来源规格", "to": "来源独立需求"})
        new_indep_id = legacy["id"]
        new_indep_name = "来源独立需求"
        legacy_id = None
    elif new_indep is not None and legacy is not None:
        new_indep_id = new_indep["id"]
        new_indep_name = "来源独立需求"
        legacy_id = legacy["id"]
        for row_id, data in case_rows.items():
            old = _list(data.get(new_indep_id))
            bridge = _list(data.get(legacy_id))
            changed = False
            merged = old
            if not old and bridge:
                merged = bridge
            elif old and bridge and set(old) != set(bridge):
                plan["conflicts"].append({
                    "case": row_id, "new": old, "legacy": bridge,
                    "resolution": "保留来源独立需求，旧桥接值未合并",
                })
            if merged != old:
                data[new_indep_id] = merged
                changed = True
            if keep_legacy:
                if bridge != merged:
                    data[legacy_id] = merged
                    changed = True
            else:
                if legacy_id in data:
                    data.pop(legacy_id, None)
                    changed = True
            if changed:
                case_rows[row_id] = data
                plan["actions"].append({"op": "update_row", "table_id": case_id,
                                        "row_id": row_id, "data": data,
                                        "reason": "合并来源桥接字段"})
                plan["counts"]["merged_cases"] += 1
        if not keep_legacy:
            plan["actions"].append({"op": "delete_field", "field_id": legacy_id,
                                    "name": "来源规格"})
    elif new_indep is not None:
        new_indep_id = new_indep["id"]
        new_indep_name = "来源独立需求"
        legacy_id = None
    else:
        # 两者都没有：新增来源独立需求字段（不猜测值）
        new_indep_id = _new_field_id(conn, case_id, "c-indep")
        new_indep_name = "来源独立需求"
        legacy_id = None
        options = _relation_options(conn, tables["indep"], "条款", "验收状态")
        order = (max((f["order"] for f in case_fields), default=0) or 0) + 1
        plan["actions"].append({"op": "add_field", "table_id": case_id, "field_id": new_indep_id,
                                "name": new_indep_name, "type": "relation", "options": options,
                                "order": order})
        plan["counts"]["added_fields"] += 1

    case_field_names = {f["name"] for f in case_fields}
    if new_indep is None and legacy is not None:
        case_field_names.discard("来源规格")
        case_field_names.add("来源独立需求")
    if new_indep is None and legacy is None:
        case_field_names.add("来源独立需求")

    def ensure_case_field(name: str, stem: str, target_role: str, display: str, status: str | None) -> None:
        nonlocal case_fields
        if name in case_field_names:
            return
        if target_role not in tables:
            plan["warnings"].append(f"项目缺少{target_role}表，跳过字段「{name}」")
            return
        options = _relation_options(conn, tables[target_role], display, status)
        order = (max((f["order"] for f in _fields(conn, case_id)), default=0) or 0) + 1
        field_id = _new_field_id(conn, case_id, stem)
        plan["actions"].append({"op": "add_field", "table_id": case_id, "field_id": field_id,
                                "name": name, "type": "relation", "options": options, "order": order})
        case_field_names.add(name)
        plan["counts"]["added_fields"] += 1

    ensure_case_field("来源依赖需求", "c-dep", "dep", "条款", "回归状态")
    ensure_case_field("来源bug", "c-bug", "bug", "标题", "状态")

    # 3) 版本.用例清单
    manifest = _field_by_name(ver_fields, "用例清单")
    if manifest is None:
        options = _relation_options(conn, case_id, "用例名")
        order = (max((f["order"] for f in _fields(conn, ver_id)), default=0) or 0) + 1
        manifest_id = _new_field_id(conn, ver_id, "v-case-list")
        plan["actions"].append({"op": "add_field", "table_id": ver_id, "field_id": manifest_id,
                                "name": "用例清单", "type": "relation", "options": options,
                                "order": order})
        plan["counts"]["added_fields"] += 1
    else:
        manifest_id = manifest["id"]

    # 4) 回填旧版本用例清单（空清单 + 有旧run清单）
    existing_fields = _fields(conn, ver_id)
    runs_field = _field_by_name(existing_fields, "测试用例")
    case_ids_existing = set(case_rows)
    run_rows: dict[str, dict] = {}
    run_case_field_id = None
    if "run" in tables:
        run_fields = _fields(conn, tables["run"])
        run_case_field = _field_by_name(run_fields, "用例号")
        run_case_field_id = run_case_field["id"] if run_case_field is not None else None
        run_rows = {
            row["id"]: _loads(row["data"])
            for row in conn.execute("SELECT id, data FROM row_records WHERE table_id = ?", (tables["run"],))
        }
    for version_id, data in ver_rows.items():
        current = _list(data.get(manifest_id))
        if current:
            continue
        run_ids = _list(data.get(runs_field["id"])) if runs_field is not None else []
        if not run_ids:
            continue
        mapped: list[str] = []
        for run_id in run_ids:
            run_data = run_rows.get(run_id)
            case_no = ""
            if run_data is not None and run_case_field_id:
                run_case = _list(run_data.get(run_case_field_id))
                case_no = run_case[0] if run_case else ""
            if not case_no and "--" in str(run_id):
                case_no = str(run_id).split("--", 1)[1]
            if not case_no:
                plan["warnings"].append(f"版本 {version_id} 的执行记录 {run_id} 找不到用例号")
                continue
            if case_no not in case_ids_existing:
                plan["warnings"].append(f"版本 {version_id} 的执行记录 {run_id} 指向不存在用例 {case_no}")
                continue
            if case_no not in mapped:
                mapped.append(case_no)
        if mapped:
            data[manifest_id] = mapped
            ver_rows[version_id] = data
            plan["actions"].append({"op": "update_row", "table_id": ver_id,
                                    "row_id": version_id, "data": data,
                                    "reason": "从旧run清单回填用例清单"})
            plan["counts"]["backfilled_versions"] += 1

    return plan


def _apply_actions(conn: sqlite3.Connection, actions: list[dict]) -> None:
    for action in actions:
        op = action["op"]
        if op == "rename_field":
            conn.execute("UPDATE fields SET name = ? WHERE id = ?", (action["to"], action["field_id"]))
        elif op == "add_field":
            conn.execute(
                'INSERT INTO fields (id, table_id, name, type, options, "order", visible)'
                " VALUES (?, ?, ?, ?, ?, ?, 1)",
                (
                    action["field_id"], action["table_id"], action["name"], action["type"],
                    json.dumps(action["options"], ensure_ascii=False), int(action["order"]),
                ),
            )
        elif op == "delete_field":
            conn.execute("DELETE FROM fields WHERE id = ?", (action["field_id"],))
        elif op == "update_row":
            conn.execute(
                "UPDATE row_records SET data = ? WHERE table_id = ? AND id = ?",
                (json.dumps(action["data"], ensure_ascii=False), action["table_id"], action["row_id"]),
            )
        else:
            raise RuntimeError(f"未知迁移动作：{op}")


def main(argv: list[str] | None = None) -> int:  # P19：幂等迁移，保留值/移除桥接/回填不覆盖
    parser = argparse.ArgumentParser(description="088 用例来源字段与版本用例清单迁移")
    parser.add_argument("--db", default="/data/tableflow.db", help="SQLite 数据库路径")
    parser.add_argument("--project", action="append", default=[], help="目标项目 id；可重复")
    parser.add_argument("--apply", action="store_true", help="执行迁移（默认只读）")
    parser.add_argument("--dry-run", action="store_true", help="只读预览（优先于 --apply）")
    parser.add_argument("--backup-dir", default=None, help="备份目录；默认数据库同目录 backups/")
    parser.add_argument("--keep-legacy-bridge", action="store_true",
                        help="保留来源规格桥接字段并镜像新值（仅未部署新后端时使用）")
    args = parser.parse_args(argv)
    apply = args.apply and not args.dry_run
    db_path = Path(args.db)
    if not db_path.is_file():
        print(json.dumps({"result": "failed", "error": f"数据库不存在：{db_path}"}, ensure_ascii=False))
        return 1
    if not args.project:
        print(json.dumps({"result": "failed", "error": "必须用 --project 指定至少一个项目"}, ensure_ascii=False))
        return 1
    conn = sqlite3.connect(str(db_path), timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA busy_timeout = 30000")
        projects = {row["id"] for row in conn.execute("SELECT id FROM projects")}
        unknown = [p for p in args.project if p not in projects]
        if unknown:
            print(json.dumps({"result": "failed", "error": f"项目不存在：{unknown}"}, ensure_ascii=False))
            return 1
        plans = [_migrate_project(conn, project, keep_legacy=args.keep_legacy_bridge) for project in args.project]
        has_actions = any(p["actions"] for p in plans)
        output = {
            "result": "success", "mode": "apply" if apply else "dry-run",
            "db": str(db_path), "projects": plans,
            "changed": bool(has_actions),
            "keep_legacy_bridge": bool(args.keep_legacy_bridge),
        }
        if not has_actions:
            output["idempotent"] = True
            print(json.dumps(output, ensure_ascii=False, indent=2))
            return 0
        if not apply:
            print(json.dumps(output, ensure_ascii=False, indent=2))
            return 0
        backup_dir = Path(args.backup_dir) if args.backup_dir else db_path.parent / "backups"
        backup = _backup(db_path, backup_dir)
        output["backup"] = str(backup)
        try:
            conn.execute("BEGIN IMMEDIATE")
            for plan in plans:
                _apply_actions(conn, plan["actions"])
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"result": "failed", "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())

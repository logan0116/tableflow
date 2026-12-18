#!/usr/bin/env python3
"""统一指定项目全部字段 ID 前缀（数据修正，不建版本、不改变业务语义）。

背景：155 重建时 fd_system 旧项目字段 ID 多数无前缀，重建脚本沿用空 prefix，
导致 fd_system2 字段为 v-* 等；前端按 `-v-*` 后缀读取字段时匹配失败。
本脚本把指定项目所有字段 ID 统一补成 `<prefix>-<原id>`，并同步：
- fields.id / fields.options 内字段引用（field_id/source/display_field/status_field/result_field）；
- row_records.data 的 JSON key；
- computed_values.field_id；
- business_changes.field_id。
支持 dry-run（默认）、--apply（事务内执行+校验+备份）、--verify-only。可重复执行（幂等）。
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

TZ = timezone(timedelta(hours=8))
REF_KEYS = frozenset({"field_id", "source", "display_field", "status_field", "result_field"})
AUDIT_ACTION = "migration.field_prefix"


def _now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _json(text: str | None, default: Any = None) -> Any:
    if text is None or text == "":
        return default
    try:
        return json.loads(text)
    except ValueError:
        return default


def _tables(conn: sqlite3.Connection, project: str) -> list[sqlite3.Row]:
    return conn.execute(
        'SELECT id, name, "order" FROM tables WHERE project_id = ? ORDER BY "order" ASC, id ASC',
        (project,),
    ).fetchall()


def _analyze(conn: sqlite3.Connection, project: str, prefix: str) -> dict[str, Any]:
    project_row = conn.execute("SELECT id, name FROM projects WHERE id = ?", (project,)).fetchone()
    if project_row is None:
        raise RuntimeError(f"项目不存在：{project}")
    if not prefix or prefix.endswith("-"):
        raise RuntimeError(f"prefix 必须是不带结尾短横线的非空字符串：{prefix!r}")
    tables = _tables(conn, project)
    if not tables:
        raise RuntimeError(f"项目没有业务表：{project}")
    table_ids = [row["id"] for row in tables]
    marks = ",".join("?" for _ in table_ids)
    fields = conn.execute(
        f"SELECT id, table_id, name, type, options FROM fields WHERE table_id IN ({marks}) ORDER BY table_id, \"order\", id",
        table_ids,
    ).fetchall()
    global_ids = {row["id"] for row in conn.execute("SELECT id FROM fields")}
    existing_table_ids: dict[str, set[str]] = {}
    for field in fields:
        existing_table_ids.setdefault(field["table_id"], set()).add(field["id"])
    rename_by_id: dict[str, str] = {}
    field_renames: list[dict[str, str]] = []
    for field in fields:
        old = field["id"]
        if old.startswith(prefix + "-"):
            continue
        new = f"{prefix}-{old}"
        if new in global_ids:
            raise RuntimeError(f"字段 ID 冲突：{field['table_id']}/{old} -> {new} 已存在")
        global_ids.add(new)
        rename_by_id[old] = new
        field_renames.append({"table_id": field["table_id"], "old": old, "new": new})
    old_ids = set(rename_by_id)

    # 字段 options 内引用改写（fail-closed：遇到未知引用键的旧字段 ID 直接报错）
    options_updates: list[dict[str, Any]] = []
    unexpected: list[dict[str, str]] = []
    for field in fields:
        raw = field["options"]
        if not raw:
            continue
        options = _json(raw, None)
        if options is None:
            raise RuntimeError(f"字段 options 不是合法 JSON：{field['table_id']}/{field['id']}")
        changed = False

        def rewrite(obj: Any, path: str, parent_key: str | None = None) -> Any:
            nonlocal changed
            if isinstance(obj, dict):
                out: dict[str, Any] = {}
                for key, value in obj.items():
                    if key in REF_KEYS and isinstance(value, str) and value in rename_by_id:
                        out[key] = rename_by_id[value]
                        changed = True
                    else:
                        if isinstance(value, str) and value in old_ids and key not in REF_KEYS:
                            unexpected.append({
                                "table_id": field["table_id"], "field_id": field["id"],
                                "path": f"{path}/{key}", "value": value,
                            })
                        out[key] = rewrite(value, f"{path}/{key}", key)
                return out
            if isinstance(obj, list):
                return [rewrite(item, f"{path}[{i}]", parent_key) for i, item in enumerate(obj)]
            return obj

        new_options = rewrite(options, "", None)
        if changed:
            options_updates.append({
                "table_id": field["table_id"], "id": field["id"],
                "options": json.dumps(new_options, ensure_ascii=False),
            })
    if unexpected:
        raise RuntimeError(
            "字段 options 存在未识别位置的旧字段引用，拒绝继续："
            + json.dumps(unexpected[:10], ensure_ascii=False)
        )

    # 行数据 key 改写
    row_updates: list[tuple[str, str, str]] = []
    row_keys_before = 0
    row_keys_after = 0
    row_warnings: list[str] = []
    for table_id in table_ids:
        rows = conn.execute(
            "SELECT id, data FROM row_records WHERE table_id = ? ORDER BY id", (table_id,)
        ).fetchall()
        for row in rows:
            data = _json(row["data"], {})
            if not isinstance(data, dict):
                row_warnings.append(f"行数据不是对象：{table_id}/{row['id']}")
                continue
            row_keys_before += len(data)
            new_data: dict[str, Any] = {}
            touched = False
            for key, value in data.items():
                new_key = rename_by_id.get(key, key)
                if new_key != key:
                    touched = True
                new_data[new_key] = value
            row_keys_after += len(new_data)
            if touched:
                row_updates.append((
                    table_id, row["id"], json.dumps(new_data, ensure_ascii=False)
                ))

    # computed_values / business_changes 的 field_id 改写
    computed_updates: list[tuple[str, str, str]] = []
    if rename_by_id:
        for row in conn.execute(
            f"SELECT table_id, row_id, field_id FROM computed_values WHERE table_id IN ({marks})",
            table_ids,
        ).fetchall():
            if row["field_id"] in rename_by_id:
                computed_updates.append((row["table_id"], row["row_id"], row["field_id"]))
    bc_updates: list[tuple[int, str, str]] = []
    if rename_by_id:
        for row in conn.execute(
            f"SELECT id, table_id, field_id FROM business_changes WHERE table_id IN ({marks})",
            table_ids,
        ).fetchall():
            if row["field_id"] in rename_by_id:
                bc_updates.append((row["id"], row["table_id"], row["field_id"]))

    counts = {
        "tables": len(table_ids),
        "fields": len(fields),
        "fields_renamed": len(field_renames),
        "options_updates": len(options_updates),
        "rows": {tid: conn.execute(
            "SELECT COUNT(*) FROM row_records WHERE table_id = ?", (tid,)
        ).fetchone()[0] for tid in table_ids},
        "rows_updated": len(row_updates),
        "computed_values": sum(
            conn.execute("SELECT COUNT(*) FROM computed_values WHERE table_id = ?", (tid,)).fetchone()[0]
            for tid in table_ids
        ),
        "computed_updates": len(computed_updates),
        "business_changes": sum(
            conn.execute("SELECT COUNT(*) FROM business_changes WHERE table_id = ?", (tid,)).fetchone()[0]
            for tid in table_ids
        ),
        "business_changes_updates": len(bc_updates),
        "row_keys_before": row_keys_before,
        "row_keys_after": row_keys_after,
    }
    return {
        "project": project,
        "project_name": project_row["name"],
        "prefix": prefix,
        "table_ids": table_ids,
        "fields": fields,
        "rename_by_id": rename_by_id,
        "field_renames": field_renames,
        "options_updates": options_updates,
        "row_updates": row_updates,
        "computed_updates": computed_updates,
        "bc_updates": bc_updates,
        "counts": counts,
        "warnings": row_warnings,
    }


def _verify(conn: sqlite3.Connection, project: str, prefix: str, old_ids: set[str] | None = None) -> list[str]:
    errors: list[str] = []
    tables = _tables(conn, project)
    if not tables:
        errors.append(f"项目没有业务表：{project}")
        return errors
    table_ids = [row["id"] for row in tables]
    marks = ",".join("?" for _ in table_ids)
    fields = conn.execute(
        f"SELECT id, table_id, options FROM fields WHERE table_id IN ({marks})", table_ids
    ).fetchall()
    known_ids = {row["id"] for row in conn.execute("SELECT id FROM fields")}
    not_prefixed = sorted(f["id"] for f in fields if not f["id"].startswith(prefix + "-"))
    if not_prefixed:
        errors.append(f"仍有未带前缀字段：{not_prefixed[:10]}")
    for field in fields:
        raw = field["options"]
        if not raw:
            continue
        options = _json(raw, None)
        if options is None:
            errors.append(f"字段 options 非法 JSON：{field['id']}")
            continue
        refs: list[str] = []

        def walk(obj: Any) -> None:
            if isinstance(obj, dict):
                for key, value in obj.items():
                    if key in REF_KEYS and isinstance(value, str):
                        refs.append(value)
                    walk(value)
            elif isinstance(obj, list):
                for item in obj:
                    walk(item)

        walk(options)
        missing = [ref for ref in refs if ref not in known_ids]
        if missing:
            errors.append(f"字段 {field['id']} options 引用不存在字段：{missing[:5]}")
    for table_id in table_ids:
        fields_here = {
            r["id"] for r in conn.execute("SELECT id FROM fields WHERE table_id = ?", (table_id,))
        }
        rows = conn.execute("SELECT id, data FROM row_records WHERE table_id = ?", (table_id,)).fetchall()
        for row in rows:
            data = _json(row["data"], {})
            if not isinstance(data, dict):
                errors.append(f"行数据非对象：{table_id}/{row['id']}")
                continue
            if old_ids:
                leftover = sorted(k for k in data if k in old_ids)
                if leftover:
                    errors.append(f"行 {table_id}/{row['id']} 仍有旧字段 key：{leftover[:5]}")
            unknown = sorted(k for k in data if k not in fields_here)
            if unknown and len(errors) < 18:
                errors.append(f"行 {table_id}/{row['id']} 含未知字段 key：{unknown[:5]}")
        bad_computed = conn.execute(
            "SELECT COUNT(*) FROM computed_values WHERE table_id = ? AND field_id NOT IN (SELECT id FROM fields WHERE table_id = ?)",
            (table_id, table_id),
        ).fetchone()[0]
        if bad_computed:
            errors.append(f"表 {table_id} 有 {bad_computed} 条计算值指向不存在字段")
        if old_ids:
            bad_bc = conn.execute(
                "SELECT COUNT(*) FROM business_changes WHERE table_id = ? AND field_id IN (%s)"
                % ",".join("?" for _ in old_ids),
                [table_id, *sorted(old_ids)],
            ).fetchone()[0]
            if bad_bc:
                errors.append(f"表 {table_id} 有 {bad_bc} 条变更记录仍指向旧字段 ID")
    if old_ids:
        leftover_fields = conn.execute(
            "SELECT COUNT(*) FROM fields WHERE id IN (%s)" % ",".join("?" for _ in old_ids),
            sorted(old_ids),
        ).fetchone()[0]
        if leftover_fields:
            errors.append(f"仍有旧字段行：{leftover_fields}")
    integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        errors.append(f"integrity_check={integrity}")
    return errors


def _apply(conn: sqlite3.Connection, plan: dict[str, Any]) -> dict[str, Any]:
    now = _now()
    rename = plan["rename_by_id"]
    for table_id, old, new in [(r["table_id"], r["old"], r["new"]) for r in plan["field_renames"]]:
        conn.execute(
            "UPDATE fields SET id = ? WHERE table_id = ? AND id = ?", (new, table_id, old)
        )
    for item in plan["options_updates"]:
        # options_updates 使用旧字段 ID 定位；若该字段本身改名，需按 rename 找新 ID
        new_id = rename.get(item["id"], item["id"])
        updated = conn.execute(
            "UPDATE fields SET options = ? WHERE table_id = ? AND id = ?",
            (item["options"], item["table_id"], new_id),
        ).rowcount
        if item["id"] not in rename:
            # 若字段未改名，但该表字段 options 内引用其他字段；查询条件已是新 ID 同名
            pass
    for table_id, row_id, data in plan["row_updates"]:
        conn.execute(
            "UPDATE row_records SET data = ? WHERE table_id = ? AND id = ?",
            (data, table_id, row_id),
        )
    for table_id, row_id, old_fid in plan["computed_updates"]:
        conn.execute(
            "UPDATE computed_values SET field_id = ? WHERE table_id = ? AND row_id = ? AND field_id = ?",
            (rename[old_fid], table_id, row_id, old_fid),
        )
    for bc_id, table_id, old_fid in plan["bc_updates"]:
        conn.execute(
            "UPDATE business_changes SET field_id = ? WHERE id = ? AND table_id = ? AND field_id = ?",
            (rename[old_fid], bc_id, table_id, old_fid),
        )
    if plan["rename_by_id"] or plan["options_updates"]:
        payload = json.dumps({
            "project": plan["project"], "prefix": plan["prefix"],
            "fields_renamed": plan["counts"]["fields_renamed"],
            "rows_updated": plan["counts"]["rows_updated"],
            "computed_updates": plan["counts"]["computed_updates"],
            "business_changes_updates": plan["counts"]["business_changes_updates"],
            "reason": "字段ID统一前缀（数据修正，不改变业务语义）",
        }, ensure_ascii=False, separators=(",", ":"))
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='write_audit'"
        ).fetchone()
        if exists:
            conn.execute(
                "INSERT INTO write_audit"
                " (agent_id, key_id, origin, action, target, payload, result, error, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("agent-migrate-155", None, "seed", AUDIT_ACTION, plan["project"],
                 payload, "success", None, now),
            )
    return {"applied_at": now, "rename": rename}


def _backup(db: Path, backup_dir: Path) -> dict[str, Any]:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(TZ).strftime("%Y%m%d-%H%M%S")
    target = backup_dir / f"{db.stem}.pre-fieldprefix-{stamp}{db.suffix or '.db'}"
    src = sqlite3.connect(str(db))
    dst = sqlite3.connect(str(target))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    import hashlib
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    return {"path": str(target), "bytes": target.stat().st_size, "sha256": digest}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="统一指定项目字段 ID 前缀（数据修正）")
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--prefix", required=True)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="只分析不写（默认）")
    group.add_argument("--apply", action="store_true", help="事务内写入并校验")
    group.add_argument("--verify-only", action="store_true", help="只校验当前库")
    parser.add_argument("--backup-dir", type=Path, default=None, help="apply 前在线备份目录")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)
    if not args.db.is_file():
        print(f"数据库不存在：{args.db}", file=sys.stderr)
        return 2
    mode = "apply" if args.apply else "verify-only" if args.verify_only else "dry-run"
    try:
        if mode == "apply":
            if args.backup_dir is None:
                raise RuntimeError("--apply 必须同时指定 --backup-dir")
            backup = _backup(args.db, args.backup_dir)
            conn = sqlite3.connect(str(args.db), timeout=30, isolation_level=None)
            conn.row_factory = sqlite3.Row
            try:
                conn.execute("PRAGMA busy_timeout = 30000")
                conn.execute("BEGIN IMMEDIATE")
                plan = _analyze(conn, args.project, args.prefix)
                old_ids = set(plan["rename_by_id"])
                applied = _apply(conn, plan)
                errors = _verify(conn, args.project, args.prefix, old_ids)
                if errors:
                    raise RuntimeError("迁移后校验失败：" + "；".join(errors[:10]))
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()
            result = {
                "mode": "apply", "project": args.project, "prefix": args.prefix,
                "db": str(args.db), "backup": backup, "counts": plan["counts"],
                "warnings": plan["warnings"], "applied": applied,
                "verify": "ok",
            }
        elif mode == "verify-only":
            conn = sqlite3.connect(str(args.db), timeout=30)
            conn.row_factory = sqlite3.Row
            try:
                errors = _verify(conn, args.project, args.prefix)
            finally:
                conn.close()
            result = {"mode": "verify-only", "project": args.project, "prefix": args.prefix,
                      "db": str(args.db), "ok": not errors, "errors": errors}
            if errors:
                print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else "\n".join(errors), file=sys.stderr)
                return 1
        else:
            conn = sqlite3.connect(str(args.db), timeout=30)
            conn.row_factory = sqlite3.Row
            try:
                plan = _analyze(conn, args.project, args.prefix)
            finally:
                conn.close()
            result = {"mode": "dry-run", "project": args.project, "prefix": args.prefix,
                      "db": str(args.db), "counts": plan["counts"],
                      "warnings": plan["warnings"],
                      "field_renames_sample": plan["field_renames"][:10],
                      "row_updates_sample": [(t, r) for t, r, _ in plan["row_updates"][:10]]}
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"[{result['mode']}] project={args.project} prefix={args.prefix} db={args.db}")
            if "counts" in result:
                print(json.dumps(result["counts"], ensure_ascii=False, indent=2))
            if result.get("backup"):
                print("backup:", json.dumps(result["backup"], ensure_ascii=False))
            if result.get("warnings"):
                print("warnings:", json.dumps(result["warnings"][:10], ensure_ascii=False))
            if result.get("verify"):
                print("verify:", result["verify"])
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"[{mode}] 失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

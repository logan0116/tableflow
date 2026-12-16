#!/usr/bin/env python3
"""项目契约迁移 CLI（v1.15.0 / DEP-20-BR）。

用法（在 backend 目录执行）：
    .venv/bin/python scripts/migrate_project_contract.py preflight --project p
    .venv/bin/python scripts/migrate_project_contract.py apply --project p
    .venv/bin/python scripts/migrate_project_contract.py rollback --migration-id PM-...
    .venv/bin/python scripts/migrate_project_contract.py ledger --project p

apply 会先把项目写入冻结并写迁移账本，再做 SQLite 备份并切到 board@6/protocol@3；
服务端写守卫在冻结窗口拒绝写入。rollback 只允许迁移后没有新写入；有写入时请停写、
对账并向前修复。迁移不触碰 155 或任何生产配置。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

try:
    from tableflow import project_migration
    from tableflow.config import db_path
    from tableflow.db import connect_write, init_schema
    from tableflow.errors import WriteError
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from tableflow import project_migration
    from tableflow.config import db_path
    from tableflow.db import connect_write, init_schema
    from tableflow.errors import WriteError

try:
    REPO_ROOT = Path(__file__).resolve().parents[2]
except IndexError:  # pragma: no cover
    REPO_ROOT = Path.cwd()


def _db_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--db", type=Path, default=argparse.SUPPRESS,
        help="数据库路径，默认 TABLEFLOW_DB 或 data/tableflow.db",
    )


def _open(args):
    db = getattr(args, "db", None) or db_path()
    conn = connect_write(Path(db))
    init_schema(conn)
    return conn, Path(db)


def _print(payload) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="项目契约迁移（冻结/备份/应用/回退账本）")
    _db_option(parser)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("preflight", "apply", "ledger"):
        p = sub.add_parser(name)
        _db_option(p)
        p.add_argument("--project", required=True)
    rollback = sub.add_parser("rollback")
    _db_option(rollback)
    rollback.add_argument("--migration-id", required=True)
    args = parser.parse_args(argv)

    conn = None
    try:
        conn, db = _open(args)
        if args.command == "preflight":
            _print(project_migration.preflight(conn, args.project))
            return 0
        if args.command == "ledger":
            rows = conn.execute(
                "SELECT id, project_id, state, from_contract, to_contract, backup_path,"
                " write_epoch, created_at, applied_at, rolled_back_at, note"
                " FROM project_migrations WHERE project_id = ? ORDER BY created_at DESC",
                (args.project,),
            ).fetchall()
            _print([dict(row) for row in rows])
            return 0
        if args.command == "rollback":
            _print(project_migration.rollback_migration(conn, args.migration_id))
            return 0
        # apply
        started = project_migration.begin_migration(conn, args.project)
        migration_id = started["migration_id"]
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_path = REPO_ROOT / "data" / "backups" / (
            f"contract-{args.project}-{stamp}-{migration_id}.db"
        )
        try:
            project_migration.backup_database(db, backup_path)
            result = project_migration.apply_migration(
                conn, migration_id, backup_path=str(backup_path)
            )
        except Exception:
            project_migration.abort_migration(conn, migration_id, "备份或应用失败")
            raise
        _print(result)
        return 0
    except WriteError as exc:
        print(f"失败：{exc}", file=sys.stderr)
        return 1
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    sys.exit(main())

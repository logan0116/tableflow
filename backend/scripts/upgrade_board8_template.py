#!/usr/bin/env python3
"""159-AR 同契约历史 board@8 项目模板语义升级机制 CLI。

只处理显式指定的项目；不自动扫描/修改任何存量项目，不推断线上项目受影响。
本轮默认只交付机制：演示/验收仅对本地临时库或专用夹具执行，实际升级实例由用户
另行授权（且须先预览、备份、差异核对）。升级/回退需要显式 --authorized。

用法（仓库根目录或 backend 目录）：
    backend/.venv/bin/python backend/scripts/upgrade_board8_template.py preview --project p --db <db>
    ... backup --project p --preview-token <token> --authorized --db <db>
    ... apply --project p --preview-token <token> --backup-id <id> --authorized --db <db>
    ... rollback --project p --backup-id <id> --authorized --db <db>
    ... status --project p --db <db>
    ... backups --project p --admin-token <token> --db <db>   # 或环境变量 TABLEFLOW_ADMIN_TOKEN

注意：CLI 的 backup/apply/rollback 必须显式带 `--authorized`（仅处理显式指定的
`--project` 与 `--db`，不扫描/不自动升级其他项目）；preview/status/backups 只读。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    from tableflow import template_upgrade
    from tableflow.config import db_path
    from tableflow.db import connect_readonly, connect_write
    from tableflow.errors import WriteError
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from tableflow import template_upgrade
    from tableflow.config import db_path
    from tableflow.db import connect_readonly, connect_write
    from tableflow.errors import WriteError


def _db_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--db", type=Path, default=argparse.SUPPRESS,
                        help="SQLite 数据库路径，默认 TABLEFLOW_DB 或 data/tableflow.db")
    parser.add_argument("--project", required=True, help="必须显式指定项目 id；不自动扫描其他/线上项目")


def _print(payload) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="同契约历史 board@8 项目模板语义升级机制（只读预览/备份/显式升级/显式回退）"
    )
    parser.add_argument("--db", type=Path, default=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("preview", "status"):
        p = sub.add_parser(name)
        _db_option(p)
    backup = sub.add_parser("backup")
    _db_option(backup)
    backup.add_argument("--preview-token", required=True)
    backup.add_argument("--authorized", action="store_true")
    apply = sub.add_parser("apply")
    _db_option(apply)
    apply.add_argument("--preview-token", required=True)
    apply.add_argument("--backup-id", type=int, default=None)
    apply.add_argument("--authorized", action="store_true")
    rollback = sub.add_parser("rollback")
    _db_option(rollback)
    rollback.add_argument("--backup-id", type=int, default=None)
    rollback.add_argument("--authorized", action="store_true")
    backups = sub.add_parser("backups")
    _db_option(backups)
    args = parser.parse_args(argv)

    db = getattr(args, "db", None) or db_path()
    path = Path(db)
    if not path.exists():
        print(json.dumps({"result": "failed", "error": f"数据库不存在：{path}"}, ensure_ascii=False))
        return 1
    if args.command in ("preview", "status", "backups"):
        conn = connect_readonly(path)
        try:
            if args.command == "preview":
                data = template_upgrade.preview(conn, args.project)
            elif args.command == "status":
                data = template_upgrade.status(conn, args.project)
            else:
                data = template_upgrade.list_backups(conn, args.project)
            _print({"result": "success", "data": data, **data})
            return 0
        except WriteError as exc:
            _print({"result": "failed", "error": str(exc), **({"error_code": exc.code} if exc.code else {})})
            return 1
        finally:
            conn.close()
    if not args.authorized:
        _print({
            "result": "failed",
            "error": "模板语义升级/回退需要显式 --authorized 授权；不得因识别到需要升级自动执行",
        })
        return 1
    conn = connect_write(path)
    try:
        body = {
            "authorized": True,
            **({"preview_token": args.preview_token} if getattr(args, "preview_token", None) else {}),
            **({"backup_id": args.backup_id} if getattr(args, "backup_id", None) is not None else {}),
        }
        if args.command == "backup":
            data = template_upgrade.prepare_backup(conn, args.project, body, actor="admin")
        elif args.command == "apply":
            data = template_upgrade.apply_upgrade(conn, args.project, body, actor="admin")
        else:
            data = template_upgrade.rollback_upgrade(conn, args.project, body, actor="admin")
        _print({"result": "success", "data": data, **data})
        return 0
    except WriteError as exc:
        _print({"result": "failed", "error": str(exc), **({"error_code": exc.code} if exc.code else {})})
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())

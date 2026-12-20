#!/usr/bin/env python3
"""契约、建表模板、实际库三方字段比对（062）。

契约是实施依据，模板是新建环境的唯一来源，库是运行中的事实。三者任何一处少字段，
都会导致「按契约做不出来」「重建后能力缺失」这类问题，本次比对就是为了让漂移可见。

用法：
    python3 backend/scripts/check_contract_drift.py
    python3 backend/scripts/check_contract_drift.py --db /data/tableflow.db

判定：
- 契约有、模板缺，或模板有、契约缺 → 差异，退出码 1
- 模板有、库缺 → 差异，退出码 1
- 库有、模板缺 → 视为项目自有字段，只提示，不影响退出码

退出码：0=一致；1=有差异。
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR / "src"))
sys.path.insert(0, str(REPO_ROOT))

import yaml  # noqa: E402

from data.template_board5 import build_tables  # noqa: E402

CONTRACT = REPO_ROOT / "docs" / "rules" / "contracts" / "board@5.yaml"
KEYS = ("ver", "indep", "dep", "case", "run", "bug")
PREFIX = "p"


def contract_fields() -> dict[str, list[str]]:
    data = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    return {key: [field["name"] for field in data["tables"][key]["fields"]] for key in KEYS}


def template_fields() -> dict[str, list[str]]:
    tables = {table["id"]: table for table in build_tables(PREFIX, PREFIX)}
    return {
        key: [field[1] for field in tables[f"{PREFIX}-{key}"]["fields"]]
        for key in KEYS
    }


def live_fields(db_path: Path) -> dict[str, dict[str, list[str]]]:
    conn = sqlite3.connect(db_path)
    try:
        projects = [row[0] for row in conn.execute("SELECT id FROM projects")]
        result: dict[str, dict[str, list[str]]] = {}
        for project in projects:
            rows = conn.execute(
                "SELECT id FROM tables WHERE project_id = ?", (project,)
            ).fetchall()
            mapping = {row[0].rsplit("-", 1)[-1]: row[0] for row in rows}
            result[project] = {
                key: [
                    row[0]
                    for row in conn.execute(
                        'SELECT name FROM fields WHERE table_id = ? ORDER BY "order", id',
                        (mapping[key],),
                    )
                ]
                for key in KEYS
                if key in mapping
            }
        return result
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="契约、模板、实际库三方字段比对")
    parser.add_argument("--db", help="SQLite 库路径；给出时一并比对实际库")
    args = parser.parse_args(argv)

    problems: list[str] = []
    notes: list[str] = []
    contract, template = contract_fields(), template_fields()

    for key in KEYS:
        for name in contract[key]:
            if name not in template[key]:
                problems.append(f"契约有、模板缺：{key}.{name}")
        for name in template[key]:
            if name not in contract[key]:
                problems.append(f"模板有、契约缺：{key}.{name}")

    if args.db:
        live = live_fields(Path(args.db))
        for project, tables in live.items():
            for key, names in tables.items():
                for name in template[key]:
                    if name not in names:
                        problems.append(f"模板有、库缺：{project}/{key}.{name}")
                for name in names:
                    if name not in template[key]:
                        notes.append(f"库有、模板缺（项目自有字段）：{project}/{key}.{name}")

    for item in notes:
        print(f"[提示] {item}")
    if problems:
        for item in problems:
            print(f"[差异] {item}")
        print(f"\n共 {len(problems)} 处差异")
        return 1
    scope = "契约、模板与库" if args.db else "契约与模板"
    print(f"[OK] {scope}字段一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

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

from data.template_board5 import build_tables as build_tables5  # noqa: E402
from data.template_board8 import build_tables as build_tables8  # noqa: E402

KEYS = ("ver", "indep", "dep", "case", "run", "bug")
PREFIX = "p"
CONTRACTS = (
    ("board@7", REPO_ROOT / "docs" / "rules" / "contracts" / "board@7.yaml", build_tables5),
    ("board@8", REPO_ROOT / "docs" / "rules" / "contracts" / "board@8.yaml", build_tables8),
)
CONTRACT = CONTRACTS[0][1]


def contract_data(contract_path: Path = CONTRACT) -> dict:
    return yaml.safe_load(contract_path.read_text(encoding="utf-8"))


def contract_fields(contract_path: Path = CONTRACT) -> dict[str, list[str]]:
    data = contract_data(contract_path)
    return {key: [field["name"] for field in data["tables"][key]["fields"]] for key in KEYS}


def template_fields(builder=build_tables5) -> dict[str, list[str]]:
    tables = {table["id"]: table for table in builder(PREFIX, PREFIX)}
    return {
        key: [field[1] for field in tables[f"{PREFIX}-{key}"]["fields"]]
        for key in KEYS
    }


def relation_problems(
    contract_path: Path, builder
) -> list[str]:
    """校验契约 relation 的 status_field 与模板配置一致。"""
    data = contract_data(contract_path)
    key_to_name: dict[tuple[str, str], str] = {}
    for key in KEYS:
        for field in data["tables"][key]["fields"]:
            key_to_name[(key, str(field["key"]).split(".", 1)[-1])] = field["name"]
    tables = {table["id"].rsplit("-", 1)[-1]: table for table in builder(PREFIX, PREFIX)}
    problems: list[str] = []
    for key in KEYS:
        contract_table = {f["name"]: f for f in data["tables"][key]["fields"]}
        template_table = {f[1]: f for f in tables[key]["fields"]}
        for name, field in contract_table.items():
            status_ref = field.get("status_field")
            if not status_ref or "." not in str(status_ref):
                continue
            target, semantic = str(status_ref).split(".", 1)
            target_name = key_to_name.get((target, semantic))
            if not target_name:
                problems.append(
                    f"契约 relation {key}.{name} 的 status_field 目标不可解析：{status_ref}"
                )
                continue
            target_field = next(
                (f for f in tables[target]["fields"] if f[1] == target_name), None
            )
            actual = (template_table.get(name) or (None, None, None, None))[3]
            actual_status = actual.get("status_field") if isinstance(actual, dict) else None
            expected = target_field[0] if target_field else None
            if expected and actual_status != expected:
                problems.append(
                    f"关系 status_field 不一致：{key}.{name} 期望 {target_name}({expected})，模板为 {actual_status}"
                )
    return problems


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
    for label, contract_path, builder in CONTRACTS:
        contract, template = contract_fields(contract_path), template_fields(builder)
        for key in KEYS:
            for name in contract[key]:
                if name not in template[key]:
                    problems.append(f"{label} 契约有、模板缺：{key}.{name}")
            for name in template[key]:
                if name not in contract[key]:
                    problems.append(f"{label} 模板有、契约缺：{key}.{name}")
        for item in relation_problems(contract_path, builder):
            problems.append(f"{label} {item}")

    if args.db:
        template = template_fields(build_tables5)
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
    print(f"[OK] {scope}字段一致（board@7/board@8 与关系 status_field 引用）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

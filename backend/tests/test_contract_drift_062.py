"""062：契约、模板、实际库三方字段一致性与漂移检查。"""

from __future__ import annotations

import sqlite3
import subprocess
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from data.template_board5 import build_tables  # noqa: E402

CONTRACT = REPO_ROOT / "docs" / "rules" / "contracts" / "board@5.yaml"
SCRIPT = REPO_ROOT / "backend" / "scripts" / "check_contract_drift.py"
KEYS = ("ver", "indep", "dep", "case", "run", "bug")


def contract_names() -> dict[str, list[str]]:
    data = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    return {key: [field["name"] for field in data["tables"][key]["fields"]] for key in KEYS}


def template_names() -> dict[str, list[str]]:
    tables = {table["id"]: table for table in build_tables("t", "t")}
    return {key: [field[1] for field in tables[f"t-{key}"]["fields"]] for key in KEYS}


def test_contract_and_template_fields_match():
    contract, template = contract_names(), template_names()
    for key in KEYS:
        assert set(contract[key]) == set(template[key]), f"{key} 契约与模板字段不一致"


def test_template_gate_condition_declared_after_its_inputs():
    """计算字段只能引用已创建字段，发布条件必须排在本版发现数之后。"""
    tables = {table["id"]: table for table in build_tables("t", "t")}
    names = [field[1] for field in tables["t-ver"]["fields"]]
    assert names.index("发布条件") > names.index("本版发现数")


def build_db(db: Path, drop: str | None = None) -> None:
    conn = sqlite3.connect(db)
    try:
        conn.executescript(
            """
            CREATE TABLE projects (id TEXT PRIMARY KEY, name TEXT NOT NULL);
            CREATE TABLE tables (
                id TEXT PRIMARY KEY, project_id TEXT NOT NULL, name TEXT NOT NULL,
                "order" INTEGER NOT NULL DEFAULT 0, kind TEXT NOT NULL DEFAULT 'board'
            );
            CREATE TABLE fields (
                id TEXT PRIMARY KEY, table_id TEXT NOT NULL, name TEXT NOT NULL,
                type TEXT NOT NULL, options TEXT, "order" INTEGER NOT NULL,
                visible INTEGER NOT NULL DEFAULT 1
            );
            """
        )
        conn.execute("INSERT INTO projects VALUES ('p', '模板项目')")
        for table in build_tables("t", "t"):
            key = table["id"].rsplit("-", 1)[-1]
            conn.execute(
                "INSERT INTO tables VALUES (?, ?, ?, ?, ?)",
                (table["id"], "p", table["name"], table["order"], table["kind"]),
            )
            for index, field in enumerate(table["fields"]):
                if drop is not None and f"{key}.{field[1]}" == drop:
                    continue
                conn.execute(
                    "INSERT INTO fields VALUES (?, ?, ?, ?, ?, ?, 1)",
                    (field[0], table["id"], field[1], field[2], None, index),
                )
        conn.commit()
    finally:
        conn.close()


def run_drift(db: Path | None = None) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, str(SCRIPT)]
    if db is not None:
        cmd += ["--db", str(db)]
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def test_drift_script_passes_on_repo():
    result = run_drift()
    assert result.returncode == 0, result.stdout + result.stderr


def test_drift_script_detects_missing_field(tmp_path: Path):
    db = tmp_path / "drift.db"
    build_db(db, drop="run.验证方式")
    result = run_drift(db)
    assert result.returncode == 1
    assert "模板有、库缺" in result.stdout
    assert "验证方式" in result.stdout


def test_drift_script_ignores_project_own_field(tmp_path: Path):
    db = tmp_path / "own.db"
    build_db(db)
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "INSERT INTO fields VALUES ('t-v-extra', 't-ver', '版本类型', 'text', NULL, 99, 1)"
        )
        conn.commit()
    finally:
        conn.close()
    result = run_drift(db)
    assert result.returncode == 0, result.stdout
    assert "项目自有字段" in result.stdout

"""088：存量项目用例来源字段与版本用例清单迁移。"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "backend" / "scripts" / "migrate_case_fields_088.py"


def _db(tmp_path: Path, *, bridge: bool = False, existing_manifest: bool = False, conflict: bool = False):
    path = tmp_path / "migrate.db"
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE projects (id TEXT PRIMARY KEY, name TEXT);
        CREATE TABLE tables (id TEXT PRIMARY KEY, project_id TEXT, name TEXT, "order" INTEGER, kind TEXT);
        CREATE TABLE fields (id TEXT PRIMARY KEY, table_id TEXT, name TEXT, type TEXT, options TEXT,
                             "order" INTEGER, visible INTEGER DEFAULT 1);
        CREATE TABLE row_records (table_id TEXT, id TEXT, data TEXT, PRIMARY KEY (table_id, id));
        """
    )
    conn.execute("INSERT INTO projects VALUES ('p', '迁移测试')")
    for i, (tid, name, kind) in enumerate([
        ("p-case", "测试用例", "board"), ("p-ver", "版本管理", "board"),
        ("p-run", "用例执行情况", "detail"), ("p-dep", "依赖需求", "board"),
        ("p-bug", "缺陷", "board"), ("p-indep", "独立需求", "board"),
    ], start=1):
        conn.execute("INSERT INTO tables VALUES (?, 'p', ?, ?, ?)", (tid, name, i, kind))

    def field(fid, tid, name, ftype, options=None, order=1):
        conn.execute(
            "INSERT INTO fields VALUES (?, ?, ?, ?, ?, ?, 1)",
            (fid, tid, name, ftype, json.dumps(options, ensure_ascii=False) if options is not None else None, order),
        )

    indep_rel = {"table_id": "p-indep", "display_field": "p-i-clause", "constraints": {"relation_must_exist": True},
                 "status_field": "p-i-accept"}
    run_rel = {"table_id": "p-run", "display_field": "p-r-case-no", "constraints": {"relation_must_exist": True}}
    field("p-c-id", "p-case", "用例号", "text", order=1)
    field("p-c-name", "p-case", "用例名", "text", order=2)
    if bridge:
        field("p-c-indep", "p-case", "来源独立需求", "relation", indep_rel, 3)
        field("p-c-legacy", "p-case", "来源规格", "relation", indep_rel, 4)
    else:
        field("p-c-legacy", "p-case", "来源规格", "relation", indep_rel, 3)
    field("p-v-id", "p-ver", "版本号", "text", order=1)
    field("p-v-runs", "p-ver", "测试用例", "relation", run_rel, 2)
    if existing_manifest:
        field("p-v-case-list", "p-ver", "用例清单", "relation",
              {"table_id": "p-case", "display_field": "p-c-name"}, 3)
    field("p-r-id", "p-run", "执行编号", "text", order=1)
    field("p-r-case-no", "p-run", "用例号", "text", order=2)
    field("p-r-case", "p-run", "用例", "relation",
          {"table_id": "p-case", "display_field": "p-c-name"}, 3)
    field("p-d-id", "p-dep", "编号", "text", order=1)
    field("p-d-clause", "p-dep", "条款", "text", order=2)
    field("p-d-regress", "p-dep", "回归状态", "enum", order=3)
    field("p-b-id", "p-bug", "编号", "text", order=1)
    field("p-b-title", "p-bug", "标题", "text", order=2)
    field("p-b-status", "p-bug", "状态", "enum", order=3)
    field("p-i-id", "p-indep", "编号", "text", order=1)
    field("p-i-clause", "p-indep", "条款", "text", order=2)
    field("p-i-accept", "p-indep", "验收状态", "enum", order=3)

    def row(tid, rid, values):
        conn.execute("INSERT INTO row_records VALUES (?, ?, ?)", (tid, rid, json.dumps(values, ensure_ascii=False)))

    if bridge:
        row("p-case", "C1", {"p-c-id": "C1", "p-c-name": "用例1", "p-c-indep": [], "p-c-legacy": ["SPEC-1"]})
        if conflict:
            row("p-case", "C2", {"p-c-id": "C2", "p-c-name": "用例2",
                                 "p-c-indep": ["SPEC-2"], "p-c-legacy": ["SPEC-3"]})
        else:
            row("p-case", "C2", {"p-c-id": "C2", "p-c-name": "用例2", "p-c-indep": [], "p-c-legacy": ["SPEC-2"]})
    else:
        row("p-case", "C1", {"p-c-id": "C1", "p-c-name": "用例1", "p-c-legacy": ["SPEC-1"]})
        row("p-case", "C2", {"p-c-id": "C2", "p-c-name": "用例2", "p-c-legacy": ["SPEC-2"]})
    v1 = {"p-v-id": "v1", "p-v-runs": ["v1--C1", "v1--C2"]}
    if existing_manifest:
        v1["p-v-case-list"] = ["C2"]
    row("p-ver", "v1", v1)
    row("p-ver", "v2", {"p-v-id": "v2", "p-v-runs": []})
    row("p-run", "v1--C1", {"p-r-id": "v1--C1", "p-r-case-no": "C1", "p-r-case": ["C1"]})
    row("p-run", "v1--C2", {"p-r-id": "v1--C2", "p-r-case-no": "C2", "p-r-case": ["C2"]})
    conn.commit()
    conn.close()
    return path


def _run(db: Path, *args: str):
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--db", str(db), "--project", "p", *args],
        capture_output=True, text=True, check=False,
    )
    try:
        payload = json.loads(proc.stdout)
    except ValueError:
        payload = {}
    return proc.returncode, payload, proc.stdout + proc.stderr


def _fields(db: Path, table_id: str) -> dict[str, dict]:
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        return {row["name"]: dict(row) for row in conn.execute("SELECT * FROM fields WHERE table_id = ?", (table_id,))}
    finally:
        conn.close()


def _row(db: Path, table_id: str, row_id: str) -> dict:
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table_id, row_id)
        ).fetchone()
    finally:
        conn.close()
    return json.loads(raw[0]) if raw else {}


def test_migration_renames_source_adds_fields_and_backfills_manifest(tmp_path) -> None:
    db = _db(tmp_path)
    # dry-run 不写
    code, out, raw = _run(db, "--dry-run")
    assert code == 0, raw
    assert out["changed"] and out["mode"] == "dry-run"
    assert "来源规格" in _fields(db, "p-case") and "来源依赖需求" not in _fields(db, "p-case")
    # apply
    code, out, raw = _run(db, "--apply", "--backup-dir", str(tmp_path / "backups"))
    assert code == 0, raw
    assert out["changed"] and out["mode"] == "apply"
    assert out["backup"] and Path(out["backup"]).is_file()
    cases = _fields(db, "p-case")
    assert "来源独立需求" in cases and "来源规格" not in cases
    assert cases["来源独立需求"]["id"] == "p-c-legacy"  # 改名保留字段id和值
    assert "来源依赖需求" in cases and "来源bug" in cases
    assert "用例清单" in _fields(db, "p-ver")
    # 旧版本用例清单从run回填；无run版本保持空
    manifest_id = _fields(db, "p-ver")["用例清单"]["id"]
    assert _row(db, "p-ver", "v1")[manifest_id] == ["C1", "C2"]
    assert not _row(db, "p-ver", "v2").get(manifest_id)
    # case值在改名后保留（字段id未变）
    assert _row(db, "p-case", "C1")["p-c-legacy"] == ["SPEC-1"]
    # 幂等
    count = len(_fields(db, "p-case"))
    code, out, raw = _run(db, "--apply")
    assert code == 0, raw
    assert out.get("idempotent") is True
    assert not out["projects"][0]["actions"]
    assert len(_fields(db, "p-case")) == count


def test_migration_merges_bridge_field_and_preserves_conflicts_and_existing_manifest(tmp_path) -> None:
    db = _db(tmp_path, bridge=True, conflict=True, existing_manifest=True)
    code, out, raw = _run(db, "--apply", "--backup-dir", str(tmp_path / "backups"))
    assert code == 0, raw
    case_fields = _fields(db, "p-case")
    assert "来源独立需求" in case_fields and "来源规格" not in case_fields
    c1 = _row(db, "p-case", "C1")
    c2 = _row(db, "p-case", "C2")
    assert c1["p-c-indep"] == ["SPEC-1"] and "p-c-legacy" not in c1
    assert c2["p-c-indep"] == ["SPEC-2"] and "p-c-legacy" not in c2
    assert out["projects"][0]["conflicts"], "应报告桥接冲突"
    # 已有用例清单不被run回填覆盖
    manifest_id = _fields(db, "p-ver")["用例清单"]["id"]
    assert _row(db, "p-ver", "v1")[manifest_id] == ["C2"]
    # 再次运行不重复合并/回填
    code, out2, raw2 = _run(db, "--apply")
    assert code == 0, raw2
    assert out2.get("idempotent") is True


def test_migration_keep_legacy_bridge_mirrors_values(tmp_path) -> None:
    db = _db(tmp_path, bridge=True)
    code, out, raw = _run(db, "--apply", "--keep-legacy-bridge", "--backup-dir", str(tmp_path / "backups"))
    assert code == 0, raw
    case_fields = _fields(db, "p-case")
    assert "来源规格" in case_fields
    c1 = _row(db, "p-case", "C1")
    assert c1["p-c-indep"] == ["SPEC-1"]
    assert c1["p-c-legacy"] == ["SPEC-1"]

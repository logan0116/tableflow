"""数据修正：字段 ID 统一前缀脚本回归（不依赖生产数据）。"""

from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path

from scripts._legacy_155 import PROJECTS

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "normalize_field_prefix.py"
SPEC = importlib.util.spec_from_file_location("normalize_field_prefix", MODULE_PATH)
assert SPEC and SPEC.loader
NFP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(NFP)


def _make_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    try:
        conn.executescript(
            """
            CREATE TABLE projects (id TEXT PRIMARY KEY, name TEXT NOT NULL);
            CREATE TABLE tables (id TEXT PRIMARY KEY, project_id TEXT, name TEXT, "order" INTEGER, kind TEXT);
            CREATE TABLE fields (id TEXT PRIMARY KEY, table_id TEXT, name TEXT, type TEXT, options TEXT, "order" INTEGER, visible INTEGER);
            CREATE TABLE row_records (id TEXT NOT NULL, table_id TEXT NOT NULL, data TEXT, PRIMARY KEY (table_id, id));
            CREATE TABLE computed_values (table_id TEXT, row_id TEXT, field_id TEXT, value TEXT, computed_at TEXT,
              override_value TEXT, override_reason TEXT, override_by TEXT, override_at TEXT,
              PRIMARY KEY (table_id, row_id, field_id));
            CREATE TABLE business_changes (id INTEGER PRIMARY KEY AUTOINCREMENT, occurred_at TEXT, actor TEXT, origin TEXT,
              table_id TEXT, row_id TEXT, field_id TEXT, field_name TEXT, old_value TEXT, new_value TEXT,
              change_kind TEXT, reason TEXT);
            CREATE TABLE write_audit (id INTEGER PRIMARY KEY AUTOINCREMENT, agent_id TEXT, key_id TEXT, origin TEXT,
              action TEXT, target TEXT, payload TEXT, result TEXT, error TEXT, created_at TEXT);
            """
        )
        conn.execute("INSERT INTO projects VALUES ('fd_system2','fd_system'),('other','other')")
        # fd_system2：版本表字段全部无前缀，options 里有公式和关系引用
        fields = [
            ("fd-ver", "v-ver", "版本号", "text", None, 1),
            ("fd-ver", "v-status", "发布状态", "enum", None, 2),
            ("fd-ver", "v-indep", "独立需求管理", "relation",
             json.dumps({"table_id": "fd-indep", "display_field": "i-clause", "status_field": "i-acceptance"}), 3),
            ("fd-ver", "v-spec-ratio", "独立需求已完成/总数", "computed",
             json.dumps({"kind": "ratio", "source": "v-indep",
                         "where": {"field_id": "i-acceptance", "equals": "accepted"}}), 4),
            ("fd-ver", "v-bug", "关联的已知bug", "relation",
             json.dumps({"table_id": "fd-bug", "display_field": "b-title"}), 5),
            ("fd-ver", "v-bug-ratio", "Bug已修复/总数", "computed",
             json.dumps({"kind": "ratio", "source": "v-bug",
                         "where": {"field_id": "b-status", "equals": "closed"}}), 6),
            ("fd-ver", "v-cond", "发布条件", "computed",
             json.dumps({"kind": "and", "conditions": [
                 {"field_id": "v-spec-ratio", "equals": "1/1"},
                 {"field_id": "fd-v-status", "equals": "released"}]}), 7),
            ("fd-indep", "i-id", "编号", "text", None, 1),
            ("fd-indep", "i-clause", "条款", "text", None, 2),
            ("fd-indep", "i-acceptance", "验收状态", "enum", None, 3),
            ("fd-bug", "b-id", "编号", "text", None, 1),
            ("fd-bug", "b-title", "标题", "text", None, 2),
            ("fd-bug", "b-status", "状态", "enum", None, 3),
        ]
        for table_id, fid, name, ftype, options, order in fields:
            conn.execute("INSERT INTO fields VALUES (?,?,?,?,?,?,1)",
                         (fid, table_id, name, ftype, options, order))
        conn.execute("INSERT INTO tables VALUES ('fd-ver','fd_system2','版本管理',1,'board')")
        conn.execute("INSERT INTO tables VALUES ('fd-indep','fd_system2','独立规格需求',2,'board')")
        conn.execute("INSERT INTO tables VALUES ('fd-bug','fd_system2','缺陷',3,'board')")
        conn.execute("INSERT INTO row_records VALUES ('v1','fd-ver',?)", (json.dumps({
            "v-ver": "v1", "v-status": "released", "v-indep": ["I1"],
            "v-spec-ratio": "1/1", "v-bug": ["B1"], "v-bug-ratio": "0/1", "v-cond": True,
        }, ensure_ascii=False),))
        conn.execute("INSERT INTO row_records VALUES ('I1','fd-indep',?)",
                     (json.dumps({"i-id": "I1", "i-clause": "条款", "i-acceptance": "accepted"}),))
        conn.execute("INSERT INTO row_records VALUES ('B1','fd-bug',?)",
                     (json.dumps({"b-id": "B1", "b-title": "缺陷", "b-status": "open"}),))
        conn.execute("INSERT INTO computed_values VALUES ('fd-ver','v1','v-spec-ratio','1/1','now',NULL,NULL,NULL,NULL)")
        conn.execute("INSERT INTO computed_values VALUES ('fd-ver','v1','v-bug-ratio','0/1','now',NULL,NULL,NULL,NULL)")
        conn.execute("INSERT INTO business_changes (occurred_at,actor,origin,table_id,row_id,field_id,field_name,old_value,new_value,change_kind,reason)"
                     " VALUES ('now','test','agent','fd-ver','v1','v-status','发布状态',NULL,'released','update','')")
        # other 项目：不应被修改
        conn.execute("INSERT INTO tables VALUES ('other-ver','other','版本管理',1,'board')")
        conn.execute("INSERT INTO fields VALUES ('other-v-status','other-ver','发布状态','enum',NULL,1,1)")
        conn.execute("INSERT INTO row_records VALUES ('v1','other-ver',?)", (json.dumps({"other-v-status": "planned"}),))
        conn.commit()
    finally:
        conn.close()


def test_normalize_prefix_dry_run_apply_verify_idempotent(tmp_path, capsys):
    db = tmp_path / "fd.db"
    _make_db(db)
    backups = tmp_path / "backups"
    assert NFP.main(["--db", str(db), "--project", "fd_system2", "--prefix", "fd",
                     "--dry-run", "--json"]) == 0
    dry = json.loads(capsys.readouterr().out)
    assert dry["counts"]["fields_renamed"] == 13
    assert dry["counts"]["rows_updated"] == 3
    # dry-run 未改
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT COUNT(*) FROM fields WHERE id='v-status'").fetchone()[0] == 1
    conn.close()
    assert NFP.main(["--db", str(db), "--project", "fd_system2", "--prefix", "fd",
                     "--apply", "--backup-dir", str(backups), "--json"]) == 0
    applied = json.loads(capsys.readouterr().out)
    assert applied["verify"] == "ok"
    assert Path(applied["backup"]["path"]).is_file()
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        ids = {r["id"] for r in conn.execute(
            "SELECT f.id FROM fields f JOIN tables t ON t.id=f.table_id WHERE t.project_id='fd_system2'")}
        assert ids and all(i.startswith("fd-") for i in ids)
        assert "other-v-status" in {r["id"] for r in conn.execute(
            "SELECT f.id FROM fields f JOIN tables t ON t.id=f.table_id WHERE t.project_id='other'")}
        row = json.loads(conn.execute(
            "SELECT data FROM row_records WHERE table_id='fd-ver' AND id='v1'").fetchone()[0])
        assert "fd-v-status" in row and "v-status" not in row
        assert row["fd-v-bug-ratio"] == "0/1"
        status_opts = conn.execute("SELECT options FROM fields WHERE id='fd-v-spec-ratio'").fetchone()[0]
        assert '"source": "fd-v-indep"' in status_opts
        assert '"field_id": "fd-i-acceptance"' in status_opts
        cond_opts = conn.execute("SELECT options FROM fields WHERE id='fd-v-cond'").fetchone()[0]
        assert '"field_id": "fd-v-spec-ratio"' in cond_opts
        bug_rel_opts = conn.execute("SELECT options FROM fields WHERE id='fd-v-bug'").fetchone()[0]
        assert '"display_field": "fd-b-title"' in bug_rel_opts
        computed = db and conn.execute(
            "SELECT field_id FROM computed_values WHERE table_id='fd-ver' AND row_id='v1'").fetchall()
        assert {r[0] for r in computed} == {"fd-v-spec-ratio", "fd-v-bug-ratio"}
        bc = conn.execute("SELECT field_id FROM business_changes WHERE table_id='fd-ver'").fetchone()[0]
        assert bc == "fd-v-status"
        other_row = json.loads(conn.execute(
            "SELECT data FROM row_records WHERE table_id='other-ver' AND id='v1'").fetchone()[0])
        assert other_row == {"other-v-status": "planned"}
        audits = conn.execute("SELECT COUNT(*) FROM write_audit WHERE action='migration.field_prefix'").fetchone()[0]
        assert audits == 1
    finally:
        conn.close()
    assert NFP.main(["--db", str(db), "--project", "fd_system2", "--prefix", "fd",
                     "--verify-only", "--json"]) == 0
    capsys.readouterr()
    # 幂等：再次 apply 零改动、不重复写审计
    assert NFP.main(["--db", str(db), "--project", "fd_system2", "--prefix", "fd",
                     "--apply", "--backup-dir", str(backups), "--json"]) == 0
    again = json.loads(capsys.readouterr().out)
    assert again["counts"]["fields_renamed"] == 0
    assert again["counts"]["rows_updated"] == 0
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT COUNT(*) FROM write_audit WHERE action='migration.field_prefix'").fetchone()[0] == 1
    conn.close()


def test_legacy_mapping_has_no_empty_field_prefix():
    assert all(item["field_prefix"] for item in PROJECTS)
    assert next(item for item in PROJECTS if item["new_id"] == "fd_system2")["field_prefix"] == "fd"

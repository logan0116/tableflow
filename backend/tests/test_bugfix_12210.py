"""v1.22.10：board@8 关系配置漂移、迁移账本追溯与回退还原回归。"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys

import yaml

from test_skill_e2e_083 import PROJECT, REPO_ROOT, skill_board
from tableflow import project_migration
from tableflow.seed import write_seed

CONTRACT = REPO_ROOT / "docs/rules/contracts/board@8.yaml"


def test_bug_117_c03_c04_bug_relation_status_points_to_test_status():
    data = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    ver_fields = {f["name"]: f for f in data["tables"]["ver"]["fields"]}
    assert ver_fields["关联的已知bug"]["status_field"] == "bug.test_status"
    assert ver_fields["本版发现"]["status_field"] == "bug.test_status"
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "t8_12210", REPO_ROOT / "data/template_board8.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    tables = {t["id"].rsplit("-", 1)[-1]: t for t in mod.build_tables("p", "p")}
    bug_test_fid = next(f[0] for f in tables["bug"]["fields"] if f[1] == "测试状态")
    for name in ("关联的已知bug", "本版发现"):
        field = next(f for f in tables["ver"]["fields"] if f[1] == name)
        assert field[3]["status_field"] == bug_test_fid, name
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "backend/scripts/check_contract_drift.py")],
        capture_output=True, text=True, timeout=60, cwd=str(REPO_ROOT),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "board@8" in proc.stdout and "status_field" in proc.stdout


def test_bug_117_c06_c07_migration_ledger_detail_and_rollback_restore(tmp_path):
    db = tmp_path / "ledger.db"
    write_seed(db, skill_board())
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            "INSERT INTO project_contracts"
            " (project_id, contract, contract_revision, contract_digest, bound_at, migration_id, write_epoch)"
            " VALUES (?, 'board@7/protocol@4', 1, '', '2026-12-20T00:00:00+08:00', NULL, 0)",
            (PROJECT,),
        )
        agents = [{"id": "agent-dev", "name": "开发", "role": "dev"},
                  {"id": "agent-test", "name": "测试", "role": "test"}]
        conn.execute(
            "INSERT INTO project_inits (project_id, config_revision, managed_pilot, agents, devices, entries,"
            " isolation, defaults, settings, updated_at, updated_by)"
            " VALUES (?, 1, 1, ?, '[]', '[]', '[]', '{}', '{}', '2026-12-20T00:00:00+08:00', 'admin')",
            (PROJECT, json.dumps(agents, ensure_ascii=False)),
        )
        indep_fid = conn.execute(
            "SELECT id FROM fields WHERE table_id='t-indep' AND name='验收状态'"
        ).fetchone()[0]
        dep_fid = conn.execute(
            "SELECT id FROM fields WHERE table_id='t-dep' AND name='回归状态'"
        ).fetchone()[0]
        bug_fid = conn.execute(
            "SELECT id FROM fields WHERE table_id='t-bug' AND name='状态'"
        ).fetchone()[0]
        conn.execute(
            "UPDATE row_records SET data = json_set(data, ?, 'accepted')"
            " WHERE table_id='t-indep' AND id='042-AR'",
            ("$." + indep_fid,),
        )
        conn.execute(
            "INSERT INTO row_records (id, table_id, data) VALUES ('DEP-OLD','t-dep',?)",
            (json.dumps({dep_fid: "passed"}, ensure_ascii=False),),
        )
        conn.execute(
            "INSERT INTO row_records (id, table_id, data) VALUES ('BUG-OLD','t-bug',?)",
            (json.dumps({bug_fid: "closed"}, ensure_ascii=False),),
        )
        conn.commit()
        started = project_migration.begin_migration(conn, PROJECT, "board@8/protocol@5")
        preflight = json.loads(
            conn.execute(
                "SELECT preflight FROM project_migrations WHERE id = ?",
                (started["migration_id"],),
            ).fetchone()[0]
        )
        mapping = preflight["dual_state_mapping"]
        assert mapping and "mapping_rule" in mapping[0] and "mapping_note" in mapping[0]
        rows = {row["row_id"]: row for table in mapping for row in table["rows"]}
        assert rows["042-AR"]["old_status"] == "accepted"
        assert rows["042-AR"]["dev_status"] == "done" and rows["042-AR"]["test_status"] == "na"
        assert rows["042-AR"]["old_data"][indep_fid] == "accepted"
        assert rows["BUG-OLD"]["old_status"] == "closed"
        assert rows["BUG-OLD"]["old_data"][bug_fid] == "closed"
        assert preflight["dual_state_field_options"]
        assert preflight["dual_state_field_order"]
        project_migration.apply_migration(conn, started["migration_id"])
        rolled = project_migration.rollback_migration(conn, started["migration_id"])
        assert rolled["state"] == "rolled_back"
        assert conn.execute(
            "SELECT contract FROM project_contracts WHERE project_id=?", (PROJECT,)
        ).fetchone()[0] == "board@7/protocol@4"
        names = {
            row["table_id"] + ":" + row["name"]
            for row in conn.execute(
                "SELECT table_id, name FROM fields WHERE table_id IN ('t-indep','t-dep','t-bug')"
            ).fetchall()
        }
        assert "t-indep:验收状态" in names and "t-dep:回归状态" in names and "t-bug:状态" in names
        assert not any(name.endswith(":测试状态") for name in names)
        assert not any(name.endswith(":开发状态") for name in names)
        indep_data = json.loads(conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-indep' AND id='042-AR'"
        ).fetchone()[0])
        assert indep_data[indep_fid] == "accepted"
        assert conn.execute(
            "SELECT state FROM project_migrations WHERE id=?", (started["migration_id"],)
        ).fetchone()[0] == "rolled_back"
        assert conn.execute(
            "SELECT COUNT(*) FROM project_agents WHERE project_id=?", (PROJECT,)
        ).fetchone()[0] == 0
    finally:
        conn.close()

"""v1.23.0：122-AR 迁移绑定/代次保护与 123-AR 选版 dry-run 只读回归。"""

from __future__ import annotations

import json
import os
import secrets
import sqlite3
import subprocess
import sys

from fastapi.testclient import TestClient

from test_dual_state_117_118 import _dual_seed
from test_skill_e2e_083 import PROJECT, REPO_ROOT, running_board, skill_board
from tableflow import auth, contract_binding, project_migration
from tableflow.app import app
from tableflow.db import connect_write
from tableflow.errors import WriteError
from tableflow.seed import write_seed


def _run_skill(base: str, key: str, agent: str, skill: str, args: list[str]):
    script = REPO_ROOT / "skills" / skill / "scripts" / f"{skill.replace('-', '_')}.py"
    env = {
        **os.environ,
        "TF_BASE": base,
        "TF_PROJECT": PROJECT,
        "TF_ORIGIN": "agent",
        "TF_AGENT": agent,
        "TF_API_KEY": key,
    }
    proc = subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True, text=True, env=env, timeout=120, cwd=str(REPO_ROOT),
    )
    raw = (proc.stdout or "") + (proc.stderr or "")
    report = None
    start = (proc.stdout or "").find("{")
    if start >= 0:
        try:
            report = json.loads(proc.stdout[start:])
        except json.JSONDecodeError:
            report = None
    return proc.returncode, report, raw


def test_122_repeat_init_preserves_migration_identity_and_epoch(tmp_path, monkeypatch):
    td = tmp_path
    db = td / "legacy.db"
    admin = secrets.token_hex(16)
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", admin)
    write_seed(db, skill_board())
    conn = connect_write(db)
    try:
        specs = [
            {"id": "agent-dev", "name": "开发 Agent", "role": "dev"},
            {"id": "agent-test", "name": "测试 Agent", "role": "test"},
        ]
        contract_binding.bind_new_project(conn, PROJECT)
        conn.execute(
            "INSERT INTO project_inits (project_id, config_revision, managed_pilot, agents, devices,"
            " entries, isolation, defaults, settings, updated_at, updated_by)"
            " VALUES (?,1,1,?,'[]','[]','[]','{}','{}','2026-12-20T18:00:00+08:00','admin')",
            (PROJECT, json.dumps(specs, ensure_ascii=False)),
        )
        _, dev = auth.issue_key(
            conn, "dev", subject_id="agent-dev", project_id=PROJECT,
            scope=["init", "work", "delivery"],
        )
        conn.commit()
        started = project_migration.begin_migration(conn, PROJECT, contract_binding.IDENTITY_CONTRACT)
        mig = started["migration_id"]
        backup = project_migration.backup_database(db, td / "backup.db")
        project_migration.apply_migration(conn, mig, backup_path=str(backup))
        bound = contract_binding.binding(conn, PROJECT)
        assert bound["contract"] == contract_binding.IDENTITY_CONTRACT
        assert bound["migration_id"] == mig
        fid = conn.execute(
            "SELECT id FROM fields WHERE name='条款' AND table_id='t-indep'"
        ).fetchone()[0]
        with TestClient(app) as c:
            res = c.patch(
                "/api/agent/tables/t-indep/rows/042-AR",
                json={"values": {fid: "迁移后新的条款"}},
                headers={"X-API-Key": dev, "X-Origin": "agent"},
            )
            assert res.status_code == 200, res.text
            epoch_after_write = contract_binding.binding(conn, PROJECT)["write_epoch"]
            assert epoch_after_write >= 1
            with pytest_raises(WriteError) as exc:
                project_migration.rollback_migration(conn, mig)
            assert exc.value.code == "migration_new_writes"
            # 同契约重复初始化不得清空迁移身份/代次
            r = c.post(
                f"/api/admin/projects/{PROJECT}/identity/init",
                json={}, headers={"X-Admin-Token": admin},
            )
            assert r.status_code == 200, r.text
            after = contract_binding.binding(conn, PROJECT)
            assert after["contract"] == contract_binding.IDENTITY_CONTRACT
            assert after["migration_id"] == mig
            assert after["write_epoch"] == epoch_after_write
            with pytest_raises(WriteError) as exc2:
                project_migration.rollback_migration(conn, mig)
            assert exc2.value.code == "migration_new_writes"
            row = c.get("/api/tables/t-indep/rows/042-AR").json()["row"]["values"]
            assert row[fid] == "迁移后新的条款", "拒绝回退后迁移后数据必须保留"
            assert len(r.json()["agents"]) == 2
            assert conn.execute("SELECT COUNT(*) FROM project_agents").fetchone()[0] == 2
    finally:
        conn.close()


class pytest_raises:
    def __init__(self, exc_type):
        self.exc_type = exc_type
        self.value = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            raise AssertionError(f"未抛出 {self.exc_type.__name__}")
        if not issubclass(exc_type, self.exc_type):
            return False
        self.value = exc
        return True


def test_122_rollback_identity_mismatch_and_consecutive_migrations(tmp_path, monkeypatch):
    db = tmp_path / "chain.db"
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", secrets.token_hex(16))
    write_seed(db, skill_board())
    conn = connect_write(db)
    try:
        contract_binding.bind_new_project(conn, PROJECT)
        specs = [
            {"id": "agent-dev", "name": "开发 Agent", "role": "dev"},
            {"id": "agent-test", "name": "测试 Agent", "role": "test"},
        ]
        conn.execute(
            "INSERT INTO project_inits (project_id, config_revision, managed_pilot, agents, devices,"
            " entries, isolation, defaults, settings, updated_at, updated_by)"
            " VALUES (?,1,1,?,'[]','[]','[]','{}','{}','2026-12-20T18:00:00+08:00','admin')",
            (PROJECT, json.dumps(specs, ensure_ascii=False)),
        )
        conn.commit()
        first = project_migration.begin_migration(conn, PROJECT, contract_binding.IDENTITY_CONTRACT)
        project_migration.apply_migration(conn, first["migration_id"])
        # 迁移身份不匹配拒绝
        conn.execute(
            "UPDATE project_contracts SET migration_id='PM-other' WHERE project_id=?", (PROJECT,)
        )
        conn.commit()
        try:
            project_migration.rollback_migration(conn, first["migration_id"])
            raise AssertionError("身份不匹配应拒绝")
        except WriteError as exc:
            assert exc.code == "migration_identity_mismatch"
        # 还原身份后无新写入可回退
        conn.execute(
            "UPDATE project_contracts SET migration_id=? WHERE project_id=?",
            (first["migration_id"], PROJECT),
        )
        conn.commit()
        rolled = project_migration.rollback_migration(conn, first["migration_id"])
        assert rolled["state"] == "rolled_back"
        assert contract_binding.binding(conn, PROJECT)["contract"] == contract_binding.NEW_CONTRACT
        # 连续第二次迁移/回退，账本保留两条且来源正确
        second = project_migration.begin_migration(conn, PROJECT, contract_binding.IDENTITY_CONTRACT)
        assert second["migration_id"] != first["migration_id"]
        project_migration.apply_migration(conn, second["migration_id"])
        rolled2 = project_migration.rollback_migration(conn, second["migration_id"])
        assert rolled2["state"] == "rolled_back"
        rows = conn.execute(
            "SELECT id, from_contract, to_contract, state FROM project_migrations"
            " WHERE project_id=? ORDER BY created_at, id",
            (PROJECT,),
        ).fetchall()
        assert len(rows) == 2
        assert {r["state"] for r in rows} == {"rolled_back"}
        assert all(r["to_contract"] == contract_binding.IDENTITY_CONTRACT for r in rows)
        assert contract_binding.binding(conn, PROJECT)["contract"] == contract_binding.NEW_CONTRACT
    finally:
        conn.close()


def _identity_multi(base: str, admin: str):
    import urllib.request

    body = {"agents": [
        {"name": "D", "role": "dev"},
        {"name": "T1", "role": "test"},
        {"name": "T2", "role": "test"},
    ]}
    req = urllib.request.Request(
        f"{base}/api/admin/projects/{PROJECT}/identity/init",
        data=json.dumps(body).encode(), method="POST",
    )
    req.add_header("Content-Type", "application/json")
    req.add_header("X-Admin-Token", admin)
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode())
    names = {a["id"]: a["name"] for a in data["agents"]}
    return {names[k["agent_id"]]: k["api_key"] for k in data["keys"]}


def test_123_test_plan_select_dry_run_is_read_only(tmp_path, monkeypatch):
    admin = secrets.token_hex(16)
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", admin)
    seed = _dual_seed()
    fids = seed.pop("field_ids")
    tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
    tables["t-ver"]["rows"] = []
    tables["t-case"]["rows"][0]["values"][fids["t-case"]["来源独立需求"]] = ["REQ-1"]
    ver = "v9.0.0"
    with running_board(seed, tmp_path) as (base, db):
        keys = _identity_multi(base, admin)
        import httpx

        with httpx.Client(base_url=base, trust_env=False) as c:
            r = c.post(
                f"/api/agent/projects/{PROJECT}/versions",
                headers={"X-API-Key": keys["D"], "X-Origin": "agent"},
                json={"version": ver, "requirements": ["REQ-1"]},
            )
            assert r.status_code == 200, r.text
            r = c.patch(
                f"/api/agent/tables/t-ver/rows/{ver}",
                headers={"X-API-Key": keys["D"], "X-Origin": "agent"},
                json={"values": {fids["t-ver"]["版本需求设计"]: "done"}},
            )
            assert r.status_code == 200, r.text
        code, report, raw = _run_skill(
            base, keys["T1"], "T1", "tf-test-plan", ["--version", ver, "--select", "--apply"]
        )
        assert code == 0, raw
        code, report, raw = _run_skill(
            base, keys["T1"], "T1", "tf-test-plan", ["--version", ver, "--apply"]
        )
        assert code == 0, raw
        def snapshot():
            conn = sqlite3.connect(db)
            conn.row_factory = sqlite3.Row
            try:
                delegation = dict(conn.execute(
                    "SELECT * FROM version_delegations WHERE project_id=? AND version_id=?"
                    " ORDER BY revision DESC LIMIT 1", (PROJECT, ver),
                ).fetchone())
                audit = conn.execute("SELECT COUNT(*) FROM write_audit").fetchone()[0]
                version_row = json.loads(conn.execute(
                    "SELECT data FROM row_records WHERE table_id='t-ver' AND id=?", (ver,)
                ).fetchone()[0])
            finally:
                conn.close()
            return delegation, audit, version_row

        before = snapshot()
        for args in (
            ["--version", ver, "--select", "--dry-run"],
            ["--version", ver, "--select", "--apply", "--dry-run"],
        ):
            code, report, raw = _run_skill(base, keys["T2"], "T2", "tf-test-plan", args)
            assert code == 0, raw
            assert report and report["result"] == "success"
            assert report.get("writes") == [], report
            assert snapshot() == before, f"dry-run 产生写入：{args}"
            after = snapshot()
            assert after[0]["test_agent"] == before[0]["test_agent"]
            assert after[0]["revision"] == before[0]["revision"]
            assert after[1] == before[1]
        # 开发 Key 预览必须拒绝且零写入
        code, report, raw = _run_skill(
            base, keys["D"], "D", "tf-test-plan", ["--version", ver, "--select", "--dry-run"]
        )
        assert code != 0, raw
        assert snapshot() == before
        # 正式换人仍生效，保留清单并退回②
        code, report, raw = _run_skill(
            base, keys["T2"], "T2", "tf-test-plan", ["--version", ver, "--select", "--apply"]
        )
        assert code == 0, raw
        after = snapshot()
        assert after[0]["test_agent"] != before[0]["test_agent"]
        assert after[0]["revision"] == before[0]["revision"] + 1
        assert after[2][fids["t-ver"]["测试设计"]] == "todo"
        assert after[2].get(fids["t-ver"]["用例清单"]) == before[2].get(fids["t-ver"]["用例清单"])

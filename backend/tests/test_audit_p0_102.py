"""102：复评P0收口 R08/R09 正式回归（先红后绿）。"""

from __future__ import annotations

import json
import os
import sqlite3
import stat
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tableflow import auth, contract_binding
from tableflow.app import app
from tableflow.db import connect_write
from tableflow.seed import write_seed
from test_audit_p0_099 import (
    ADMIN_TOKEN as CONFIG_ADMIN_TOKEN,
    PROJECT,
    TestClient as _TC,
    _env as config_env,
    _payload as config_payload,
)
from test_delivery_073 import (  # noqa: F401
    CASE,
    PROJECT as DELIVERY_PROJECT,
    RELEASE,
    RUN,
    VERSION as DELIVERY_VERSION,
    env as env,
)
from test_delivery_073 import _H, _value
from test_skill_e2e_083 import PROJECT as E2E_PROJECT
from test_skill_e2e_083 import run_skill, running_board, skill_board

ADMIN_TOKEN = "a8-admin-token-102"


def _audit_rows(db, *, result="failed"):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM write_audit WHERE result = ? ORDER BY rowid", (result,)
        ).fetchall()]
    finally:
        conn.close()


def test_r08_forbidden_config_writes_failed_audit_without_secrets(tmp_path, monkeypatch):
    db, raw_scoped, _raw_none = config_env(tmp_path, monkeypatch)
    before = len(_audit_rows(db))
    with TestClient(app) as client:
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/init/project",
            json=config_payload(), headers={"X-API-Key": raw_scoped},
        )
    assert resp.status_code == 403, resp.text
    rows = _audit_rows(db)
    assert len(rows) == before + 1, "配置拒绝必须留一条失败审计"
    assert rows[-1]["action"] == "init.project.save"
    assert raw_scoped not in json.dumps(rows, ensure_ascii=False)


def test_r08_isolation_whitelist_rejects_verified_and_unknown_fields(tmp_path, monkeypatch):
    bad_payloads = [
        config_payload(isolation=[{
            "entry_id": "e-a", "credential": "verified", "process": "shared",
            "data": "user_declared", "basis": "管理口令声称已验证",
        }]),
        config_payload(isolation=[{
            "entry_id": "e-a", "credential": "unverified", "process": "shared",
            "data": "user_declared", "basis": "x", "independent_proven": True,
        }]),
    ]
    for idx, payload in enumerate(bad_payloads):
        db, _raw_scoped, _raw_none = config_env(tmp_path / f"i{idx}", monkeypatch)
        with TestClient(app) as client:
            resp = client.post(
                f"/api/agent/projects/{PROJECT}/init/project",
                json=payload, headers={"X-Admin-Token": CONFIG_ADMIN_TOKEN},
            )
        assert resp.status_code == 400, resp.text
        conn = sqlite3.connect(db)
        try:
            assert conn.execute("SELECT COUNT(*) FROM project_inits").fetchone()[0] == 0
        finally:
            conn.close()


def test_r08_onboard_credentials_not_in_report_or_audit(tmp_path, monkeypatch):
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", "admin-onboard-102")
    with running_board(skill_board(), tmp_path) as (base, db):
        code, report, raw = run_skill(
            "tf-init",
            ["onboard", "--device-ip", "192.168.1.118",
             "--dev-name", "开发 A", "--test-name", "测试 B", "--apply"],
            base=base,
        )
        assert code == 0, raw[-2500:]
        cred_path = report.get("credential_file")
        assert cred_path, "onboard 必须通过受控凭据文件交付明文，不写进报告"
        path = Path(cred_path)
        assert path.is_file()
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        data = json.loads(path.read_text(encoding="utf-8"))
        creds = data.get("credentials") or []
        assert len(creds) == 2
        keys = [str(item.get("api_key") or "") for item in creds]
        assert all(k.startswith(auth.KEY_PREFIX) for k in keys)
        report_text = json.dumps(report, ensure_ascii=False)
        for key in keys:
            assert key not in raw, "终端输出不得含API Key明文"
            assert key not in report_text, "报告不得含API Key明文"
        conn = sqlite3.connect(db)
        conn.row_factory = sqlite3.Row
        try:
            audit_text = "\n".join(
                json.dumps(dict(r), ensure_ascii=False)
                for r in conn.execute("SELECT * FROM write_audit").fetchall()
            )
        finally:
            conn.close()
        for key in keys:
            assert key not in audit_text, "审计不得含API Key明文"


def test_r09_run_write_role_and_accept_failed_role(env):
    H_a = _H(env.keys["a"]["key"])
    H_b = _H(env.keys["b"]["key"])
    # 开发主体不能改run结果
    denied = env.client.patch(
        f"/api/agent/tables/tf-run/rows/{RUN}",
        headers=H_a,
        json={"values": {"tf-r-state": "done", "tf-r-result": "fail",
                          "tf-r-evidence": "dev forged failure"}},
    )
    assert denied.status_code in (400, 403, 409), denied.text
    assert _value(env.db, "tf-run", RUN).get("tf-r-state") == "todo"
    # 有效测试责任Agent在⑥todo时可写run
    allowed = env.client.patch(
        f"/api/agent/tables/tf-run/rows/{RUN}",
        headers=H_b,
        json={"values": {"tf-r-state": "done", "tf-r-result": "fail",
                          "tf-r-evidence": "test failure observed"}},
    )
    assert allowed.status_code == 200, allowed.text
    assert _value(env.db, "tf-run", RUN).get("tf-r-result") == "fail"
    # 开发主体不能在⑤前把⑥置failed
    dev_accept = env.client.patch(
        f"/api/agent/tables/tf-ver/rows/{DELIVERY_VERSION}",
        headers=H_a, json={"values": {"tf-v-stage-test-accept": "failed"}},
    )
    assert dev_accept.status_code in (400, 403, 409), dev_accept.text
    assert _value(env.db, "tf-ver", DELIVERY_VERSION).get("tf-v-stage-test-accept") == "todo"


def _cross_project_db(tmp_path):
    db = tmp_path / "cross-102.db"
    write_seed(db, skill_board())
    conn = sqlite3.connect(db)
    try:
        conn.execute("INSERT INTO projects (id, name) VALUES ('p102b', 'B项目')")
        conn.execute(
            'INSERT INTO tables (id, project_id, name, "order", kind)'
            " VALUES ('t2-ver', 'p102b', '版本管理', 1, 'board')"
        )
        conn.execute(
            "INSERT INTO fields (id, table_id, name, type, options, \"order\", visible)"
            " VALUES ('f2-v', 't2-ver', '版本号', 'text', NULL, 1, 1)"
        )
        conn.execute(
            "INSERT INTO row_records (id, table_id, data) VALUES ('r2', 't2-ver', ?)",
            (json.dumps({"f2-v": "before"}),),
        )
        conn.commit()
    finally:
        conn.close()
    conn = connect_write(db)
    try:
        _r, key = auth.issue_key(
            conn, "agent-a", subject_id="agent-dev", project_id=E2E_PROJECT,
            scope=["init", "work", "delivery"],
        )
    finally:
        conn.close()
    return db, key


def test_r09_batch_rejects_cross_project_zero_write(tmp_path, monkeypatch):
    db, key = _cross_project_db(tmp_path)
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    before = sqlite3.connect(db).execute(
        "SELECT data FROM row_records WHERE table_id='t-indep' AND id='042-AR'"
    ).fetchone()[0]
    with TestClient(app) as client:
        resp = client.post(
            "/api/agent/tables/batch",
            headers={"X-API-Key": key},
            json={"operations": [
                {"op": "update", "table_id": "t-indep", "row_id": "042-AR",
                 "values": {"i-clause": "changed by batch"}},
                {"op": "update", "table_id": "t2-ver", "row_id": "r2",
                 "values": {"f2-v": "hacked"}},
            ]},
        )
        assert resp.status_code in (400, 403), resp.text
        after_first = sqlite3.connect(db).execute(
            "SELECT data FROM row_records WHERE table_id='t-indep' AND id='042-AR'"
        ).fetchone()[0]
        after_second = sqlite3.connect(db).execute(
            "SELECT data FROM row_records WHERE table_id='t2-ver' AND id='r2'"
        ).fetchone()[0]
    assert after_first == before
    assert json.loads(after_second)["f2-v"] == "before"


def test_r09_scope_matrix_blocks_irrelevant_key_on_version_action(tmp_path, monkeypatch):
    db = tmp_path / "scope-102.db"
    write_seed(db, skill_board())
    conn = connect_write(db)
    try:
        contract_binding.bind_new_project(conn, E2E_PROJECT)
        _r, key = auth.issue_key(
            conn, "read-only", subject_id="agent-dev", project_id=E2E_PROJECT,
            scope=["read"],
        )
        conn.commit()
    finally:
        conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    with TestClient(app) as client:
        resp = client.post(
            f"/api/agent/projects/{E2E_PROJECT}/versions/v0.8.3/release/preflight",
            json={}, headers={"X-API-Key": key},
        )
        assert resp.status_code == 403, resp.text

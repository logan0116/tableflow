"""095：场景2遗留+历史bug修复回归（dev-plan预览/重复、发布领域命令）。"""

from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from tableflow import auth
from tableflow.app import app
from tableflow.db import connect_write
from tableflow.seed import write_seed
from test_skill_e2e_083 import (
    PROJECT, SPEC_ID, VERSION, run_skill, running_board, skill_board,
)


def _dev_plan_data():
    data = skill_board()
    indep = next(t for t in data["projects"][0]["tables"] if t["id"] == "t-indep")
    indep["rows"].append({"id": "099-AR", "values": {
        "i-id": "099-AR", "i-clause": "未挂载需求", "i-accept": "pending",
    }})
    return data


def _row(db, table_id: str, row_id: str) -> dict:
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id=? AND id=?", (table_id, row_id)
        ).fetchone()
    finally:
        conn.close()
    return json.loads(raw[0]) if raw else {}


def test_dev_plan_preview_exposes_tf_register_confirmation(tmp_path) -> None:
    with running_board(_dev_plan_data(), tmp_path) as (base, db):
        code, rep, raw = run_skill(
            "tf-dev-plan",
            ["--version", VERSION, "--dry-run", "--new-requirement",
             json.dumps({"clause": "新增能力", "id": "099-NEW", "kind": "new_spec"},
                        ensure_ascii=False)],
            base=base,
        )
        assert code == 0, raw[-2500:]
        registration = rep.get("registration") or {}
        assert registration.get("confirmation_id")
        assert registration.get("confirmation"), "预览必须展示tf-register确认单内容"
        assert registration["confirmation"][0]["action"] == "create"
        assert _row(db, "t-indep", "099-NEW") == {}
        assert _row(db, "t-ver", VERSION)["v-indep"] == [SPEC_ID]


def test_dev_plan_rejects_duplicate_requirements_zero_write(tmp_path) -> None:
    with running_board(_dev_plan_data(), tmp_path) as (base, db):
        before = _row(db, "t-ver", VERSION)
        code, rep, raw = run_skill(
            "tf-dev-plan",
            ["--version", VERSION, "--requirement", "099-AR", "--requirement", "099-AR",
             "--apply"],
            base=base,
        )
        assert code != 0, raw[-2000:]
        assert "重复" in raw
        after = _row(db, "t-ver", VERSION)
        assert after["v-indep"] == before["v-indep"] == [SPEC_ID]
        for i in range(6):
            assert after[f"v-node-{i}"] == before[f"v-node-{i}"]


def test_release_domain_command_sets_released(tmp_path, monkeypatch) -> None:
    version = {"id": VERSION, "values": {
        "v-version": VERSION, "v-status": "planned",
        **{f"v-node-{i}": "done" for i in range(6)},
        "v-indep": [SPEC_ID], "v-dep": [], "v-runs": [], "v-bug": [],
    }}
    data = skill_board(versions=[version])
    db = tmp_path / "release-095.db"
    write_seed(db, data)
    conn = connect_write(db)
    try:
        _rec, raw_key = auth.issue_key(conn, "k-095", subject_id="agent-tf-role",
                                       project_id=PROJECT, scope=["init", "work", "delivery"])
    finally:
        conn.close()
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as client:
        recalc = client.post(
            "/api/agent/tables/t-ver/recompute", json={},
            headers={"X-API-Key": raw_key},
        )
        assert recalc.status_code == 200, recalc.text
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/{VERSION}/release",
            json={}, headers={"X-API-Key": raw_key},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["release_status"] == "released"
    ver = _row(db, "t-ver", VERSION)
    assert ver["v-status"] == "released"

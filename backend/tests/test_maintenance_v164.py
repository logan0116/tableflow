"""v1.6.4 维护版回归：双缺陷关系闸门（BUG-99）与已发布版本冻结（BUG-100）。

BUG-99：真实模板版本表同时有「关联的已知bug」与「本版发现」两条指向缺陷表的 relation，
旧闸门不能因同表多 relation 静默跳过缺陷校验。
BUG-100：已发布版本冻结同时认新名「关联的已知bug」与旧名「Bug管理」，并把「测试版本号」纳入冻结。
"""

from __future__ import annotations

import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed

ROOT = Path(__file__).resolve().parents[2]
HEADERS = {"X-Agent-Id": "agent-test"}

ALL_DONE = {
    "t-v-stage-plan": "done",
    "t-v-stage-test-design": "done",
    "t-v-stage-dev": "done",
    "t-v-stage-dev-accept": "done",
    "t-v-stage-test": "done",
    "t-v-stage-test-accept": "done",
}


def _load_template():
    spec = importlib.util.spec_from_file_location(
        "template_board5_maintenance_v164", ROOT / "data" / "template_board5.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def template():
    return _load_template()


def _build_seed(template, *, bug_field_name: str = "关联的已知bug") -> dict:
    tables = []
    for table in template.build_tables("t", "t"):
        fields = [
            {"id": fid, "name": name, "type": ftype, "options": options, "order": i + 1, "visible": 1}
            for i, (fid, name, ftype, options) in enumerate(table["fields"])
        ]
        if table["id"] == "t-ver":
            for field in fields:
                if field["id"] == "t-v-bug":
                    field["name"] = bug_field_name
        tables.append(
            {
                "id": table["id"],
                "name": table["name"],
                "order": table["order"],
                "kind": table.get("kind", "board"),
                "fields": fields,
                "rows": [],
            }
        )
    by_id = {t["id"]: t for t in tables}
    bug_field = next(f["id"] for f in by_id["t-ver"]["fields"] if f["name"] == bug_field_name)
    by_id["t-ver"]["rows"] = [
        {
            "id": "v1.6.2",
            "values": {
                "t-v-ver": "v1.6.2",
                "t-v-status": "released",
                **ALL_DONE,
                bug_field: ["BUG-91"],
                "t-v-test-version": "v1.6.2test",
            },
        },
        {
            "id": "v1.6.3",
            "values": {
                "t-v-ver": "v1.6.3",
                "t-v-status": "planned",
                "t-v-stage-plan": "done",
                "t-v-stage-test-design": "done",
                "t-v-stage-dev": "todo",
                "t-v-stage-dev-accept": "todo",
                "t-v-stage-test": "todo",
                "t-v-stage-test-accept": "todo",
                bug_field: ["BUG-96"],
            },
        },
    ]
    by_id["t-bug"]["rows"] = [
        {
            "id": "BUG-91",
            "values": {
                "t-b-id": "BUG-91",
                "t-b-title": "已发布版本的既有已知缺陷",
                "t-b-status": "closed",
                "t-b-found-ver": ["v1.6.1"],
            },
        },
        {
            "id": "BUG-92",
            "values": {
                "t-b-id": "BUG-92",
                "t-b-title": "另一条既有缺陷",
                "t-b-status": "closed",
                "t-b-severity": "major",
                "t-b-source": "manual",
                "t-b-found-ver": ["v1.6.1"],
                "t-b-evidence": "历史缺陷证据",
            },
        },
        {
            "id": "BUG-96",
            "values": {
                "t-b-id": "BUG-96",
                "t-b-title": "本版待清缺陷仍 open",
                "t-b-status": "open",
                "t-b-severity": "major",
                "t-b-source": "manual",
                "t-b-found-ver": ["v1.6.2"],
                "t-b-evidence": "旧缺陷证据",
            },
        },
    ]
    return {"projects": [{"id": "p-v164", "name": "v1.6.4 回归", "tables": tables}]}


@pytest.fixture()
def env(tmp_path, monkeypatch, template):
    db = tmp_path / "maintenance_v164.db"
    write_seed(db, _build_seed(template))
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    with TestClient(app) as client:
        yield client, db


@pytest.fixture()
def legacy_env(tmp_path, monkeypatch, template):
    db = tmp_path / "maintenance_v164_legacy.db"
    write_seed(db, _build_seed(template, bug_field_name="Bug管理"))
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    with TestClient(app) as client:
        yield client, db


def _row(db, table: str, row_id: str) -> dict:
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table, row_id)
        ).fetchone()
        return json.loads(raw[0]) if raw else {}
    finally:
        conn.close()


def _changes(db, table: str) -> int:
    conn = sqlite3.connect(db)
    try:
        return conn.execute(
            "SELECT count(*) FROM business_changes WHERE table_id = ?", (table,)
        ).fetchone()[0]
    finally:
        conn.close()


# ---------- BUG-99：双缺陷关系不能跳过缺陷闸门 ----------

def test_dev_gate_blocks_open_bug_with_two_bug_relations(env):
    client, db = env
    before = _changes(db, "t-ver")

    resp = client.patch(
        "/api/agent/tables/t-ver/rows/v1.6.3",
        json={"values": {"t-v-stage-dev": "done"}},
        headers=HEADERS,
    )

    assert resp.status_code == 400, resp.text
    assert "BUG-96" in resp.json()["error"]
    assert _row(db, "t-ver", "v1.6.3")["t-v-stage-dev"] == "todo"
    assert _changes(db, "t-ver") == before


def test_dev_accept_gate_blocks_unclosed_bug_with_two_bug_relations(env):
    client, db = env
    assert client.patch(
        "/api/agent/tables/t-bug/rows/BUG-96",
        json={"values": {"t-b-status": "closed"}},
        headers=HEADERS,
    ).status_code == 200
    assert client.patch(
        "/api/agent/tables/t-ver/rows/v1.6.3",
        json={"values": {"t-v-stage-dev": "done"}},
        headers=HEADERS,
    ).status_code == 200
    assert client.patch(
        "/api/agent/tables/t-bug/rows/BUG-96",
        json={"values": {"t-b-status": "fixing"}},
        headers=HEADERS,
    ).status_code == 200
    before = _changes(db, "t-ver")

    resp = client.patch(
        "/api/agent/tables/t-ver/rows/v1.6.3",
        json={"values": {"t-v-stage-dev-accept": "done"}},
        headers=HEADERS,
    )

    assert resp.status_code == 400, resp.text
    assert "BUG-96" in resp.json()["error"]
    assert _row(db, "t-ver", "v1.6.3")["t-v-stage-dev-accept"] == "todo"
    assert _changes(db, "t-ver") == before


def test_legacy_bug_field_name_gate_still_blocks(legacy_env):
    client, db = legacy_env
    resp = client.patch(
        "/api/agent/tables/t-ver/rows/v1.6.3",
        json={"values": {"t-v-stage-dev": "done"}},
        headers=HEADERS,
    )

    assert resp.status_code == 400, resp.text
    assert "BUG-96" in resp.json()["error"]
    assert _row(db, "t-ver", "v1.6.3")["t-v-stage-dev"] == "todo"


# ---------- BUG-100：已发布版本的已知集合与测试版本号冻结 ----------

def test_released_known_bugs_are_frozen(env):
    client, db = env
    before = _changes(db, "t-ver")

    resp = client.patch(
        "/api/agent/tables/t-ver/rows/v1.6.2",
        json={"values": {"t-v-bug": ["BUG-91", "BUG-92"]}},
        headers=HEADERS,
    )

    assert resp.status_code == 400, resp.text
    assert "已发布" in resp.json()["error"]
    assert _row(db, "t-ver", "v1.6.2")["t-v-bug"] == ["BUG-91"]
    assert _changes(db, "t-ver") == before


def test_released_test_version_is_frozen(env):
    client, db = env
    before = _changes(db, "t-ver")

    resp = client.patch(
        "/api/agent/tables/t-ver/rows/v1.6.2",
        json={"values": {"t-v-test-version": "v1.6.2test-tampered"}},
        headers=HEADERS,
    )

    assert resp.status_code == 400, resp.text
    assert "已发布" in resp.json()["error"]
    assert _row(db, "t-ver", "v1.6.2")["t-v-test-version"] == "v1.6.2test"
    assert _changes(db, "t-ver") == before


def test_legacy_bug_field_released_is_frozen(legacy_env):
    client, db = legacy_env
    resp = client.patch(
        "/api/agent/tables/t-ver/rows/v1.6.2",
        json={"values": {"t-v-bug": ["BUG-91", "BUG-92"]}},
        headers=HEADERS,
    )

    assert resp.status_code == 400, resp.text
    assert "已发布" in resp.json()["error"]
    assert _row(db, "t-ver", "v1.6.2")["t-v-bug"] == ["BUG-91"]


def test_planned_version_test_version_still_writable(env):
    client, _db = env
    resp = client.patch(
        "/api/agent/tables/t-ver/rows/v1.6.3",
        json={"values": {"t-v-test-version": "v1.6.3test"}},
        headers=HEADERS,
    )
    assert resp.status_code == 200, resp.text

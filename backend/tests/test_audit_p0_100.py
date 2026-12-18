"""100：复评P0第一批 R01/R02/R03/R06 正式回归（先红后绿）。"""

from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

import test_audit_p0_096 as fixture
from tableflow.app import app
from test_delivery_073 import CASE, PROJECT, RELEASE, VERSION, env as env  # noqa: F401
from test_delivery_073 import _H, _seal
from test_journey_075 import (
    _attempt,
    _delivery_row,
    _seal_ok,
    _set_test_done,
    _value,
)
from test_skill_dev_status_shortcuts_089 import _set_dev_done
from test_skill_e2e_083 import VERSION as E2E_VERSION
from test_skill_e2e_083 import run_skill, running_board, skill_board
from test_skill_test_plan_087 import _case
from test_audit_p0_096 import TestClient, _env, _row  # noqa: F401

CASE_FIELD = "tf-v-stage-test-accept"


def _fail_independent(env, delivery, rev):
    resp = _attempt(
        env, delivery, rev, operation_id="independent-counter", kind="independent",
        case_id=None, outcome="fail", expected="独立场景应能完成",
        actual="独立路径操作失败", evidence={"log": "counterexample.log"},
    )
    assert resp.status_code == 200 and resp.json()["requires_confirmation"] is True
    return resp.json()["revision"]


def test_r01_independent_failure_blocks_acceptance(env):
    delivery = _seal_ok(env)
    assert _attempt(env, delivery, 1).status_code == 200
    _fail_independent(env, delivery, 2)
    _set_test_done(env)
    resp = env.client.patch(
        f"/api/agent/tables/tf-ver/rows/{VERSION}",
        headers=_H(env.keys["b"]["key"]), json={"values": {CASE_FIELD: "done"}},
    )
    assert resp.status_code in (400, 409), resp.text
    assert "失败尝试" in resp.json()["error"]


@pytest.mark.parametrize("route", ["delivery", "version"])
def test_r01_late_failure_blocks_both_release_routes(env, route):
    from test_delivery_073 import _advance_test_accept

    delivery = _seal_ok(env)
    rev = _advance_test_accept(env)
    rev = _fail_independent(env, delivery, rev)
    if route == "delivery":
        path, body = (
            f"{RELEASE}/{delivery}/release",
            {"operation_id": "check-late", "expected_revision": rev},
        )
    else:
        path, body = f"/api/agent/projects/{PROJECT}/versions/{VERSION}/release", {}
    resp = env.client.post(path, headers=_H(env.keys["a"]["key"]), json=body)
    assert resp.status_code in (400, 409), resp.text
    assert _value(env.db, "tf-ver", VERSION).get("tf-v-status") == "planned"
    assert _delivery_row(env.db, delivery)["status"] == "sealed"


def test_r02_missing_found_count_field_blocks_release(tmp_path, monkeypatch):
    origin = fixture._board

    def missing_count(*, found):
        seed = origin(found=found)
        table = next(t for t in seed["projects"][0]["tables"] if t["id"] == "t-ver")
        table["fields"] = [f for f in table["fields"] if f["name"] != "本版发现数"]
        return seed

    monkeypatch.setattr(fixture, "_board", missing_count)
    db, identity = fixture._env(tmp_path, monkeypatch, found=False)
    with TestClient(app) as client:
        resp = client.post(
            f"/api/agent/projects/{fixture.PROJECT}/versions/{fixture.VERSION}/release",
            json={}, headers=_H(identity),
        )
    assert resp.status_code in (400, 409), resp.text
    assert fixture._row(db, "t-ver", fixture.VERSION).get("v-status") == "planned"


def test_r03_missing_design_case_blocks_fifth(tmp_path, monkeypatch):
    case_a, case_b = "C-01", "C-02"
    run_id = f"{E2E_VERSION}--{case_a}"
    run = {
        "id": run_id,
        "values": {
            "r-id": run_id, "r-case-no": case_a, "r-case": [case_a],
            "r-state": "done", "r-result": "pass", "r-evidence": "test-log",
        },
    }
    data = skill_board(
        version_id=E2E_VERSION,
        indep_accept="accepted", version_runs=[run_id],
        version_case_list=[case_a, case_b],
        cases=[_case(case_a), _case(case_b)], runs=[run],
    )
    _set_dev_done(data, 4)
    monkeypatch.setattr(fixture, "_board", lambda **kwargs: data)
    db, identity = fixture._env(tmp_path, monkeypatch, found=False)
    with TestClient(app) as client:
        resp = client.patch(
            f"/api/agent/tables/t-ver/rows/{E2E_VERSION}",
            json={"values": {"v-node-4": "done"}}, headers=_H(identity),
        )
    assert resp.status_code in (400, 409), resp.text
    assert "C-02" in resp.json()["error"]
    assert fixture._row(db, "t-ver", E2E_VERSION)["v-node-4"] == "todo"


def _http_patch(base: str, key: str, path: str, values: dict) -> tuple[int, dict]:
    import urllib.error
    import urllib.request
    data = json.dumps({"values": values}).encode()
    req = urllib.request.Request(base + path, data=data, method="PATCH")
    req.add_header("Content-Type", "application/json")
    req.add_header("X-API-Key", key)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        try:
            return exc.code, json.loads(raw)
        except ValueError:
            return exc.code, {"error": raw}


def _running_key(db, project_id: str) -> str:
    from tableflow import auth
    from tableflow.db import connect_write

    conn = connect_write(db)
    try:
        _r, raw = auth.issue_key(
            conn, "agent-tf-role", subject_id="agent-tf-role",
            project_id=project_id, scope=["init", "work", "delivery"],
        )
    finally:
        conn.close()
    return raw


def test_r06_dev_accept_rejects_duplicate_or_missing_manifest_cases(tmp_path):
    from test_skill_e2e_083 import PROJECT as E2E_PROJECT
    from test_skill_dev_status_shortcuts_089 import _set_dev_done

    for idx, manifest in enumerate((["C-01", "C-01"], ["C-01", "C-404"])):
        data = skill_board(
            version_id=E2E_VERSION, indep_accept="accepted",
            version_case_list=manifest, cases=[_case("C-01")],
        )
        _set_dev_done(data, 3)
        with running_board(data, tmp_path / f"m{idx}") as (base, db):
            key = _running_key(db, E2E_PROJECT)
            status, body = _http_patch(
                base, key, f"/api/agent/tables/t-ver/rows/{E2E_VERSION}",
                {"v-node-3": "done"},
            )
            assert status in (400, 409), body


def test_r06_manifest_frozen_after_dev_accept(tmp_path):
    from test_skill_e2e_083 import PROJECT as E2E_PROJECT
    from test_skill_dev_status_shortcuts_089 import _row as _e2e_row, _set_dev_done

    data = skill_board(
        version_id=E2E_VERSION, indep_accept="accepted",
        version_case_list=["C-01"], cases=[_case("C-01")],
    )
    _set_dev_done(data, 4)
    with running_board(data, tmp_path) as (base, db):
        key = _running_key(db, E2E_PROJECT)
        status, body = _http_patch(
            base, key, f"/api/agent/tables/t-ver/rows/{E2E_VERSION}",
            {"v-case-list": ["C-02"]},
        )
        assert status in (400, 409), body
        conn = sqlite3.connect(db)
        try:
            raw = conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-ver' AND id=?",
                (E2E_VERSION,),
            ).fetchone()[0]
        finally:
            conn.close()
        assert json.loads(raw)["v-case-list"] == ["C-01"]


def test_r06_seal_uses_design_manifest_without_runs(env):
    # ④前写入设计清单，去掉run关联，封版清单必须来自设计清单
    H_a = _H(env.keys["a"]["key"])
    patch = env.client.patch(
        f"/api/agent/tables/tf-ver/rows/{VERSION}",
        headers=H_a,
        json={"values": {"tf-v-case-list": [CASE], "tf-v-runs": []}},
    )
    assert patch.status_code == 200, patch.text
    sealed = _seal(env)
    assert sealed.status_code == 200, sealed.text
    delivery_id = sealed.json()["delivery_id"]
    manifest = env.client.get(
        f"{RELEASE}/{delivery_id}", headers=H_a
    ).json()["manifest"]
    assert CASE in manifest["cases"]
    assert CASE in manifest["acceptance_minimum"]


def test_r01_valid_sealed_version_release_updates_both_version_and_delivery(env):
    from test_delivery_073 import _advance_test_accept

    delivery = _seal_ok(env)
    _advance_test_accept(env)
    resp = env.client.post(
        f"/api/agent/projects/{PROJECT}/versions/{VERSION}/release",
        headers=_H(env.keys["a"]["key"]), json={},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["release_status"] == "released"
    assert body["delivery_status"] == "released"
    assert _value(env.db, "tf-ver", VERSION).get("tf-v-status") == "released"
    drow = _delivery_row(env.db, delivery)
    assert drow["status"] == "released"
    assert drow["revision"] == 3


def test_r02_tf_release_preflight_failure_does_not_tag_or_cleanup(monkeypatch):
    import sys
    from pathlib import Path

    skill_dir = Path(__file__).resolve().parents[2] / "skills" / "tf-release" / "scripts"
    if str(skill_dir) not in sys.path:
        sys.path.insert(0, str(skill_dir))
    import tf_release
    from test_release_close_092 import _StubClient, _StubReport, _StubTable, _args

    ver = _StubTable(rows={"v1.20.22": {"发布状态": "planned"}})
    client = _StubClient(ver)
    original = client._request

    def _request(method, path, body=None):
        if method == "POST" and path.endswith("/release/preflight"):
            client.calls.append((method, path, body))
            return {"state": "failed", "http": 409, "error": "交付资格未通过"}
        return original(method, path, body)

    client._request = _request
    called = {"tag": 0}

    def fake_tag(*args, **kwargs):
        called["tag"] += 1

    monkeypatch.setattr(tf_release, "make_client", lambda args, allowed: client)
    monkeypatch.setattr(tf_release, "_ensure_release_tag", fake_tag)
    monkeypatch.setattr(tf_release, "_ensure_github_release", lambda *a, **k: None)
    monkeypatch.setattr(tf_release, "release_repo_checks", lambda *a, **k: None)
    report = _StubReport()
    with pytest.raises(tf_release.SkillFailure):
        tf_release.main(_args(version="v1.20.22", apply=True), report)
    assert called["tag"] == 0
    assert ver.rows["v1.20.22"]["发布状态"] == "planned"


def test_r02_tf_release_readback_mismatch_stops_before_cleanup(monkeypatch):
    import sys
    from pathlib import Path

    skill_dir = Path(__file__).resolve().parents[2] / "skills" / "tf-release" / "scripts"
    if str(skill_dir) not in sys.path:
        sys.path.insert(0, str(skill_dir))
    import tf_release
    from test_release_close_092 import _StubClient, _StubReport, _StubTable, _args

    ver = _StubTable(rows={"v1.20.22": {"发布状态": "planned"}})
    client = _StubClient(ver)
    original = client._request

    def _request(method, path, body=None):
        if method == "POST" and path.endswith("/release"):
            client.calls.append((method, path, body))
            # 模拟记账返回成功但回读仍是 planned（不一致/未知）
            return {"state": "success", "http": 200,
                    "payload": {"version": "v1.20.22", "release_status": "released", "release_date": "2026-12-18"}}
        return original(method, path, body)

    client._request = _request
    cleaned = {"n": 0}
    monkeypatch.setattr(tf_release, "make_client", lambda args, allowed: client)
    monkeypatch.setattr(tf_release, "_ensure_release_tag", lambda *a, **k: None)
    monkeypatch.setattr(tf_release, "_ensure_github_release", lambda *a, **k: None)
    monkeypatch.setattr(tf_release, "release_repo_checks", lambda *a, **k: None)
    monkeypatch.setattr(tf_release, "_close_drafts", lambda *a, **k: cleaned.__setitem__("n", cleaned["n"] + 1))
    report = _StubReport()
    with pytest.raises(tf_release.SkillFailure):
        tf_release.main(_args(version="v1.20.22", apply=True), report)
    assert cleaned["n"] == 0


def test_r03_wrong_link_and_duplicate_runs_rejected(tmp_path, monkeypatch):
    from test_skill_e2e_083 import VERSION as E2E_VERSION

    case_a = "C-01"
    wrong_run = {
        "id": "wrong--C-01",
        "values": {"r-id": "wrong--C-01", "r-case-no": case_a,
                   "r-case": [case_a], "r-state": "done", "r-result": "pass",
                   "r-evidence": "test-log"},
    }
    data = skill_board(
        version_id=E2E_VERSION, indep_accept="accepted",
        version_runs=[wrong_run["id"]], version_case_list=[case_a],
        cases=[_case(case_a)], runs=[wrong_run],
    )
    _set_dev_done(data, 4)
    monkeypatch.setattr(fixture, "_board", lambda **kwargs: data)
    _db, identity = fixture._env(tmp_path, monkeypatch, found=False)
    with TestClient(app) as client:
        resp = client.patch(
            f"/api/agent/tables/t-ver/rows/{E2E_VERSION}",
            json={"values": {"v-node-4": "done"}}, headers=_H(identity),
        )
    assert resp.status_code in (400, 409), resp.text
    assert "版本前缀" in resp.json()["error"] or "不属于本版本" in resp.json()["error"]

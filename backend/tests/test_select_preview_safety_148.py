"""148-AR：tf-test-plan --select --dry-run 失败语义、零副作用与正式选版保留。"""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import urllib.request

import pytest

from test_dual_state_117_118 import PROJECT, _dual_seed
from test_skill_e2e_083 import REPO_ROOT, running_board

ADMIN = "admin-preview-148"
SCRIPT = REPO_ROOT / "skills" / "tf-test-plan" / "scripts" / "tf_test_plan.py"
VERSION = "v9.0.0"


def _identity_multi(base: str):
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
    req.add_header("X-Admin-Token", ADMIN)
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode())
    names = {a["id"]: a["name"] for a in data["agents"]}
    keys = {names[k["agent_id"]]: k["api_key"] for k in data["keys"]}
    key_ids = {names[k["agent_id"]]: k["id"] for k in data["keys"]}
    return keys, key_ids


def _run_skill(base: str, key: str | None, agent: str, args: list[str]):
    env = {
        **os.environ,
        "TF_BASE": base,
        "TF_PROJECT": PROJECT,
        "TF_ORIGIN": "agent",
        "TF_AGENT": agent,
    }
    env.pop("TF_API_KEY", None)
    if key is not None:
        env["TF_API_KEY"] = key
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True, text=True, env=env, timeout=120, cwd=str(REPO_ROOT),
    )
    report = None
    text = proc.stdout
    idx = text.find("{")
    if idx >= 0:
        try:
            report = json.loads(text[idx:])
        except json.JSONDecodeError:
            report = None
    return proc.returncode, report, proc.stdout + proc.stderr


def _snapshot(db):
    import sqlite3

    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        return {
            "delegations": [
                tuple(r) for r in conn.execute(
                    "SELECT * FROM version_delegations WHERE project_id=?"
                    " ORDER BY version_id, revision", (PROJECT,)
                ).fetchall()
            ],
            "connectivity": [
                tuple(r) for r in conn.execute(
                    "SELECT * FROM agent_connectivity_checks ORDER BY id"
                ).fetchall()
            ],
            "version": conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-ver' AND id=?", (VERSION,)
            ).fetchone()[0] if conn.execute(
                "SELECT 1 FROM row_records WHERE table_id='t-ver' AND id=?", (VERSION,)
            ).fetchone() else None,
            "audit": conn.execute("SELECT COUNT(*) FROM write_audit").fetchone()[0],
            "epoch": conn.execute(
                "SELECT write_epoch FROM project_contracts WHERE project_id=?", (PROJECT,)
            ).fetchone()[0],
            "rows": [
                tuple(r) for r in conn.execute(
                    "SELECT r.table_id, r.id, r.data FROM row_records r"
                    " JOIN tables t ON t.id=r.table_id WHERE t.project_id=?"
                    " ORDER BY r.table_id, r.id", (PROJECT,)
                ).fetchall()
            ],
        }
    finally:
        conn.close()


@contextlib.contextmanager
def _setup(tmp_path, monkeypatch):
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    seed = _dual_seed()
    seed.pop("field_ids")
    with running_board(seed, tmp_path) as (base, db):
        keys, key_ids = _identity_multi(base)
        req = urllib.request.Request(
            f"{base}/api/agent/projects/{PROJECT}/versions",
            data=json.dumps({"version": VERSION}).encode(), method="POST",
        )
        req.add_header("Content-Type", "application/json")
        req.add_header("X-API-Key", keys["D"])
        req.add_header("X-Origin", "agent")
        with urllib.request.urlopen(req, timeout=20) as resp:
            assert resp.status == 200
        yield base, db, keys, key_ids


def test_148_dry_run_zero_side_effects_and_formal_select_preserved(tmp_path, monkeypatch):
    with _setup(tmp_path, monkeypatch) as (base, db, keys, _key_ids):
        # 首次预览（尚无联测记录）：零副作用
        before = _snapshot(db)
        for key, agent in ((keys["T1"], "T1"), (keys["T2"], "T2"), (keys["T1"], "T1")):
            code, report, raw = _run_skill(
                base, key, agent,
                ["--version", VERSION, "--select", "--dry-run"],
            )
            assert code == 0, raw
            assert report and report["result"] == "success", raw
            assert report.get("writes") == []
            assert _snapshot(db) == before
        # --apply --dry-run / --dry-run --apply 任意顺序：dry-run 优先，零副作用
        for args in (
            ["--version", VERSION, "--select", "--apply", "--dry-run"],
            ["--version", VERSION, "--select", "--dry-run", "--apply"],
        ):
            code, report, raw = _run_skill(base, keys["T1"], "T1", args)
            assert code == 0, raw
            assert report and report["result"] == "success"
            assert report["mode"] == "dry-run"
            assert report.get("writes") == []
            assert _snapshot(db) == before
        # 正式选版：建立了委派/修订，并保留正常联测行为
        code, report, raw = _run_skill(
            base, keys["T1"], "T1",
            ["--version", VERSION, "--select", "--apply"],
        )
        assert code == 0, raw
        after_formal = _snapshot(db)
        assert len(after_formal["delegations"]) == len(before["delegations"]) + 1
        assert after_formal["delegations"][-1][6]
        assert after_formal["delegations"][-1][3] > (
            before["delegations"][-1][3] if before["delegations"] else 0
        )
        assert len(after_formal["connectivity"]) == len(before["connectivity"]) + 1
        assert after_formal["audit"] > before["audit"]
        # 正式后再预览仍未零副作用、不增联测/审计
        for args in (
            ["--version", VERSION, "--select", "--dry-run"],
            ["--version", VERSION, "--select", "--apply", "--dry-run"],
        ):
            code, report, raw = _run_skill(base, keys["T2"], "T2", args)
            assert code == 0, raw
            assert _snapshot(db) == after_formal


def test_148_missing_invalid_role_combo_fail_and_zero_side_effects(tmp_path, monkeypatch):
    with _setup(tmp_path, monkeypatch) as (base, db, keys, key_ids):
        before = _snapshot(db)
        # 缺凭据
        code, report, raw = _run_skill(
            base, None, "T1", ["--version", VERSION, "--select", "--dry-run"]
        )
        assert code != 0, raw
        assert report and report["result"] in ("failed", "unknown"), raw
        assert report.get("errors"), raw
        assert _snapshot(db) == before
        # 无效 Key
        bogus = "tfk_invalid_presented_key_148"
        code, report, raw = _run_skill(
            base, bogus, "T1", ["--version", VERSION, "--select", "--dry-run"]
        )
        assert code != 0, raw
        assert report and report["result"] in ("failed", "unknown")
        assert report.get("errors")
        assert bogus not in json.dumps(report, ensure_ascii=False)
        assert _snapshot(db) == before
        # 撤销 Key
        req = urllib.request.Request(
            f"{base}/api/admin/projects/{PROJECT}/keys/{key_ids['T2']}/revoke",
            data=b"{}", method="POST",
        )
        req.add_header("Content-Type", "application/json")
        req.add_header("X-Admin-Token", ADMIN)
        with urllib.request.urlopen(req, timeout=20) as resp:
            assert resp.status == 200
        revoked_before = _snapshot(db)
        code, report, raw = _run_skill(
            base, keys["T2"], "T2",
            ["--version", VERSION, "--select", "--dry-run"],
        )
        assert code != 0, raw
        assert report and report["result"] in ("failed", "unknown")
        assert report.get("errors")
        assert _snapshot(db) == revoked_before
        # 开发 Key 能力成功但角色不符
        code, report, raw = _run_skill(
            base, keys["D"], "D",
            ["--version", VERSION, "--select", "--dry-run"],
        )
        assert code != 0, raw
        assert report and report["result"] in ("failed", "unknown")
        assert report.get("errors")
        assert _snapshot(db) == revoked_before
        # 版本不存在
        code, report, raw = _run_skill(
            base, keys["T1"], "T1",
            ["--version", "v9.9.9", "--select", "--dry-run"],
        )
        assert code != 0, raw
        assert report and report["result"] in ("failed", "unknown")
        assert report.get("errors")
        assert _snapshot(db) == revoked_before
        # 非法参数组合 + apply/dry-run 组合
        for args in (
            ["--version", VERSION, "--select", "--link-case", "CASE-1", "--apply", "--dry-run"],
            ["--version", VERSION, "--select", "--link-case", "CASE-1", "--dry-run", "--apply"],
        ):
            code, report, raw = _run_skill(base, keys["T1"], "T1", args)
            assert code != 0, raw
            assert report and report["result"] in ("failed", "unknown")
            assert report.get("errors")
            assert _snapshot(db) == revoked_before
        # 正式选版在缺凭据/角色不符下同样失败且不产生半成品
        for key, agent in ((None, "T1"), (keys["D"], "D")):
            code, report, raw = _run_skill(
                base, key, agent,
                ["--version", VERSION, "--select", "--apply"],
            )
            assert code != 0, raw
            assert report and report["result"] in ("failed", "unknown")
            assert _snapshot(db) == revoked_before


def test_148_capability_malformed_unknown_managed_false_unit():
    scripts = REPO_ROOT / "skills" / "tf-test-plan" / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    import tf_test_plan as skill

    class Report:
        def __init__(self):
            self.checks = []

        def check(self, name, ok, detail=""):
            self.checks.append((name, ok, detail))

    class Stub:
        project = PROJECT

        def __init__(self, resp):
            self.resp = resp

        def _request(self, method, path):
            assert method == "GET"
            assert path.endswith("/capabilities")
            return self.resp

    cases = [
        ({"state": "failed", "http": 401, "error": "鉴权失败"}, "failed"),
        ({"state": "unknown", "http": 503, "error": "服务暂不可用"}, "unknown"),
        ({"state": "unknown", "http": 0, "error": "连接超时"}, "unknown"),
        ({"state": "success", "http": 200, "payload": {"result": "success", "data": {
            "contract": "board@8", "managed": False, "caller_role": "test"}}}, "failed"),
        ({"state": "success", "http": 200, "payload": {"result": "success", "data": {
            "contract": "board@8", "managed": True, "caller_role": "dev"}}}, "failed"),
        ({"state": "success", "http": 200, "payload": {"result": "success", "data": {
            "managed": True, "caller_role": "test"}}}, "unknown"),
        ({"state": "success", "http": 200, "payload": {"result": "success", "data": {
            "contract": "board@8", "managed": "yes", "caller_role": "test"}}}, "unknown"),
        ({"state": "success", "http": 200, "payload": {"result": "success", "data": {
            "contract": "board@8", "managed": True}}}, "failed"),
        ({"state": "success", "http": 200, "payload": {"result": "success"}}, "unknown"),
    ]
    for resp, expected_state in cases:
        with pytest.raises(skill.SkillFailure) as exc:
            skill._validate_select_capabilities(Stub(resp), Report())
        assert exc.value.state == expected_state, (resp, exc.value.state, str(exc.value))
        assert str(exc.value)
    report = Report()
    data = {"contract": "board@8", "managed": True, "caller_role": "test"}
    ok = skill._validate_select_capabilities(
        Stub({"state": "success", "http": 200, "payload": {"result": "success", "data": data}}),
        report,
    )
    assert ok == data and report.checks


def test_148_ordinary_apply_dry_run_zero_side_effects(tmp_path, monkeypatch):
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    seed = _dual_seed()
    fids = seed.pop("field_ids")
    tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
    tables["t-ver"]["rows"] = []
    tables["t-case"]["rows"][0]["values"][fids["t-case"]["来源独立需求"]] = ["REQ-1"]
    with running_board(seed, tmp_path) as (base, db):
        keys, _key_ids = _identity_multi(base)
        # 用开发 Key 建带范围版本（或直接写版本表），测试普通 apply+dry-run 不写
        req = urllib.request.Request(
            f"{base}/api/agent/projects/{PROJECT}/versions",
            data=json.dumps({"version": VERSION, "requirements": ["REQ-1"]}).encode(),
            method="POST",
        )
        req.add_header("Content-Type", "application/json")
        req.add_header("X-API-Key", keys["D"])
        req.add_header("X-Origin", "agent")
        with urllib.request.urlopen(req, timeout=20) as resp:
            assert resp.status == 200
        req = urllib.request.Request(
            f"{base}/api/agent/tables/t-ver/rows/{VERSION}",
            data=json.dumps({"values": {
                fids["t-ver"]["版本需求设计"]: "done",
            }}).encode(), method="PATCH",
        )
        req.add_header("Content-Type", "application/json")
        req.add_header("X-API-Key", keys["D"])
        req.add_header("X-Origin", "agent")
        with urllib.request.urlopen(req, timeout=20) as resp:
            assert resp.status == 200
        before = _snapshot(db)
        code, report, raw = _run_skill(
            base, keys["T1"], "T1",
            ["--version", VERSION, "--apply", "--dry-run"],
        )
        assert code == 0, raw
        assert report and report["result"] == "success"
        assert report["mode"] == "dry-run"
        assert all(
            (not isinstance(item, dict)) or item.get("state") == "skipped"
            for item in report.get("writes", [])
        )
        assert _snapshot(db) == before

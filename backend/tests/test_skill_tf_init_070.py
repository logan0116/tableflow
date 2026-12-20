"""070：tf-init 技能端到端（真实 uvicorn + 子进程 + 有效 API Key）。

覆盖规则：R-INIT-007（106-AR 专项证据）。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from test_skill_e2e_083 import PROJECT, REPO_ROOT, running_board, skill_board

from tableflow import auth
from tableflow.db import connect_write

SCRIPT = REPO_ROOT / "skills" / "tf-init" / "scripts" / "tf_init.py"


def _run(base: str, key: str | None, *args: str):
    env = {
        **os.environ,
        "TF_BASE": base,
        "TF_PROJECT": PROJECT,
        "TF_ORIGIN": "agent",
        "TF_AGENT": "agent-tf-init",
    }
    env.pop("TF_API_KEY", None)
    if key:
        env["TF_API_KEY"] = key
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True, text=True, env=env, timeout=60, cwd=str(REPO_ROOT),
    )
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        report = None
    return proc.returncode, report, proc.stdout + proc.stderr


def _post_json(base: str, path: str, payload: dict, key: str, admin_token: str | None = None) -> tuple[int, dict]:
    import urllib.error
    import urllib.request
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(base + path, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    if key:
        req.add_header("X-API-Key", key)
    token = admin_token or os.environ.get("TABLEFLOW_ADMIN_TOKEN")
    if path.endswith("/init/project") and token:
        req.add_header("X-Admin-Token", token)
    req.add_header("X-Agent-Id", "agent-tf-init")
    req.add_header("X-Origin", "agent")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        try:
            return exc.code, json.loads(raw)
        except ValueError:
            return exc.code, {"error": raw[:300]}


def _issue(db: Path, label: str, subject: str) -> str:
    conn = connect_write(db)
    try:
        _record, raw = auth.issue_key(
            conn, label, subject_id=subject, project_id=PROJECT, scope=["init"]
        )
        return raw
    finally:
        conn.close()


def _payload(key_ids: dict[str, str] | None = None) -> dict:
    ids = key_ids or {"a": "key-ref-a", "b": "key-ref-b"}
    return {
        "agents": [
            {"id": "agent-a", "name": "开发 A", "capabilities": ["dev"], "device_id": "dev-local"},
            {"id": "agent-b", "name": "验收 B", "capabilities": ["test"], "device_id": "dev-local"},
        ],
        "devices": [{"id": "dev-local", "name": "本机"}],
        "entries": [
            {"id": "e-a", "device_id": "dev-local", "agent_id": "agent-a",
             "receive_mode": "manual", "credential_ref": ids["a"]},
            {"id": "e-b", "device_id": "dev-local", "agent_id": "agent-b",
             "receive_mode": "manual", "credential_ref": ids["b"]},
        ],
        "isolation": [
            {"entry_id": "e-a", "credential": "unverified", "process": "shared",
             "data": "user_declared", "basis": "用户声明"},
            {"entry_id": "e-b", "credential": "unverified", "process": "shared",
             "data": "user_declared", "basis": "用户声明"},
        ],
        "defaults": {
            "dev": {"agent_id": "agent-a", "entry_id": "e-a"},
            "test": {"agent_id": "agent-b", "entry_id": "e-b"},
        },
        "settings": {"coordinator": "本机", "archive": "release/", "test_site": "本机测试卷"},
        "managed_pilot": True,
    }


def test_tf_init_onboard_builds_team_without_default_pair_or_drill(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", "admin-onboard-token")
    with running_board(skill_board(), tmp_path) as (base, db):
        code, report, raw = _run(base, None, "onboard", "--device-ip", "192.168.1.118",
                                 "--dev-name", "开发 A", "--test-name", "测试 B", "--apply")
        assert code == 0, raw
        assert report["result"] == "success"
        assert len(report["prompts"]) == 2
        assert report["prompts"][0]["role"] == "开发"
        assert report["prompts"][1]["role"] == "测试"
        assert report["readback"]["managed_pilot"] is True
        assert not report["readback"]["defaults"].get("dev")
        assert not report["readback"]["defaults"].get("test")
        # onboard 创建项目层团队并开启受管试点；不设项目默认对，不执行联测
        import urllib.request
        init = json.loads(urllib.request.urlopen(f"{base}/api/projects/{PROJECT}/init").read())
        assert sorted(a["role"] for a in init["agents"]) == ["dev", "test"]
        assert init["managed_pilot"] is True
        assert not init["defaults"].get("dev")
        assert not init["defaults"].get("test")
        conn = __import__("sqlite3").connect(db)
        try:
            assert conn.execute("SELECT COUNT(*) FROM init_drills").fetchone()[0] == 0
        finally:
            conn.close()


def test_tf_init_onboard_creates_many_devices_and_agents(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", "admin-onboard-token")
    roster = {
        "devices": [
            {"name": "开发机1", "ip": "192.168.1.101", "agents": [{"name": "开发 A1", "role": "dev"}]},
            {"name": "开发机2", "ip": "192.168.1.102", "agents": [
                {"name": "开发 A2", "role": "dev"},
                {"name": "开发 A3", "role": "开发"},
            ]},
            {"name": "空设备", "ip": "192.168.1.103", "agents": []},
            {"name": "开发机4", "ip": "192.168.1.104", "agents": [{"name": "开发 A4", "role": "dev"}]},
            {"name": "开发机5", "ip": "192.168.1.105", "agents": [{"name": "开发 A5", "role": "dev"}]},
            {"name": "测试机", "ip": "192.168.1.120", "agents": [{"name": "测试 X", "role": "test"}]},
        ]
    }
    with running_board(skill_board(), tmp_path) as (base, db):
        code, report, raw = _run(
            base, None, "onboard", "--json", json.dumps(roster, ensure_ascii=False), "--apply"
        )
        assert code == 0, raw
        assert report["result"] == "success"
        assert report["readback"]["managed_pilot"] is True
        assert not report["readback"]["defaults"].get("dev")
        assert not report["readback"]["defaults"].get("test")
        assert len(report["readback"]["devices"]) == 6
        assert len(report["readback"]["agents"]) == 6
        assert len(report["prompts"]) == 6
        devices = {item["name"]: item["id"] for item in report["readback"]["devices"]}
        by_device: dict[str, list[str]] = {name: [] for name in devices}
        for item in report["readback"]["entries"]:
            by_device[next(name for name, dev_id in devices.items() if dev_id == item["device_id"])].append(item["agent_id"])
        assert by_device["开发机2"] and len(by_device["开发机2"]) == 2
        assert by_device["空设备"] == []
        assert sorted(item["role"] for item in report["readback"]["agents"]) == ["dev"] * 5 + ["test"]
        conn = __import__("sqlite3").connect(db)
        try:
            assert conn.execute("SELECT COUNT(*) FROM init_drills").fetchone()[0] == 0
        finally:
            conn.close()


def test_tf_init_connect_records_agent_platform_check(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", "admin-init-connect-token")
    with running_board(skill_board(), tmp_path) as (base, db):
        conn = connect_write(db)
        try:
            rec_a, raw_a = auth.issue_key(
                conn, "agent-a-dev", subject_id="agent-a", project_id=PROJECT, scope=["init"]
            )
            rec_b, _raw_b = auth.issue_key(
                conn, "agent-b-dev", subject_id="agent-b", project_id=PROJECT, scope=["init"]
            )
        finally:
            conn.close()
        payload = _payload({"a": rec_a["id"], "b": rec_b["id"]})
        payload["managed_pilot"] = True
        payload["defaults"] = {}
        # 旧 project 命令已清退；测试直接经受管项目保存接口准备拓扑。
        status, body = _post_json(
            base, f"/api/agent/projects/{PROJECT}/init/project", payload, raw_a
        )
        assert status == 200, body

        code, report, raw = _run(base, raw_a, "connect", "--dry-run")
        assert code == 0 and report["mode"] == "preview", raw
        conn = connect_write(db)
        try:
            assert conn.execute(
                "SELECT COUNT(*) FROM init_connectivity_checks"
            ).fetchone()[0] == 0
        finally:
            conn.close()

        code, report, raw = _run(base, raw_a, "connect", "--apply")
        assert code == 0, raw
        assert report["result"] == "success"
        check = report["readback"]
        assert check["agent_id"] == "agent-a"
        assert check["key_id"] == rec_a["id"]
        assert check["entry_id"] == "e-a"
        assert check["device_id"] == "dev-local"
        assert check["checked_at"]

        import urllib.request
        init = json.loads(urllib.request.urlopen(f"{base}/api/projects/{PROJECT}/init").read())
        entries = {item["id"]: item for item in init["entries"]}
        assert entries["e-a"]["verification"] == "verified"
        assert entries["e-b"]["verification"] == "not_drilled"

        code, report, raw = _run(
            base, raw_a, "connect", "--entry", "e-b", "--apply"
        )
        assert code == 1, raw

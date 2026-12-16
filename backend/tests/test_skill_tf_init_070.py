"""070：tf-init 技能端到端（真实 uvicorn + 子进程 + 有效 API Key）。"""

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
        "managed_pilot": False,
    }


def test_tf_init_project_drill_version_flow(tmp_path) -> None:
    with running_board(skill_board(), tmp_path) as (base, db):
        key_a = _issue(db, "agent-a-dev", "agent-a")
        key_b = _issue(db, "agent-b-dev", "agent-b")
        version = "v0.8.3"
        payload = _payload()
        project_file = tmp_path / "project.json"
        project_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

        # 只读预览不写业务，且不需要 key
        code, report, raw = _run(base, None, "project", "--payload", str(project_file), "--dry-run")
        assert code == 0 and report["mode"] == "preview", raw
        code, report, raw = _run(base, None, "project", "--show")
        assert code == 0 and report["project_state"]["config_revision"] == 0, raw

        # 没有有效 API Key 的写入被拒
        code, report, raw = _run(base, None, "project", "--payload", str(project_file), "--apply")
        assert code == 1 and "API Key" in report["error"], raw

        # 保存草稿
        code, report, raw = _run(base, key_a, "project", "--payload", str(project_file), "--apply")
        assert code == 0, raw
        assert report["readback"]["config_revision"] == 1
        assert report["readback"]["managed_pilot"] is False

        # 收件演练 A→B→A
        code, report, raw = _run(
            base, key_a, "drill", "--action", "send", "--apply",
            "--from-agent", "agent-a", "--to-agent", "agent-b",
            "--from-entry", "e-a", "--to-entry", "e-b",
            "--piece", '{"nonce":"n1"}',
        )
        assert code == 0, raw
        drill_id = report["readback"]["drill_id"]
        code, report, raw = _run(
            base, key_b, "drill", "--action", "claim", "--apply",
            "--drill-id", drill_id, "--entry", "e-b",
        )
        assert code == 0, raw
        code, report, raw = _run(
            base, key_b, "drill", "--action", "respond", "--apply",
            "--drill-id", drill_id, "--entry", "e-b",
            "--response", '{"verified":true}',
        )
        assert code == 0, raw
        code, report, raw = _run(
            base, key_a, "drill", "--action", "ack", "--apply",
            "--drill-id", drill_id, "--entry", "e-a",
        )
        assert code == 0, raw
        code, report, raw = _run(
            base, None, "drill", "--action", "list", "--agent", "agent-a", "--status", "acknowledged"
        )
        assert code == 0 and len(report["readback"]["drills"]) == 1, raw

        # 启用受管试点（已联测）
        payload["managed_pilot"] = True
        project_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        code, report, raw = _run(base, key_a, "project", "--payload", str(project_file), "--apply")
        assert code == 0, raw
        assert report["readback"]["managed_pilot"] is True
        assert report["readback"]["config_revision"] == 2

        # 第一灯前版本委派：默认沿用；重复提交幂等
        code, report, raw = _run(base, key_a, "version", "--version", version, "--use-defaults", "--apply")
        assert code == 0, raw
        assert report["readback"]["status"] == "effective"
        assert report["readback"]["revision"] == 1
        assert report["readback"]["first_work"]["agent_id"] == "agent-a"
        code, report, raw = _run(base, key_a, "version", "--version", version, "--use-defaults", "--apply")
        assert code == 0, raw
        assert report["readback"]["revision"] == 1
        # 预览不写业务
        code, report, raw = _run(base, key_a, "version", "--version", version, "--use-defaults")
        assert code == 0 and report["mode"] == "preview", raw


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


def test_tf_init_connect_records_agent_platform_check(tmp_path) -> None:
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
        project_file = tmp_path / "connect-project.json"
        project_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        code, report, raw = _run(
            base, raw_a, "project", "--payload", str(project_file), "--apply"
        )
        assert code == 0, raw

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

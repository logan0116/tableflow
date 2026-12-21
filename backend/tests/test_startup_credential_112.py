"""112-AR：tf-init 四步启动、独立凭据交付与幂等恢复回归。"""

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
ADMIN = "admin-startup-112"


def _bind_board8(db) -> None:
    import sqlite3

    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "INSERT INTO project_contracts"
            " (project_id, contract, contract_revision, contract_digest, bound_at, migration_id, write_epoch)"
            " VALUES (?, 'board@8/protocol@5', 1, '', '2026-12-21T00:00:00+08:00', NULL, 0)",
            (PROJECT,),
        )
        conn.commit()
    finally:
        conn.close()


def _run_init(base: str, *args: str):
    env = {
        **os.environ,
        "TF_BASE": base,
        "TF_PROJECT": PROJECT,
        "TF_ORIGIN": "agent",
        "TF_AGENT": "agent-startup-112",
        "TF_ADMIN_TOKEN": ADMIN,
        "TABLEFLOW_ADMIN_TOKEN": ADMIN,
    }
    env.pop("TF_API_KEY", None)
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True, text=True, env=env, timeout=120, cwd=str(REPO_ROOT),
    )
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        report = None
    return proc.returncode, report, proc.stdout + proc.stderr


def _identity(client, base: str) -> dict:
    import urllib.request

    with urllib.request.urlopen(f"{base}/api/projects/{PROJECT}/identity", timeout=10) as resp:
        return json.loads(resp.read().decode())


def test_tf_init_creates_separate_credentials_and_idempotent_rerun(tmp_path, monkeypatch):
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    cred_dir = tmp_path / "credentials"
    with running_board(skill_board(), tmp_path) as (base, db):
        _bind_board8(db)
        code, report, raw = _run_init(
            base, "init", "--credential-dir", str(cred_dir), "--apply"
        )
        assert code == 0, raw
        assert report["result"] == "success"
        files = report["credential_files"]
        assert set(files) == {"dev", "test"}
        assert set(p.name for p in cred_dir.iterdir()) == {"dev.json", "test.json"}
        payloads = {role: json.loads(Path(path).read_text(encoding="utf-8")) for role, path in files.items()}
        assert payloads["dev"]["role"] == "dev" and payloads["test"]["role"] == "test"
        assert payloads["dev"]["api_key"] != payloads["test"]["api_key"]
        for role, data in payloads.items():
            assert data["project"] == PROJECT
            assert data["api_key"].startswith("tfk_")
            # 每个文件只含一个 Agent 的 Key，不存在合并凭据
            assert sum(1 for r in payloads.values() if r["api_key"] == data["api_key"]) == 1
        assert len(report["prompts"]) == 2
        assert {p["role"] for p in report["prompts"]} == {"开发", "测试"}
        blob = raw + json.dumps(report, ensure_ascii=False)
        assert payloads["dev"]["api_key"] not in blob
        assert payloads["test"]["api_key"] not in blob
        view = _identity(None, base)
        assert view["identity_model"] is True
        assert len(view["agents"]) == 2 and len(view["keys"]) == 2
        first_agents = {a["role"]: a["id"] for a in view["agents"]}
        first_keys = {k["role"]: k["id"] for k in view["keys"]}
        # 重跑幂等：不重复创建 Agent/Key，仍生成两个独立凭据文件与提示
        code2, report2, raw2 = _run_init(
            base, "init", "--credential-dir", str(cred_dir), "--apply"
        )
        assert code2 == 0, raw2
        view2 = _identity(None, base)
        assert {a["role"]: a["id"] for a in view2["agents"]} == first_agents
        assert {k["role"]: k["id"] for k in view2["keys"]} == first_keys
        assert len(view2["agents"]) == 2 and len(view2["keys"]) == 2
        assert len(report2["prompts"]) == 2


def test_tf_init_recovers_partial_identity_without_rotating_existing_key(tmp_path, monkeypatch):
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    cred_dir = tmp_path / "credentials-partial"
    with running_board(skill_board(), tmp_path) as (base, db):
        _bind_board8(db)
        conn = connect_write(db)
        try:
            conn.execute(
                "INSERT INTO project_agents (id, project_id, name, role, status, created_at)"
                " VALUES ('agent-predev', ?, '开发 Agent', 'dev', 'active', '2026-12-20T00:00:00+08:00')",
                (PROJECT,),
            )
            record, plaintext = auth.issue_key(
                conn, "开发 Agent", subject_id="agent-predev", project_id=PROJECT,
                scope=["init", "work", "delivery"], by="admin", commit=False,
                origin="human-request", vault_token=ADMIN,
            )
            conn.commit()
        finally:
            conn.close()
        code, report, raw = _run_init(
            base, "init", "--credential-dir", str(cred_dir), "--apply"
        )
        assert code == 0, raw
        assert report["result"] == "success"
        assert Path(report["credential_files"]["dev"]).is_file()
        assert Path(report["credential_files"]["test"]).is_file()
        view = _identity(None, base)
        assert sorted(a["role"] for a in view["agents"]) == ["dev", "test"]
        dev_key = json.loads(Path(report["credential_files"]["dev"]).read_text(encoding="utf-8"))
        assert dev_key["agent_id"] == "agent-predev"
        assert dev_key["key_id"] == record["id"]
        assert dev_key["api_key"] == plaintext
        assert len(view["keys"]) == 2


def test_key_reveal_records_audit_without_plaintext(tmp_path, monkeypatch):
    """112-AR-C05：授权取回单把 Key 明文必须记录 write_audit 且不泄露明文。"""
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    cred_dir = tmp_path / "credentials-reveal"
    with running_board(skill_board(), tmp_path) as (base, db):
        _bind_board8(db)
        import urllib.request
        import urllib.error

        code, report, raw = _run_init(base, "init", "--credential-dir", str(cred_dir), "--apply")
        assert code == 0, raw
        identity = _identity(None, base)
        dev_key = next(k for k in identity["keys"] if k["role"] == "dev")
        conn = connect_write(db)
        try:
            before = conn.execute(
                "SELECT COUNT(*) FROM write_audit WHERE action='key.reveal' AND target=?",
                (dev_key["id"],),
            ).fetchone()[0]
        finally:
            conn.close()
        # 未授权：不返回明文，写失败审计
        req = urllib.request.Request(
            f"{base}/api/admin/projects/{PROJECT}/keys/{dev_key['id']}/secret"
        )
        try:
            urllib.request.urlopen(req, timeout=10)
            raise AssertionError("未授权取回应失败")
        except urllib.error.HTTPError as exc:
            assert exc.code == 401
        # 授权：返回该单把 Key 明文并写成功审计，审计不含明文
        req = urllib.request.Request(
            f"{base}/api/admin/projects/{PROJECT}/keys/{dev_key['id']}/secret"
        )
        req.add_header("X-Admin-Token", ADMIN)
        with urllib.request.urlopen(req, timeout=10) as resp:
            secret = json.loads(resp.read().decode())["secret"]
        assert secret.startswith("tfk_")
        conn = connect_write(db)
        try:
            rows = conn.execute(
                "SELECT action, target, result, payload, error FROM write_audit"
                " WHERE action='key.reveal' AND target=? ORDER BY id",
                (dev_key["id"],),
            ).fetchall()
            after = len(rows)
            assert after >= before + 1
            assert any(r["result"] == "success" for r in rows)
            blob = " ".join(
                f"{r['payload'] or ''} {r['error'] or ''}" for r in rows
            )
            assert secret not in blob
        finally:
            conn.close()

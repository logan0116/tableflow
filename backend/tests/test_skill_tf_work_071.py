"""071：tf-work 技能端到端（真实 uvicorn + 子进程 + 有效 API Key）。"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import urllib.request
from pathlib import Path

from test_skill_e2e_083 import PROJECT, REPO_ROOT, VERSION, running_board, skill_board
from test_work_071 import _insert_init_state, _issue

SCRIPT = REPO_ROOT / "skills" / "tf-work" / "scripts" / "tf_work.py"


def _run(base: str, key: str | None, *args: str):
    env = {
        **os.environ,
        "TF_BASE": base,
        "TF_PROJECT": PROJECT,
        "TF_ORIGIN": "agent",
        "TF_AGENT": "agent-tf-work",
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


def _create_work(base: str, key: str) -> dict:
    body = json.dumps({
        "version_id": VERSION,
        "required_role": "test",
        "title": "验收 v1.8.0 交付",
        "summary": "A 交接待验收",
        "materials": [{"kind": "file", "ref": "release/_a-v180/pkg.tar"}],
        "checkpoint": {"stage": "handoff"},
        "priority": 20,
        "operation_id": "create-tfwork-1",
        "expected_revision": 1,
    }, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        f"{base}/api/agent/v3/projects/{PROJECT}/work", data=body, method="POST",
        headers={"Content-Type": "application/json", "X-API-Key": key},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def test_tf_work_next_claim_ask_reply_flow(tmp_path) -> None:
    with running_board(skill_board(), tmp_path) as (base, db):
        _insert_init_state(db)
        key_a = _issue(db, "agent-a-dev", "agent-a", ["work", "init"])["key"]
        key_b = _issue(db, "agent-b-dev", "agent-b", ["work"])["key"]
        conn = sqlite3.connect(db)
        try:
            now = "2026-12-16T00:00:00+08:00"
            conn.execute(
                "INSERT INTO version_delegations"
                " (project_id, version_id, revision, dev_agent, dev_entry,"
                "  test_agent, test_entry, project_revision, source, status,"
                "  created_at, created_by)"
                " VALUES (?, ?, 1, 'agent-a', 'e-a', 'agent-b', 'e-b', 1,"
                "  'project_default', 'effective', ?, 'agent-a')",
                (PROJECT, VERSION, now),
            )
            conn.commit()
        finally:
            conn.close()
        created = _create_work(base, key_a)
        work_id = created["work_id"]

        # 启动先 next：不需要任务号，读取不占用任务。
        code, report, raw = _run(base, key_b, "next")
        assert code == 0, raw
        assert report["readback"]["next"]["id"] == work_id
        conn = sqlite3.connect(db)
        assert conn.execute(
            "SELECT COUNT(*) FROM work_claims WHERE work_id = ?", (work_id,)
        ).fetchone()[0] == 0
        conn.close()

        # 预览不写业务。
        code, report, raw = _run(base, key_b, "claim", "--work", work_id,
                                 "--operation-id", "preview-1")
        assert code == 0 and report["mode"] == "preview", raw
        conn = sqlite3.connect(db)
        assert conn.execute(
            "SELECT COUNT(*) FROM work_claims WHERE work_id = ?", (work_id,)
        ).fetchone()[0] == 0
        conn.close()

        # 领取（自动回读 expected_revision）。
        code, report, raw = _run(base, key_b, "claim", "--work", work_id,
                                 "--operation-id", "claim-tfwork-1", "--apply")
        assert code == 0, raw
        claim_id = report["readback"]["claim_id"]
        assert report["readback"]["attempt"] == 1

        # 检查点。
        code, report, raw = _run(base, key_b, "checkpoint", "--work", work_id,
                                 "--claim-id", str(claim_id), "--apply",
                                 "--checkpoint-json", '{"step": "half"}',
                                 "--operation-id", "cp-tfwork-1")
        assert code == 0, raw
        assert report["readback"]["revision"] == 3

        # 提问并退出：原工作等待答复，对侧出现可领取事项。
        code, report, raw = _run(base, key_b, "ask", "--work", work_id,
                                 "--claim-id", str(claim_id), "--apply",
                                 "--question", "证据 X 的定位缺失",
                                 "--checkpoint-json", '{"step": "waiting"}',
                                 "--operation-id", "ask-tfwork-1")
        assert code == 0, raw
        question_id = report["readback"]["question_work_id"]
        code, report, raw = _run(base, key_b, "next")
        assert code == 0, raw
        assert report["readback"]["next"] is None
        assert work_id in [w["id"] for w in report["readback"]["waiting"]]

        # A 从待办领取问题事项并答复。
        code, report, raw = _run(base, key_a, "next")
        assert code == 0, raw
        assert report["readback"]["next"]["id"] == question_id
        code, report, raw = _run(base, key_a, "claim", "--work", question_id,
                                 "--apply", "--operation-id", "claim-q-1")
        assert code == 0, raw
        q_claim = report["readback"]["claim_id"]
        code, report, raw = _run(base, key_a, "reply", "--work", question_id,
                                 "--claim-id", str(q_claim), "--apply",
                                 "--answer", "证据位于 release/x/report.md",
                                 "--materials-json", '[{"kind": "file", "ref": "release/x/report.md"}]',
                                 "--operation-id", "reply-tfwork-1")
        assert code == 0, raw
        assert report["readback"]["parent_status"] == "ready"

        # B 重启回到原工作并看到答复；原责任不变。
        code, report, raw = _run(base, key_b, "next")
        assert code == 0, raw
        assert report["readback"]["next"]["id"] == work_id
        code, report, raw = _run(base, key_b, "show", "--work", work_id)
        assert code == 0, raw
        assert report["readback"]["required_role"] == "test"
        assert any(e["kind"] == "reply" for e in report["readback"]["events"])
        # 回执查询。
        code, report, raw = _run(base, key_b, "receipt", "--operation-id", "cp-tfwork-1")
        assert code == 0, raw
        assert report["readback"]["action"] == "work.checkpoint"


def test_tf_work_create_preview_and_apply(tmp_path) -> None:
    with running_board(skill_board(), tmp_path) as (base, db):
        _insert_init_state(db)
        key_a = _issue(db, "agent-a-dev", "agent-a", ["work", "init"])["key"]
        conn = sqlite3.connect(db)
        try:
            now = "2026-12-16T00:00:00+08:00"
            conn.execute(
                "INSERT INTO version_delegations"
                " (project_id, version_id, revision, dev_agent, dev_entry,"
                "  test_agent, test_entry, project_revision, source, status,"
                "  created_at, created_by)"
                " VALUES (?, ?, 1, 'agent-a', 'e-a', 'agent-b', 'e-b', 1,"
                "  'project_default', 'effective', ?, 'agent-a')",
                (PROJECT, VERSION, now),
            )
            conn.commit()
        finally:
            conn.close()
        code, report, raw = _run(
            base, key_a, "create", "--version", VERSION, "--role", "test",
            "--title", "验收 v1.0.0 交付", "--summary", "交接",
            "--materials-json", '[{"kind":"file","ref":"release/pkg.tar"}]',
            "--operation-id", "create-tfwork-cli-1", "--expected-revision", "1",
        )
        assert code == 0 and report["mode"] == "preview", raw
        code, report, raw = _run(
            base, key_a, "create", "--version", VERSION, "--role", "test",
            "--title", "验收 v1.0.0 交付", "--summary", "交接",
            "--materials-json", '[{"kind":"file","ref":"release/pkg.tar"}]',
            "--operation-id", "create-tfwork-cli-2", "--apply",
        )
        assert code == 0, raw
        work_id = report["readback"]["work_id"]
        conn = sqlite3.connect(db)
        try:
            row = conn.execute(
                "SELECT id, status, source FROM work_items WHERE id = ?", (work_id,)
            ).fetchone()
        finally:
            conn.close()
        assert row == (work_id, "ready", "handoff")

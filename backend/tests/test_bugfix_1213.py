"""v1.21.3 修复缺陷回归：BUG-v1.21.1-01 / BUG-v1.21.1-02。"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import urllib.request
from pathlib import Path

from test_skill_e2e_083 import PROJECT, REPO_ROOT, VERSION, run_skill, running_board, skill_board

INIT_SCRIPT = REPO_ROOT / "skills" / "tf-init" / "scripts" / "tf_init.py"


def _run_init(base: str, *args: str):
    env = {
        **os.environ,
        "TF_BASE": base,
        "TF_PROJECT": PROJECT,
        "TF_ORIGIN": "agent",
        "TF_AGENT": "agent-tf-init",
        "TF_ADMIN_TOKEN": "admin-bugfix-1213",
        "TABLEFLOW_ADMIN_TOKEN": "admin-bugfix-1213",
    }
    env.pop("TF_API_KEY", None)
    proc = subprocess.run(
        [sys.executable, str(INIT_SCRIPT), *args],
        capture_output=True, text=True, env=env, timeout=120, cwd=str(REPO_ROOT),
    )
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        report = None
    return proc.returncode, report, proc.stdout + proc.stderr


def _post_json(base: str, path: str, payload: dict, admin: str) -> tuple[int, dict]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(base + path, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("X-Admin-Token", admin)
    req.add_header("X-Agent-Id", "agent-tf-init")
    req.add_header("X-Origin", "agent")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.status, json.loads(resp.read().decode())


def _init_view(base: str) -> dict:
    with urllib.request.urlopen(f"{base}/api/projects/{PROJECT}/init", timeout=20) as resp:
        return json.loads(resp.read().decode())


def _row(db: Path, table_id: str, row_id: str) -> dict:
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id=? AND id=?", (table_id, row_id)
        ).fetchone()
    finally:
        conn.close()
    return json.loads(raw[0]) if raw else {}


def _table_rows(db: Path, table_id: str) -> dict[str, dict]:
    conn = sqlite3.connect(db)
    try:
        rows = conn.execute(
            "SELECT id, data FROM row_records WHERE table_id=?", (table_id,)
        ).fetchall()
    finally:
        conn.close()
    return {rid: json.loads(data) for rid, data in rows}


def _bug_board():
    version = {"id": VERSION, "values": {
        "v-version": VERSION, "v-status": "planned",
        **{f"v-node-{i}": "done" for i in range(6)},
        "v-indep": [], "v-dep": [], "v-runs": [], "v-bug": [],
        "v-test-version": f"{VERSION}test",
    }}
    data = skill_board(versions=[version])
    ver = next(t for t in data["projects"][0]["tables"] if t["id"] == "t-ver")
    ver["fields"] += [
        {"id": "v-close-reason", "name": "关闭理由", "type": "text", "options": None, "order": 16, "visible": 1},
        {"id": "v-closed-at", "name": "关闭时间", "type": "datetime", "options": None, "order": 17, "visible": 1},
    ]
    return data


def test_bug_1211_01_onboard_resumes_after_interruption(tmp_path, monkeypatch) -> None:
    """BUG-v1.21.1-01：已有部分设备时重跑 onboard 回读已建项、续建且不重复。"""
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", "admin-bugfix-1213")
    token = "admin-bugfix-1213"
    with running_board(skill_board(), tmp_path) as (base, _db):
        status, _body = _post_json(
            base, f"/api/admin/projects/{PROJECT}/devices",
            {"name": "中断设备", "ip": "10.9.9.9"}, token,
        )
        assert status == 200
        cred = tmp_path / "onboard-cred.json"
        args = [
            "onboard", "--device-ip", "10.9.9.10", "--dev-name", "开发 B",
            "--test-name", "测试 B", "--credential-file", str(cred), "--apply",
        ]
        code, report, raw = _run_init(base, *args)
        assert code == 0, raw
        assert report["result"] == "success"
        assert report["readback"]["resumed"] is True
        assert len(report["prompts"]) == 2
        view = _init_view(base)
        assert sorted(d["name"] for d in view["devices"]) == ["中断设备", "本机"]
        assert len(view["agents"]) == 2 and len(view["entries"]) == 2
        assert cred.is_file()
        # 重放恢复：不重复创建设备/Agent，仍为原拓扑并生成两条启动提示。
        code2, report2, raw2 = _run_init(base, *args)
        assert code2 == 0, raw2
        assert report2["result"] == "success"
        assert len(report2["prompts"]) == 2
        view2 = _init_view(base)
        assert len(view2["devices"]) == 2
        assert len(view2["agents"]) == 2
        assert len(view2["entries"]) == 2


def test_bug_1211_02_register_reconciles_after_version_drop_failure(tmp_path, monkeypatch) -> None:
    """BUG-v1.21.1-02：版本处置失败保留 Bug/关联用例，重试只补未完成版本处置。"""
    fake_skills = tmp_path / "fake-skills"
    fake_skills.mkdir()
    for item in (REPO_ROOT / "skills").iterdir():
        if item.name == "tf-release":
            continue
        os.symlink(item, fake_skills / item.name)
    fake_release = fake_skills / "tf-release" / "scripts"
    fake_release.mkdir(parents=True)
    marker = tmp_path / "release-marker"
    real_release = REPO_ROOT / "skills" / "tf-release" / "scripts" / "tf_release.py"
    (fake_release / "tf_release.py").write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, pathlib, sys\n"
        "marker = pathlib.Path(os.environ['TF_FAKE_RELEASE_MARKER'])\n"
        "if not marker.exists():\n"
        "    marker.write_text('failed', encoding='utf-8')\n"
        "    print(json.dumps({'result': 'failed', 'errors': ['simulated version drop failure']}))\n"
        "    sys.exit(1)\n"
        "os.execv(sys.executable, [sys.executable, os.environ['TF_FAKE_REAL_RELEASE'], *sys.argv[1:]])\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("TF_SKILLS_DIR", str(fake_skills))
    monkeypatch.setenv("TF_FAKE_RELEASE_MARKER", str(marker))
    monkeypatch.setenv("TF_FAKE_REAL_RELEASE", str(real_release))
    args = [
        "--bug", "--title", "版本处置失败恢复", "--severity", "major",
        "--source", "manual", "--found-version", VERSION, "--evidence", "复现步骤",
    ]
    with running_board(_bug_board(), tmp_path) as (base, db):
        code, preview, raw = run_skill("tf-register", args, base=base)
        assert code == 0, raw
        cid = preview["confirmation_id"]
        code, failed, fail_raw = run_skill(
            "tf-register", args + ["--apply", "--confirm", cid], base=base
        )
        assert code != 0, fail_raw
        bugs = _table_rows(db, "t-bug")
        assert list(bugs) == [f"BUG-{VERSION}-01"]
        bug_id = next(iter(bugs))
        assert bugs[bug_id].get("b-linked") or bugs[bug_id].get("b-cases") is not None
        cases_after_fail = _table_rows(db, "t-case")
        assert len(cases_after_fail) == 1
        version = _row(db, "t-ver", VERSION)
        assert version.get("v-node-5") == "done" and version.get("v-status") == "planned"

        code2, preview2, raw2 = run_skill("tf-register", args, base=base)
        assert code2 == 0, raw2
        assert preview2["confirmation"][0]["action"] == "reconcile"
        code3, applied3, raw3 = run_skill(
            "tf-register", args + ["--apply", "--confirm", preview2["confirmation_id"]], base=base
        )
        assert code3 == 0, raw3
        assert len(_table_rows(db, "t-bug")) == 1
        assert len(_table_rows(db, "t-case")) == 1
        version2 = _row(db, "t-ver", VERSION)
        assert version2.get("v-node-5") == "failed"
        assert version2.get("v-status") == "dropped"

"""073：tf-dev-check 封版端到端（真实 uvicorn + 子进程 + 有效 API Key）。

验证受管项目的第四灯：缺构建回执时第四灯不完成、不建唯一验收待办；
补齐回执/归档/来源后一次提交同时完成封版、第四灯与唯一主验收待办，
同操作号重试返回原交付、不产生第二份。
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from test_delivery_073 import (
    PROJECT,
    RELEASE,
    VERSION,
    _insert_init_state,
    _issue,
    _seed_data,
)
from test_skill_e2e_083 import REPO_ROOT, running_board

SCRIPT = REPO_ROOT / "skills" / "tf-dev-check" / "scripts" / "tf_dev_check.py"


def _run(base: str, key: str, *args: str):
    env = {
        **os.environ,
        "TF_BASE": base,
        "TF_PROJECT": PROJECT,
        "TF_ORIGIN": "agent",
        "TF_AGENT": "agent-a-dev",
        "TF_API_KEY": key,
    }
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True, text=True, env=env, timeout=90, cwd=str(REPO_ROOT),
    )
    try:
        report = json.loads(proc.stdout[proc.stdout.find("{"):])
    except (ValueError, json.JSONDecodeError):
        report = None
    return proc.returncode, report, proc.stdout + proc.stderr


def _seed_without_spec() -> dict:
    data = copy.deepcopy(_seed_data())
    ver_table = next(t for t in data["projects"][0]["tables"] if t["id"] == "tf-ver")
    row = ver_table["rows"][0]
    row["values"]["tf-v-indep"] = []
    return data


def _count(db: Path, sql: str) -> int:
    conn = sqlite3.connect(db)
    try:
        return conn.execute(sql).fetchone()[0]
    finally:
        conn.close()


def test_tf_dev_check_seal_requires_receipt_then_seals_once(tmp_path, monkeypatch) -> None:
    release_dir = tmp_path / "release"
    artifact = release_dir / "sealed" / VERSION / "pkg.tar"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_bytes(b"skill-seal-artifact")
    digest = "sha256:" + hashlib.sha256(artifact.read_bytes()).hexdigest()
    monkeypatch.setenv("TABLEFLOW_RELEASE_DIR", str(release_dir))
    with running_board(_seed_without_spec(), tmp_path) as (base, db):
        _insert_init_state(db)
        dev = _issue(db, "agent-a-dev", "agent-a", ["delivery", "work"])["key"]
        common = [
            "--version", VERSION, "--seal", "--source-commit", "a" * 40,
            "--artifact-ref", f"sealed/{VERSION}/pkg.tar",
            "--artifact-digest", digest,
            "--default-line", "main", "--base-line", "v1.9.0-base",
        ]
        # 缺构建回执：第四灯不能完成，不创建验收任务。
        code, report, raw = _run(base, dev, *common)
        assert code == 1, raw
        assert report and report["result"] == "failed"
        assert "构建回执" in report.get("errors", [""])[0]
        assert _count(db, "SELECT COUNT(*) FROM deliveries") == 0
        assert _count(db, "SELECT COUNT(*) FROM work_items WHERE source='delivery'") == 0
        conn = sqlite3.connect(db)
        try:
            data = json.loads(conn.execute(
                "SELECT data FROM row_records WHERE table_id='tf-ver' AND id=?", (VERSION,)
            ).fetchone()[0])
            assert data["tf-v-stage-dev-accept"] == "todo"
        finally:
            conn.close()

        receipt = tmp_path / "receipt.json"
        receipt.write_text(json.dumps({
            "builder": "agent-a-dev", "commit": "a" * 40,
            "command": "docker build -t tableflow:1.9.0 .",
            "built_at": "2026-12-16T02:00:00+08:00",
        }, ensure_ascii=False), encoding="utf-8")
        args = common + ["--build-receipt", str(receipt), "--operation-id", "seal-e2e-1"]
        code, report, raw = _run(base, dev, *args)
        assert code == 0, raw[-3000:]
        assert report and report["result"] == "success"
        delivery_id = report["delivery_id"]
        assert report["delivery_work_id"]
        assert report["manifest_digest"].startswith("sha256:")
        assert _count(db, "SELECT COUNT(*) FROM deliveries") == 1
        assert _count(db, "SELECT COUNT(*) FROM work_items WHERE source='delivery'") == 1

        # 同操作号重试：返回原交付回执与待办，不产生第二份。
        code, report2, raw = _run(base, dev, *args)
        assert code == 0, raw[-3000:]
        assert report2 and report2["result"] == "success"
        assert report2["delivery_id"] == delivery_id
        assert _count(db, "SELECT COUNT(*) FROM deliveries") == 1
        assert _count(db, "SELECT COUNT(*) FROM work_items WHERE source='delivery'") == 1

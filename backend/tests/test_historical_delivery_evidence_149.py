"""149-AR：历史交付证据独立只读核验与缺失跳过回归。"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from test_skill_e2e_083 import REPO_ROOT

SCRIPT = REPO_ROOT / "backend" / "scripts" / "verify_historical_delivery_evidence.py"


def _run(root: Path):
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root)],
        capture_output=True, text=True, timeout=60, cwd=str(REPO_ROOT),
    )
    payload = json.loads(proc.stdout) if proc.stdout.strip() else None
    return proc, payload


def test_149_historical_evidence_verify_is_read_only_and_preserves_originals(tmp_path):
    root = tmp_path / "history"
    (root / "evidence" / "v1.23.7").mkdir(parents=True)
    evidence = root / "evidence" / "v1.23.7" / "evidence.json"
    checks = root / "evidence" / "v1.23.7" / "checks.json"
    report = root / "report-v1237.md"
    evidence.write_text(json.dumps({
        "steps": [{"name": "s1", "ok": True}],
        "steps_ok": 1,
        "steps_total": 1,
        "exit_code": 0,
    }), encoding="utf-8")
    checks.write_text(json.dumps({"case": "133-AR-C05", "ok": True}), encoding="utf-8")
    report.write_text("# 历史报告\n\n只读核验\n", encoding="utf-8")
    before = {
        path.relative_to(root): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in root.rglob("*") if path.is_file()
    }
    proc, payload = _run(root)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert payload["status"] == "ok", payload
    assert payload["found"] == 3
    assert len(payload["files"]) == 3
    for entry in payload["files"]:
        assert entry["valid"] is True and entry["sha256"]
        assert entry["bytes"] > 0
    after = {
        path.relative_to(root): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in root.rglob("*") if path.is_file()
    }
    assert after == before
    # 核验器不创建任何文件/目录
    assert {p.relative_to(root) for p in root.rglob("*") if p.is_file()} == set(before)


def test_149_historical_evidence_missing_is_skipped_not_failure(tmp_path):
    missing = tmp_path / "no-history"
    proc, payload = _run(missing)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert payload["status"] == "skipped"
    assert payload["found"] == 0 and payload["files"] == []
    assert "不存在" in payload["reason"]
    empty = tmp_path / "empty-history"
    empty.mkdir()
    proc2, payload2 = _run(empty)
    assert proc2.returncode == 0, proc2.stdout + proc2.stderr
    assert payload2["status"] == "skipped"


def test_149_historical_evidence_mismatch_reported_without_rewrite(tmp_path):
    root = tmp_path / "broken-history"
    root.mkdir()
    bad = root / "evidence.json"
    bad.write_text('{"steps": []}', encoding="utf-8")
    before = bad.read_bytes()
    proc, payload = _run(root)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert payload["status"] == "mismatch"
    assert payload["problems"] and "缺少字段" in payload["problems"][0]
    assert bad.read_bytes() == before

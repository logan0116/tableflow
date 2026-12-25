"""v1.22.11：顺延一次性计数、过期复验、关闭只读、双状态生命周期与收口口径回归。"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from test_dual_state_117_118 import _dual_seed
from tableflow.app import app
from tableflow.seed import write_seed

REPO_ROOT = Path(__file__).resolve().parents[2]
PROJECT = "p083e2e"
ADMIN = "admin-bugfix-12211"


def _env(tmp_path, monkeypatch, **seed_kwargs):
    seed = _dual_seed(**seed_kwargs)
    field_ids = seed.pop("field_ids")
    db = tmp_path / "fix.db"
    write_seed(db, seed)
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    client = TestClient(app)
    client.__enter__()
    resp = client.post(
        f"/api/admin/projects/{PROJECT}/identity/init",
        json={}, headers={"X-Admin-Token": ADMIN},
    )
    assert resp.status_code == 200, resp.text
    keys = {k["role"]: k["api_key"] for k in resp.json()["keys"]}
    return client, db, keys, field_ids


def _h(key):
    return {"X-API-Key": key, "X-Origin": "agent"}


def _create_version(client, key, version):
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions",
        json={"version": version}, headers=_h(key),
    )
    assert resp.status_code == 200, resp.text


def _close(client, key, version, vfid):
    return client.patch(
        f"/api/agent/tables/t-ver/rows/{version}",
        json={"values": {
            vfid["发布状态"]: "dropped",
            vfid["关闭理由"]: "取消计划",
            vfid["关闭时间"]: "2026-12-20T22:00:00+08:00",
        }},
        headers=_h(key),
    )


def _end_source(db, fids):
    vf = fids["t-ver"]
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.0.0'"
        ).fetchone()[0]
        data = json.loads(raw)
        data[vf["测试验收"]] = "failed"
        data[vf["alive"]] = False
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.0.0'",
            (json.dumps(data, ensure_ascii=False),),
        )
        conn.commit()
    finally:
        conn.close()


def test_bug_119_c04_carryover_not_double_counted(tmp_path, monkeypatch):
    client, db, keys, fids = _env(tmp_path, monkeypatch)
    dev_key = keys["dev"]
    try:
        _end_source(db, fids)
        _create_version(client, dev_key, "v1.1.0")
        for object_id, kind in (("REQ-1", "indep"), ("DEP-1", "dep")):
            r = client.post(
                f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
                json={"target_version": "v1.1.0", "object_id": object_id, "reason": "顺延"},
                headers=_h(dev_key),
            )
            assert r.status_code == 200, r.text
        # 完成 REQ-1/DEP-1
        for table, row, f in (
            ("t-indep", "REQ-1", fids["t-indep"]), ("t-dep", "DEP-1", fids["t-dep"]),
        ):
            assert client.patch(
                f"/api/agent/tables/{table}/rows/{row}",
                json={"values": {f["开发状态"]: "done"}}, headers=_h(dev_key),
            ).status_code == 200
        vf = fids["t-ver"]
        src = client.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"]
        dst = client.get("/api/tables/t-ver/rows/v1.1.0").json()["row"]["values"]
        spec_field = vf["独立需求已完成/总数"]
        dep_field = vf["依赖需求已完成/总数"]
        # 源版本不再把顺延出去的对象计入已完成（0/1）；目标版本计入（1/1）
        assert src[spec_field] != dst[spec_field] or src[spec_field] == "0/1"
        assert src[spec_field] == "0/1" and dst[spec_field] == "1/1"
        assert src[dep_field] == "0/1" and dst[dep_field] == "1/1"
    finally:
        client.__exit__(None, None, None)


def test_bug_119_c05_stale_or_unmounted_carryover_rejected(tmp_path, monkeypatch):
    client, db, keys, fids = _env(
        tmp_path, monkeypatch,
        version_done=("开发", "开发验收", "测试", "测试验收"),
    )
    dev_key = keys["dev"]
    try:
        # BUG-v1.23.39-01：⑥/发布对象测试闭环只校验缺陷；需求历史测试状态不再阻断。
        # 其余对象先满足开发完成；BUG-1 为待闭环缺陷，用有效顺延豁免。
        for table, row, f in (
            ("t-indep", "REQ-1", fids["t-indep"]),
            ("t-dep", "DEP-1", fids["t-dep"]),
        ):
            assert client.patch(
                f"/api/agent/tables/{table}/rows/{row}",
                json={"values": {f["开发状态"]: "done"}}, headers=_h(dev_key),
            ).status_code == 200
        # 缺陷开发 done 但测试 pending（未闭环）；必须由有效顺延豁免
        assert client.patch(
            "/api/agent/tables/t-bug/rows/BUG-1",
            json={"values": {fids["t-bug"]["开发状态"]: "done"}}, headers=_h(dev_key),
        ).status_code == 200
        _create_version(client, dev_key, "v1.1.0")
        carry = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
            json={"target_version": "v1.1.0", "object_id": "BUG-1", "reason": "未闭环"},
            headers=_h(dev_key),
        )
        assert carry.status_code == 200, carry.text
        pre = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
            json={}, headers=_h(dev_key),
        )
        assert pre.status_code == 200, pre.text
        # 目标版本移除挂载对象后，源预检复验应拒绝
        conn = sqlite3.connect(db)
        try:
            row = conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.1.0'"
            ).fetchone()
            data = json.loads(row[0])
            data[fids["t-ver"]["关联的已知bug"]] = []
            conn.execute(
                "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.1.0'",
                (json.dumps(data, ensure_ascii=False),),
            )
            conn.commit()
        finally:
            conn.close()
        pre2 = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
            json={}, headers=_h(dev_key),
        )
        assert pre2.status_code == 400, pre2.text
        # 目标版本恢复挂载，源缺陷先 passed 再 failed 回流，过期顺延应拒绝
        conn = sqlite3.connect(db)
        try:
            row = conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.1.0'"
            ).fetchone()
            data = json.loads(row[0])
            data[fids["t-ver"]["关联的已知bug"]] = ["BUG-1"]
            conn.execute(
                "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.1.0'",
                (json.dumps(data, ensure_ascii=False),),
            )
            row = conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-bug' AND id='BUG-1'"
            ).fetchone()
            bug = json.loads(row[0])
            bug[fids["t-bug"]["测试状态"]] = "passed"
            conn.execute(
                "UPDATE row_records SET data=? WHERE table_id='t-bug' AND id='BUG-1'",
                (json.dumps(bug, ensure_ascii=False),),
            )
            conn.commit()
        finally:
            conn.close()
        conn = sqlite3.connect(db)
        try:
            row = conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-bug' AND id='BUG-1'"
            ).fetchone()
            bug = json.loads(row[0])
            bug[fids["t-bug"]["测试状态"]] = "failed"
            conn.execute(
                "UPDATE row_records SET data=? WHERE table_id='t-bug' AND id='BUG-1'",
                (json.dumps(bug, ensure_ascii=False),),
            )
            conn.commit()
        finally:
            conn.close()
        pre3 = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
            json={}, headers=_h(dev_key),
        )
        assert pre3.status_code == 400, pre3.text
    finally:
        client.__exit__(None, None, None)


def test_bug_119_c06_dropped_version_history_readonly(tmp_path, monkeypatch):
    client, _db, keys, fids = _env(tmp_path, monkeypatch)
    dev_key = keys["dev"]
    try:
        _create_version(client, dev_key, "v2.0.0")
        vf = fids["t-ver"]
        r = _close(client, dev_key, "v2.0.0", vf)
        assert r.status_code == 200, r.text
        owner_fid = vf.get("负责人")
        assert owner_fid
        changed = client.patch(
            "/api/agent/tables/t-ver/rows/v2.0.0",
            json={"values": {owner_fid: "改历史"}}, headers=_h(dev_key),
        )
        assert changed.status_code in (400, 403), changed.text
        assert "dropped" in changed.text or "只读" in changed.text
        row = client.get("/api/tables/t-ver/rows/v2.0.0").json()["row"]["values"]
        assert row[owner_fid] != "改历史"
    finally:
        client.__exit__(None, None, None)


def test_bug_119_c07_unlink_on_dual_state_board8(tmp_path, monkeypatch):
    client, _db, keys, fids = _env(tmp_path, monkeypatch)
    dev_key = keys["dev"]
    try:
        r = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/unlink",
            json={"spec": "REQ-1"}, headers=_h(dev_key),
        )
        assert r.status_code == 200, r.text
        vf = fids["t-ver"]
        row = client.get("/api/tables/t-ver/rows/v1.0.0").json()["row"]["values"]
        assert row[vf["独立需求管理"]] == []
        assert row[vf["测试设计"]] == "todo"
        assert row[vf["开发"]] == "todo"
        assert row[vf["用例清单"]] == ["CASE-1"]
    finally:
        client.__exit__(None, None, None)


def test_bug_120_cli_docs_fields_traceability_closure():
    available = {p.name for p in (REPO_ROOT / "skills").iterdir() if p.is_dir()}
    skills = sorted({
        "tf-bug-link-case", "tf-create-case", "tf-dev-check", "tf-dev-implement",
        "tf-dev-plan", "tf-init", "tf-lifecycle", "tf-register", "tf-release",
        "tf-test-check", "tf-test-implement", "tf-test-plan", "tf-work",
    })
    assert set(skills) <= available
    tokens = ("双状态", "显式顺延", "board@8", "旧契约")
    for skill in skills:
        script = next((REPO_ROOT / "skills" / skill / "scripts").glob("tf_*.py"))
        # skip helper scripts that are not CLI entrypoints
        candidates = [script, *sorted((REPO_ROOT / "skills" / skill / "scripts").glob("tf_*.py"))]
        text = ""
        for candidate in candidates:
            if candidate.name == "tf_journey.py":
                continue
            proc = subprocess.run(
                [sys.executable, str(candidate), "--help"],
                capture_output=True, text=True, timeout=30, cwd=str(REPO_ROOT),
            )
            if proc.returncode == 0:
                text = proc.stdout + proc.stderr
                break
        assert text, skill
        for token in tokens:
            assert token in text, (skill, token, text[-500:])
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "backend/scripts/check_skill_fields.py"), "--strict"],
        capture_output=True, text=True, timeout=60, cwd=str(REPO_ROOT),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "board@8" in proc.stdout
    drift = subprocess.run(
        [sys.executable, str(REPO_ROOT / "backend/scripts/check_contract_drift.py")],
        capture_output=True, text=True, timeout=60, cwd=str(REPO_ROOT),
    )
    assert drift.returncode == 0, drift.stdout + drift.stderr
    assert "board@8" in drift.stdout and "status_field" in drift.stdout
    # 文档默认口径
    for rel in ("README.md", "AGENTS.md", "docs/RULES.md"):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "新项目默认使用" not in text or "board@7" not in text.split("新项目默认使用", 1)[1][:80]
        assert not (
            "新项目默认绑定 [board@7]" in text or "新项目默认使用 [board@7]" in text
        )
    protocol5 = (REPO_ROOT / "docs/rules/contracts/protocol@5.md").read_text(encoding="utf-8")
    assert "草案" not in protocol5 and "待定" not in protocol5
    closure = (
        REPO_ROOT / "docs/product/next/2026-12-20-redesign-rollout-closure.md"
    ).read_text(encoding="utf-8")
    import re

    for p in sorted((REPO_ROOT / "specs").glob("11[1-9]-*/spec.md")) + sorted(
        (REPO_ROOT / "specs").glob("120-*/spec.md")
    ):
        req = re.match(r"(\d{3})-", p.parent.name).group(1)
        text = p.read_text(encoding="utf-8")
        stories = re.split(r"^### User Story (\d+)", text, flags=re.M)
        for i in range(1, len(stories), 2):
            us = stories[i]
            for as_no in re.findall(r"^\s*(\d+)\. \*\*Given\*\*", stories[i + 1], re.M):
                assert f"{req}-AR-US{us}-AS{as_no}" in closure, (p.parent.name, us, as_no)
    assert re.search(r"[0-9a-f]{7,40}", closure)
    for bug in ("BUG-v1.22.7-01", "BUG-v1.22.9-01", "未验证"):
        assert bug in closure, bug

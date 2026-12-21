"""119/120-AR：跨版本显式顺延、发布/关闭门禁与收口校验。"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from test_dual_state_117_118 import _dual_seed
from tableflow.app import app
from tableflow.seed import write_seed

REPO_ROOT = Path(__file__).resolve().parents[2]
PROJECT = "p083e2e"
ADMIN = "admin-carry-119120"


def _env(tmp_path, monkeypatch, **seed_kwargs):
    seed = _dual_seed(**seed_kwargs)
    field_ids = seed.pop("field_ids")
    db = tmp_path / "carry.db"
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
    return resp


def _end_source(db, fids, row_id="v1.0.0", *, test_status="failed"):
    vf = fids["t-ver"]
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id='t-ver' AND id=?", (row_id,)
        ).fetchone()[0]
        data = json.loads(raw)
        data[vf["测试验收"]] = test_status
        if "alive" in vf:
            data[vf["alive"]] = False
        conn.execute(
            "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id=?",
            (json.dumps(data, ensure_ascii=False), row_id),
        )
        conn.commit()
    finally:
        conn.close()


def test_119_explicit_carryover_idempotent_and_rejections(tmp_path, monkeypatch):
    client, db, keys, fids = _env(tmp_path, monkeypatch)
    dev_key = keys["dev"]
    try:
        _end_source(db, fids)
        _create_version(client, dev_key, "v1.1.0")
        _create_version(client, dev_key, "v1.2.0")
        url = f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over"
        body = {"target_version": "v1.1.0", "object_id": "REQ-1", "reason": "未完成顺延"}
        r = client.post(url, json=body, headers=_h(dev_key))
        assert r.status_code == 200, r.text
        payload = r.json()["carry_over"]
        assert payload["source_version"] == "v1.0.0"
        assert payload["target_version"] == "v1.1.0"
        assert payload["reason"] == "未完成顺延"
        assert payload["source_dev_status"] == "pending"
        assert payload["status"] == "active"
        target = client.get("/api/tables/t-ver/rows/v1.1.0").json()["row"]["values"]
        assert "REQ-1" in target[fids["t-ver"]["独立需求管理"]]
        # 查看顺延记录（源/目标均可读）
        listed = client.get(
            f"/api/projects/{PROJECT}/versions/v1.0.0/carry-overs"
        ).json()["data"]["carry_overs"]
        assert len(listed) == 1 and listed[0]["object_id"] == "REQ-1"
        # 幂等重复
        again = client.post(url, json=body, headers=_h(dev_key))
        assert again.status_code == 200, again.text
        assert again.json()["already"] is True
        # 同一对象已顺延到其他目标拒绝
        r2 = client.post(
            url, json={**body, "target_version": "v1.2.0"}, headers=_h(dev_key)
        )
        assert r2.status_code == 409, r2.text
        # 反向顺延形成环拒绝
        reverse = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.1.0/carry-over",
            json={"target_version": "v1.0.0", "object_id": "REQ-1", "reason": "回挂"},
            headers=_h(dev_key),
        )
        assert reverse.status_code == 409, reverse.text
        # 目标版本非 planned（关闭）拒绝
        _create_version(client, dev_key, "v1.3.0")
        conn = sqlite3.connect(db)
        try:
            vfid = fids["t-ver"]
            row = conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-ver' AND id='v1.3.0'"
            ).fetchone()
            data = json.loads(row[0])
            data[vfid["发布状态"]] = "dropped"
            conn.execute(
                "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id='v1.3.0'",
                (json.dumps(data, ensure_ascii=False),),
            )
            conn.commit()
        finally:
            conn.close()
        r3 = client.post(
            url, json={"target_version": "v1.3.0", "object_id": "DEP-1", "reason": "顺延"},
            headers=_h(dev_key),
        )
        assert r3.status_code == 409, r3.text
        # 已闭环对象无需顺延
        client.patch(
            "/api/agent/tables/t-indep/rows/REQ-1",
            json={"values": {fids["t-indep"]["开发状态"]: "done"}}, headers=_h(dev_key),
        )
        client.patch(
            "/api/agent/tables/t-indep/rows/REQ-1",
            json={"values": {fids["t-indep"]["测试状态"]: "passed"}}, headers=_h(keys["test"]),
        )
        r4 = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
            json={"target_version": "v1.2.0", "object_id": "REQ-1", "reason": "已完成"},
            headers=_h(dev_key),
        )
        assert r4.status_code == 409, r4.text
    finally:
        client.__exit__(None, None, None)


def test_119_release_and_close_require_valid_carryover(tmp_path, monkeypatch):
    client, db, keys, fids = _env(
        tmp_path, monkeypatch,
        version_done=("开发", "开发验收", "测试", "测试验收"),
    )
    dev_key = keys["dev"]
    try:
        # 源版本对象 REQ-1 开发 done/测试 pending；其余对象先闭环
        for table, row, f in (
            ("t-dep", "DEP-1", fids["t-dep"]), ("t-bug", "BUG-1", fids["t-bug"]),
        ):
            r = client.patch(
                f"/api/agent/tables/{table}/rows/{row}",
                json={"values": {f["开发状态"]: "done"}}, headers=_h(dev_key),
            )
            assert r.status_code == 200, r.text
            r = client.patch(
                f"/api/agent/tables/{table}/rows/{row}",
                json={"values": {f["测试状态"]: "passed"}}, headers=_h(keys["test"]),
            )
            assert r.status_code == 200, r.text
        client.patch(
            "/api/agent/tables/t-indep/rows/REQ-1",
            json={"values": {fids["t-indep"]["开发状态"]: "done"}}, headers=_h(dev_key),
        )
        pre = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
            json={}, headers=_h(dev_key),
        )
        assert pre.status_code == 400, pre.text
        assert "顺延" in pre.text
        # 目标版本 planned 后显式顺延
        _create_version(client, dev_key, "v1.1.0")
        r = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/carry-over",
            json={"target_version": "v1.1.0", "object_id": "REQ-1", "reason": "尚未测试完成"},
            headers=_h(dev_key),
        )
        assert r.status_code == 200, r.text
        pre2 = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight",
            json={}, headers=_h(dev_key),
        )
        assert pre2.status_code == 200, pre2.text
        # 目标版本关闭时对象未闭环且无有效顺延（已携带 REQ-1），拒绝关闭
        vfid = fids["t-ver"]
        close = client.patch(
            "/api/agent/tables/t-ver/rows/v1.1.0",
            json={"values": {
                vfid["发布状态"]: "dropped",
                vfid["关闭理由"]: "取消计划",
                vfid["关闭时间"]: "2026-12-20T22:00:00+08:00",
            }},
            headers=_h(dev_key),
        )
        assert close.status_code == 400, close.text
        assert "顺延" in close.text
        # 目标版本再顺延到 v1.2.0 后可关闭
        _create_version(client, dev_key, "v1.2.0")
        _end_source(db, fids, "v1.1.0")
        r2 = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.1.0/carry-over",
            json={"target_version": "v1.2.0", "object_id": "REQ-1", "reason": "继续顺延"},
            headers=_h(dev_key),
        )
        assert r2.status_code == 200, r2.text
        close2 = client.patch(
            "/api/agent/tables/t-ver/rows/v1.1.0",
            json={"values": {
                vfid["发布状态"]: "dropped",
                vfid["关闭理由"]: "取消计划",
                vfid["关闭时间"]: "2026-12-20T22:00:00+08:00",
            }},
            headers=_h(dev_key),
        )
        assert close2.status_code == 200, close2.text
    finally:
        client.__exit__(None, None, None)


def test_120_closure_doc_and_skill_traceability():
    doc = REPO_ROOT / "docs/product/next/2026-12-20-redesign-rollout-closure.md"
    assert doc.is_file(), doc
    text = doc.read_text(encoding="utf-8")
    assert "已定稿" in text
    for num in range(111, 121):
        assert f"{num}-AR" in text, num
    for token in (
        "board@8/protocol@5", "双状态", "显式顺延", "旧契约", "追溯矩阵",
        "check_skill_fields", "npm test", "README", "已知限制",
    ):
        assert token in text, token
    for forbidden in ("草案", "待定", "TBD", "TODO"):
        assert forbidden not in text, forbidden
    skills = sorted(p.name for p in (REPO_ROOT / "skills").iterdir() if p.is_dir())
    assert len(skills) == 13
    for skill in skills:
        skill_doc = (REPO_ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
        assert "120-AR 收口口径" in skill_doc, skill
        for token in ("board@8/protocol@5", "双状态", "显式顺延", "旧契约"):
            assert token in skill_doc, (skill, token)
    # 111–119 规格目录/计划/任务均存在且任务全部勾选
    for spec in (
        "111-project-agent-model", "112-startup-credential-flow",
        "113-role-permission-boundary", "114-test-design-ownership-design",
        "115-six-lights-orchestration", "116-case-manifest-lifecycle",
        "117-object-dual-state-schema", "118-dual-acceptance-gates",
        "119-cross-version-carry-over", "120-redesign-rollout-closure",
    ):
        directory = REPO_ROOT / "specs" / spec
        assert (directory / "spec.md").is_file(), spec
    for spec in (
        "111-project-agent-model", "112-startup-credential-flow",
        "113-role-permission-boundary", "114-test-design-ownership-design",
        "115-six-lights-orchestration", "116-case-manifest-lifecycle",
        "117-object-dual-state-schema", "118-dual-acceptance-gates",
        "119-cross-version-carry-over",
    ):
        tasks = (REPO_ROOT / "specs" / spec / "tasks.md").read_text(encoding="utf-8")
        assert "- [ ]" not in tasks, spec

"""077 人侧工作台，从临时 SQLite 验证只读投影，浏览器验收另行完成。"""

import json
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.db import connect_write, init_schema
from test_delivery_073 import PROJECT, VERSION, _insert_init_state

PATH = f"/api/projects/{PROJECT}/workspace"
EARLY = "2026-12-16T01:00:00+08:00"
LATE = "2026-12-16T02:00:00+08:00"
PRIVATE = "仅内部材料"
IDENTITY = dict(project_id=PROJECT, version_id=VERSION)
LINK = dict(**IDENTITY, delivery_id="d1")


def insert(conn, table, **data):
    """仅供本模块写入隔离的测试夹具。"""
    conn.execute(
        f"INSERT INTO {table} ({','.join(data)}) VALUES ({','.join('?' for _ in data)})",
        [json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v
         for v in data.values()],
    )


@pytest.fixture()
def site(tmp_path, monkeypatch):
    db = tmp_path / "workspace.db"
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    with closing(connect_write(db)) as conn:
        init_schema(conn)
        for project in (PROJECT, "other"):
            insert(conn, "projects", id=project, name=project)
        conn.commit()
        _insert_init_state(db)
        with TestClient(app) as client:
            yield conn, client


def read(site):
    conn, client = site
    conn.commit()
    response = client.get(PATH)
    assert response.status_code == 200, response.text
    assert PRIVATE not in response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def delivery(conn, manifest, **changes):
    data = dict(**IDENTITY, id="d1", work_id="w1", manifest=manifest,
                artifact_ref=PRIVATE, manifest_digest="sha256:manifest",
                artifact_digest="sha256:package", created_by="a", created_at=LATE)
    insert(conn, "deliveries", **(data | changes))


def test_legacy_empty_project_isolation_and_read_only(site):
    conn, client = site
    # 另一项目有同号交付，本项目只有收件演练。
    delivery(conn, {}, project_id="other", id="other-d", created_by=PRIVATE)
    assert read(site) == {
        "project_id": PROJECT, "work": [], "deliveries": [], "attempts": [],
        "blocks": [], "successors": [], "deployments": [],
    }
    assert client.get("/api/projects/missing/workspace").status_code == 404
    assert client.post(PATH).status_code == 405


def test_effective_claim_and_question_preserve_owner(site):
    conn, _ = site
    work = dict(**IDENTITY, title="主验收", required_role="test", created_by="a",
                created_at=LATE, updated_at=LATE, updated_by="b", materials=[PRIVATE],
                checkpoint={"note": PRIVATE}, summary=PRIVATE)
    insert(conn, "work_items", **work, id="w1", status="waiting_answer", waiting_reason="等待 A")
    insert(conn, "work_items", **(work | dict(id="w2", parent_id="w1", kind="question",
                                             required_role="dev", status="claimed")))
    insert(conn, "work_items", **(work | dict(id="w0", created_at=EARLY, status="claimed")))
    insert(conn, "work_items", **work, id="w3", status="done")
    for wid, subject, entry, expires in [("w2", "agent-a", "e-a", "2099-01-01T00:00:00+08:00"),
                                        ("w0", "agent-b", "e-b", "2001-01-01T00:00:00+08:00")]:
        insert(conn, "work_claims", work_id=wid, subject_id=subject, actor=PRIVATE,
               attempt=1, key_id=PRIVATE, entry_id=entry, claimed_at=EARLY, expires_at=expires)
    for kind in ("created", "asked"):
        insert(conn, "work_events", work_id="w1", kind=kind, author_subject="agent-b",
               body={"materials": [PRIVATE]}, key_id=PRIVATE, created_at=LATE)
    expired, parent, question = read(site)["work"]
    assert expired["work_id"] == "w0" and expired["status"] == "ready"
    assert expired["claimed_at"] is None
    assert parent["assignee"] == "agent-b" and parent["waiting_reason"] == "等待 A"
    assert parent["last_receipt"] == dict(kind="asked", subject_id="agent-b", created_at=LATE)
    assert question["parent_id"] == "w1" and question["assignee"] == "agent-a"
    assert question["status"] == "claimed" and question["claimed_at"] == EARLY
    assert conn.execute("SELECT sum(active) FROM work_claims").fetchone()[0] == 2


def test_seal_source_transfer_and_actual_site_are_distinct(site):
    conn, _ = site
    delivery(conn, {
        "source": {"base_line": "v1.8", "source_commit": "hash", "default_line": "main"},
        "prep": {"actual_revision": "sha", "differences": "新增入口", "dev_evidence": PRIVATE},
        "scope": {"specs": {"ids": ["077-AR"]}, "known_bugs": {"ids": ["BUG-1"]}},
        "delegation": {"contributors": ["a"], "delegation": {"dev_agent": "a", "test_agent": "b"}},
        "build_receipt": PRIVATE, "rows": {"specs": PRIVATE},
    })
    delivery(conn, {}, id="d0", version_id="v1.8.0", created_at=EARLY, status="released")
    insert(conn, "delivery_events", delivery_id="d1", kind="transfer", subject_id="b",
           body={"new_subject": "c", "new_entry": PRIVATE, "detail": PRIVATE}, created_at=LATE)
    for kind, when, target in [("rolled_back", LATE, None), ("deployed", EARLY, "项目现场")]:
        insert(conn, "deployment_receipts", project_id=PROJECT, version_id="v1.8.0", delivery_id="d0",
               receipt_id=kind, kind=kind, target=target, actor=PRIVATE, subject_id="a",
               body={"note": PRIVATE}, evidence={"log": "site.log", "api_key": PRIVATE}, created_at=when)
    result = read(site)
    prior, seal = result["deliveries"]
    assert prior["status"] == "released" and prior["base_line"] is None
    assert seal["status"] == "sealed" and seal["artifact_digest"] == "sha256:package"
    assert seal["base_line"] == "v1.8" and seal["source_commit"] == "hash"
    assert seal["actual_revision"] == "sha" and seal["differences"] == "新增入口"
    assert seal["scope"] == {"specs": ["077-AR"], "deps": [], "bugs": ["BUG-1"]}
    assert seal["test_agent"] == "b" and seal["events"][0]["new_subject"] == "c"
    deployed, rollback = result["deployments"]
    assert deployed["target"] == "项目现场" and deployed["evidence"] == ["site.log"]
    assert rollback["kind"] == "rolled_back" and rollback["target"] is None


def test_failure_attempt_block_veto_and_successor(site):
    conn, _ = site
    delivery(conn, {})
    insert(conn, "journey_attempts", **LINK, attempt_id="at1", case_id="C1", kind="mandatory",
           subject_id="b", actor=PRIVATE, entry="网页", outcome="fail",
           assertion={"steps": "打开页面", "expected": "有按钮", "user": PRIVATE},
           observed={"actual": "按钮缺失", "note": PRIVATE},
           evidence=[{"screenshot": "shot.png", "token": PRIVATE}, "trace.log"],
           environment={"site": "测试机", "credential": PRIVATE},
           delivery_digest="sha256:one", manifest_digest="sha256:two", created_at=LATE)
    insert(conn, "delivery_events", delivery_id="d1", kind="attempt", subject_id="b",
           body={"attempt_id": "at1", "defect_id": "BUG-1", "fix_work_id": "fix"}, created_at=LATE)
    insert(conn, "delivery_vetoes", **LINK, defect_id="BUG-1", attempt_id="at1",
           reason="确认缺陷", created_at=LATE, created_by="b")
    insert(conn, "journey_blocks", **LINK, reason="现场离线", subject_id="b", actor=PRIVATE,
           recovery_owner="现场管理员", created_at=EARLY, status="resolved", resolved_at=LATE)
    insert(conn, "successor_links", project_id=PROJECT, source_delivery_id="d1", source_version_id=VERSION,
           successor_version_id="v1.9.1", defect_id="BUG-1", fix_work_id="fix", scope_conflict=1,
           scope_review={"reason": "已有计划", "other": PRIVATE}, inheritance={"note": PRIVATE},
           created_at=LATE, created_by="a")
    result = read(site)
    attempt, = result["attempts"]
    assert attempt["steps"] == ["打开页面"] and attempt["expected"] == "有按钮"
    assert attempt["actual"] == "按钮缺失" and attempt["environment"] == "测试机"
    assert attempt["evidence"] == ["shot.png", "trace.log"] and attempt["defect_id"] == "BUG-1"
    assert result["blocks"][0]["recovery_owner"] == "现场管理员"
    assert result["deliveries"][0]["veto"]["attempt_id"] == "at1"
    successor, = result["successors"]
    assert successor["scope_conflict"] and successor["review_reason"] == "已有计划"
    assert successor["fix_work_id"] == attempt["fix_work_id"]
    assert successor["version_id"] == VERSION and successor["successor_version_id"] == "v1.9.1"


def test_free_text_and_public_labels_do_not_forward_private_values(site):
    conn, _ = site
    hidden = f"token={PRIVATE}"
    delivery(conn, {
        "source": {"base_line": hidden, "source_commit": hidden, "default_line": hidden},
        "prep": {"actual_revision": hidden, "differences": hidden, "contributors": [hidden]},
        "scope": {"specs": {"ids": [hidden, "077-AR"]}},
        "delegation": {"delegation": {"dev_agent": hidden}},
    }, created_by=hidden)
    insert(conn, "delivery_events", delivery_id="d1", kind="transfer", subject_id=hidden,
           body={"new_subject": hidden}, created_at=LATE)
    insert(conn, "journey_attempts", **LINK, attempt_id="at1", case_id=hidden, kind="independent",
           subject_id=hidden, actor="b", entry=hidden, outcome="fail",
           assertion={"steps": [hidden], "expected": hidden}, observed={"actual": hidden},
           evidence=[{"log": "safe.log"}, f"X-API-Key: {PRIVATE}", f"https://site/?token={PRIVATE}"],
           environment={"site": hidden}, delivery_digest="one", manifest_digest="two", created_at=LATE)
    insert(conn, "journey_blocks", **LINK, case_id=hidden, reason=hidden, subject_id="b", actor="b",
           recovery_owner=hidden, created_at=EARLY, status="resolved", resolved_at=LATE, resolution=hidden)
    insert(conn, "deployment_receipts", **LINK, receipt_id="dep1", kind="deployed", target=hidden,
           actor="b", subject_id=hidden, evidence={"path": hidden}, created_at=LATE)
    insert(conn, "work_items", **IDENTITY, id="w1", title=hidden, required_role="test",
           created_by="a", updated_by="b", created_at=EARLY, updated_at=LATE)
    insert(conn, "work_events", work_id="w1", kind="created", author_subject=hidden, created_at=LATE)
    data = read(site)
    assert data["attempts"][0]["case_id"] is None
    assert data["attempts"][0]["evidence"] == ["safe.log"]
    assert data["blocks"][0]["case_id"] is None
    assert data["blocks"][0]["recovery_owner"] == "责任人未公开"
    assert data["deliveries"][0]["scope"]["specs"] == ["077-AR"]
    assert data["deliveries"][0]["events"][0]["new_subject"] is None
    assert data["work"][0]["last_receipt"]["subject_id"] is None


def test_claim_from_old_entry_does_not_prove_takeover(site):
    conn, _ = site
    for wid, subject, entry in [("w1", "agent-b", "old-entry"), ("w2", "old-agent", "e-b")]:
        insert(conn, "work_items", **IDENTITY, id=wid, title="验收", required_role="test",
               created_by="a", updated_by="b", created_at=EARLY, updated_at=LATE, status="claimed")
        insert(conn, "work_claims", work_id=wid, subject_id=subject, actor="b", entry_id=entry,
               attempt=1, claimed_at=EARLY, expires_at="2099-01-01T00:00:00+08:00")
    old_entry, old_subject = read(site)["work"]
    # 同主体旧入口的租约仍存在，不能推断可以重新领取。
    assert old_entry["assignee"] is None and old_entry["status"] == "unknown"
    assert old_subject["assignee"] == "agent-b" and old_subject["status"] == "ready"
    for work in (old_entry, old_subject):
        assert work["claimed_at"] is None and work["expires_at"] is None

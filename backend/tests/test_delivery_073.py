"""073 第四灯一次封版与交付凭证（v1.9.0 / DEP-15-BR）回归测试。

覆盖 073 的 6 个验收场景：缺回执/取包权不封版、B 不靠人传参自行领取验收待办、
封版重试同回执且不产生第二份、封版后改范围/配置/清单/退灯/删除/重建全部拒绝、
B 再次取同一成品并追加回执不改原件、发布时摘要不一致拒绝、同包发布成功。
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from tableflow import auth
from tableflow.app import app
from tableflow.db import connect_write
from tableflow.seed import write_seed

ROOT = Path(__file__).resolve().parents[2]
PROJECT = "p073"
VERSION = "v1.9.0"
SPEC = "073-AR"
CASE = "073-US1-AS1"
RUN = "v1.9.0--073-US1-AS1"
TZ = timezone(timedelta(hours=8))
RELEASE = f"/api/agent/v3/projects/{PROJECT}/deliveries"
WORK = f"/api/agent/v3/projects/{PROJECT}/work"


def _load_template():
    spec = importlib.util.spec_from_file_location(
        "template_board5_delivery073", ROOT / "data" / "template_board5.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _seed_data() -> dict:
    template = _load_template()
    tables = []
    for table in template.build_tables("tf", "tf"):
        fields = [
            {"id": fid, "name": name, "type": ftype, "options": options,
             "order": i + 1, "visible": 1}
            for i, (fid, name, ftype, options) in enumerate(table["fields"])
        ]
        tables.append({
            "id": table["id"], "name": table["name"],
            "order": table["order"], "kind": table.get("kind", "board"),
            "fields": fields, "rows": [],
        })
    by_id = {t["id"]: t for t in tables}
    vf = {f["name"]: f["id"] for f in by_id["tf-ver"]["fields"]}
    inf = {f["name"]: f["id"] for f in by_id["tf-indep"]["fields"]}
    cf = {f["name"]: f["id"] for f in by_id["tf-case"]["fields"]}
    rf = {f["name"]: f["id"] for f in by_id["tf-run"]["fields"]}

    indep_values = {
        inf["编号"]: SPEC, inf["条款"]: "第四灯一次封版与交付凭证",
        inf["规格目录"]: "specs/073-sealed-delivery/", inf["场景数"]: 6,
        inf["任务总数"]: 3, inf["验收状态"]: "accepted",
        inf["负责人"]: "agent-a",
    }
    for name in ("speckit-constitution状态", "speckit-specify状态",
                 "speckit-plan状态", "speckit-task状态", "speckit-implement状态"):
        indep_values[inf[name]] = "done"
    for name in ("speckit-clarify状态", "speckit-analyze状态", "speckit-checklist状态"):
        indep_values[inf[name]] = "na"
    by_id["tf-indep"]["rows"] = [{"id": SPEC, "values": indep_values}]

    by_id["tf-case"]["rows"] = [{
        "id": CASE,
        "values": {
            cf["用例号"]: CASE, cf["用例名"]: "B 从待办取得唯一成品并核对摘要",
            cf["前置条件"]: "版本已一次封版", cf["操作步骤"]: "启动 B，按待办取成品",
            cf["预期结果"]: "交付摘要与版本用例清单逐项一致且封存后摘要不可被改写", cf["优先级"]: "P1",
            cf["负责人"]: "agent-b", cf["来源独立需求"]: [SPEC],
        },
    }]
    by_id["tf-run"]["rows"] = [{
        "id": RUN,
        "values": {
            rf["执行编号"]: RUN, rf["用例号"]: CASE, rf["用例"]: [CASE],
            rf["执行状态"]: "todo", rf["执行结果"]: None,
            rf["执行人"]: "agent-b",
        },
    }]
    ver_values = {
        vf["版本号"]: VERSION, vf["发布状态"]: "planned",
        vf["版本需求设计"]: "done", vf["测试设计"]: "done", vf["开发"]: "done",
        vf["开发验收"]: "todo", vf["测试"]: "todo", vf["测试验收"]: "todo",
        vf["独立需求管理"]: [SPEC], vf["测试用例"]: [RUN],
        vf["关联的已知bug"]: [], vf["负责人"]: "agent-a",
        vf["变更说明"]: "073 封版交付",
    }
    by_id["tf-ver"]["rows"] = [{"id": VERSION, "values": ver_values}]
    return {"projects": [{"id": PROJECT, "name": "073 封版", "tables": tables}]}


def _insert_init_state(db: Path) -> None:
    now = datetime.now(TZ).isoformat(timespec="seconds")
    agents = [
        {"id": "agent-a", "name": "开发 A", "capabilities": ["dev"]},
        {"id": "agent-b", "name": "验收 B", "capabilities": ["test"]},
    ]
    devices = [{"id": "dev-local", "name": "本机"}]
    entries = [
        {"id": "e-a", "device_id": "dev-local", "agent_id": "agent-a",
         "receive_mode": "manual", "credential_ref": "ref-a",
         "capabilities": ["dev"], "active": True},
        {"id": "e-b", "device_id": "dev-local", "agent_id": "agent-b",
         "receive_mode": "manual", "credential_ref": "ref-b",
         "capabilities": ["test"], "active": True},
    ]
    isolation = [
        {"entry_id": e["id"], "credential": "unverified", "process": "shared",
         "data": "user_declared", "basis": "测试声明"} for e in entries
    ]
    defaults = {
        "dev": {"agent_id": "agent-a", "entry_id": "e-a"},
        "test": {"agent_id": "agent-b", "entry_id": "e-b"},
    }
    conn = connect_write(db)
    try:
        conn.execute(
            "INSERT INTO project_inits"
            " (project_id, config_revision, managed_pilot, agents, devices, entries,"
            "  isolation, defaults, settings, updated_at, updated_by)"
            " VALUES (?, 1, 1, ?, ?, ?, ?, ?, ?, ?, 'agent-a')",
            (
                PROJECT, json.dumps(agents, ensure_ascii=False),
                json.dumps(devices, ensure_ascii=False),
                json.dumps(entries, ensure_ascii=False),
                json.dumps(isolation, ensure_ascii=False),
                json.dumps(defaults, ensure_ascii=False), json.dumps({}, ensure_ascii=False), now,
            ),
        )
        conn.execute(
            "INSERT INTO init_drills"
            " (id, project_id, from_agent, to_agent, from_entry, to_entry, piece,"
            "  status, claimed_by, claimed_entry, claimed_key_id, claimed_at,"
            "  response, responded_at, acknowledged_at, created_at, created_by)"
            " VALUES ('drill-073', ?, 'agent-a', 'agent-b', 'e-a', 'e-b', '{}',"
            "  'acknowledged', 'agent-b', 'e-b', 'k-test', ?, '{}', ?, ?, ?, 'agent-a')",
            (PROJECT, now, now, now, now),
        )
        conn.execute(
            "INSERT INTO version_delegations"
            " (project_id, version_id, revision, dev_agent, dev_entry, test_agent,"
            "  test_entry, project_revision, source, status, created_at, created_by)"
            " VALUES (?, ?, 1, 'agent-a', 'e-a', 'agent-b', 'e-b', 1,"
            "  'project_default', 'effective', ?, 'agent-a')",
            (PROJECT, VERSION, now),
        )
        conn.commit()
    finally:
        conn.close()


def _issue(db: Path, label: str, subject: str, scope: list[str]) -> dict:
    conn = connect_write(db)
    try:
        record, raw = auth.issue_key(
            conn, label, subject_id=subject, project_id=PROJECT, scope=scope
        )
        return {"id": record["id"], "key": raw, "label": label}
    finally:
        conn.close()


def _H(key: str) -> dict[str, str]:
    return {"X-API-Key": key}


def _digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db = tmp_path / "delivery073.db"
    write_seed(db, _seed_data())
    _insert_init_state(db)
    release_dir = tmp_path / "release"
    artifact = release_dir / "sealed" / VERSION / "pkg.tar"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_bytes(b"sealed-package-bytes-v1")
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_RELEASE_DIR", str(release_dir))
    keys = {
        "a": _issue(db, "agent-a-dev", "agent-a", ["delivery", "work"]),
        "b": _issue(db, "agent-b-test", "agent-b", ["delivery", "work"]),
    }
    with TestClient(app) as client:
        yield SimpleNamespace(
            client=client, db=db, keys=keys, release_dir=release_dir,
            artifact=artifact,
        )


def _payload(env, **patch) -> dict:
    body = {
        "version_id": VERSION,
        "operation_id": "seal-1",
        "expected_revision": 0,
        "source_commit": "a" * 40,
        "default_line": "main",
        "base_line": "v1.9.0-base",
        "build_receipt": {
            "builder": "agent-a-dev",
            "commit": "a" * 40,
            "command": "docker build -t tableflow:1.9.0 .",
            "built_at": "2026-12-16T01:00:00+08:00",
        },
        "artifact_ref": f"sealed/{VERSION}/pkg.tar",
        "artifact_digest": _digest(env.artifact.read_bytes()),
        "config_contract": {"contract": "board@5", "protocol": "protocol@2"},
        "acceptance_minimum": [CASE],
        "promises": ["B 只从待办取得唯一成品"],
    }
    body.update(patch)
    return body


def _seal(env, **patch):
    return env.client.post(
        RELEASE, headers=_H(env.keys["a"]["key"]), json=_payload(env, **patch)
    )


def _delivery_row(db: Path, delivery_id: str) -> dict:
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        return dict(conn.execute(
            "SELECT * FROM deliveries WHERE id = ?", (delivery_id,)
        ).fetchone())
    finally:
        conn.close()


def _count(db: Path, sql: str, params: tuple = ()) -> int:
    conn = sqlite3.connect(db)
    try:
        return conn.execute(sql, params).fetchone()[0]
    finally:
        conn.close()


def _value(db: Path, table_id: str, row_id: str) -> dict:
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table_id, row_id)
        ).fetchone()
        return json.loads(row["data"]) if row else {}
    finally:
        conn.close()


def _advance_test_accept(env) -> int:
    H_b = _H(env.keys["b"]["key"])
    view = env.client.get(f"{RELEASE}/by-version/{VERSION}", headers=H_b)
    assert view.status_code == 200, view.text
    revision = view.json()["revision"]
    digest = _digest(env.artifact.read_bytes())
    attempt = env.client.post(
        f"{RELEASE}/{view.json()['id']}/attempts", headers=H_b,
        json={
            "operation_id": "attempt-release", "expected_revision": revision,
            "kind": "mandatory", "case_id": CASE, "entry": "browser-ui",
            "steps": ["打开版本页", "按用户路径操作"], "expected": "成品摘要与清单一致",
            "actual": "用户看到正确结果", "outcome": "pass",
            "evidence": {"screenshot": "attempt-1.png", "digest": digest},
            "environment": {
                "site": "b-site", "deployment_generation": "gen-1",
                "launch_state": "first_install", "artifact_digest": digest,
                "reset_before": True, "cleaned_after": True,
            },
        },
    )
    assert attempt.status_code == 200, attempt.text
    revision = attempt.json()["revision"]
    for field in ("tf-v-stage-test", "tf-v-stage-test-accept"):
        resp = env.client.patch(
            f"/api/agent/tables/tf-ver/rows/{VERSION}",
            headers=H_b,
            json={"values": {field: "done"}},
        )
        assert resp.status_code == 200, resp.text
    return revision


# ---------- US1 ----------

def test_us1_as1_missing_receipt_or_artifact_blocks_seal_and_no_task(env):
    body = _payload(env)
    body.pop("build_receipt")
    pre = env.client.post(
        RELEASE + "/preflight", headers=_H(env.keys["a"]["key"]), json=body
    )
    assert pre.status_code == 200, pre.text
    assert pre.json()["ok"] is False
    assert any("构建回执" in p for p in pre.json()["problems"])
    bad = env.client.post(RELEASE, headers=_H(env.keys["a"]["key"]), json=body)
    assert bad.status_code == 400, bad.text
    assert "构建回执" in bad.json()["error"]
    assert _count(env.db, "SELECT COUNT(*) FROM deliveries") == 0
    assert _count(env.db, "SELECT COUNT(*) FROM work_items WHERE source='delivery'") == 0
    ver = _value(env.db, "tf-ver", VERSION)
    assert ver["tf-v-stage-dev-accept"] == "todo"

    missing_artifact = _payload(env, artifact_ref="sealed/v1.9.0/missing.tar")
    bad2 = env.client.post(RELEASE, headers=_H(env.keys["a"]["key"]), json=missing_artifact)
    assert bad2.status_code == 400, bad2.text
    assert "制品" in bad2.json()["error"] or "归档" in bad2.json()["error"]
    assert _count(env.db, "SELECT COUNT(*) FROM deliveries") == 0
    assert _count(env.db, "SELECT COUNT(*) FROM work_items WHERE source='delivery'") == 0

    digest_bad = _payload(env, artifact_digest="sha256:" + "0" * 64)
    bad3 = env.client.post(RELEASE, headers=_H(env.keys["a"]["key"]), json=digest_bad)
    assert bad3.status_code == 400, bad3.text
    assert "摘要" in bad3.json()["error"]


def test_us1_as2_seal_and_blank_b_session_discovers_unique_artifact(env):
    resp = _seal(env)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    delivery_id, work_id = data["delivery_id"], data["work_id"]
    assert data["status"] == "sealed" and data["nodes"]["开发验收"] == "done"
    row = _delivery_row(env.db, delivery_id)
    assert row["status"] == "sealed" and row["work_id"] == work_id
    ver = _value(env.db, "tf-ver", VERSION)
    assert ver["tf-v-stage-dev-accept"] == "done"
    assert ver["tf-v-test-version"] == "v1.9.0test"

    # B 不启动时 A 已退出；新 B 从空白会话查 next，拿到唯一验收待办。
    nxt = env.client.get(WORK + "/next", headers=_H(env.keys["b"]["key"]))
    assert nxt.status_code == 200, nxt.text
    next_item = nxt.json()["next"]
    assert next_item["id"] == work_id and next_item["required_role"] == "test"
    material = next_item["materials"][0]
    assert material["delivery_id"] == delivery_id
    assert material["artifact_digest"] == row["artifact_digest"]
    assert material["manifest_digest"] == row["manifest_digest"]
    assert material["artifact_url"].endswith("/artifact")
    assert _count(env.db, "SELECT COUNT(*) FROM work_items WHERE source='delivery'") == 1

    # B 凭待办自行取得成品：摘要一致、内容与封版清单一致。
    art = env.client.get(
        f"{RELEASE}/{delivery_id}/artifact", headers=_H(env.keys["b"]["key"])
    )
    assert art.status_code == 200, art.text
    assert art.content == env.artifact.read_bytes()
    assert art.headers["x-artifact-digest"] == row["artifact_digest"]
    shown = env.client.get(
        f"{RELEASE}/{delivery_id}", headers=_H(env.keys["b"]["key"])
    )
    assert shown.status_code == 200, shown.text
    view = shown.json()
    assert view["manifest_digest"] == row["manifest_digest"]
    manifest = view["manifest"]
    assert manifest["version_id"] == VERSION
    assert manifest["source"]["source_commit"] == "a" * 40
    assert manifest["source"]["base_line"] == "v1.9.0-base"
    assert SPEC in manifest["scope"]["specs"]["ids"]
    assert CASE in manifest["cases"]
    assert "agent-a" in manifest["delegation"]["contributors"]
    assert manifest["artifact"]["digest"] == row["artifact_digest"]
    assert manifest["config_contract"] == {"contract": "board@5", "protocol": "protocol@2"}
    assert manifest["build_receipt"]["commit"] == "a" * 40
    assert manifest["work_id"] == work_id
    # 人侧只读摘要可见（不需主体身份）。
    summaries = env.client.get(f"/api/projects/{PROJECT}/deliveries")
    assert summaries.status_code == 200, summaries.text
    assert summaries.json()["deliveries"][0]["delivery_id"] == delivery_id


def test_us1_as3_replay_returns_same_receipt_and_no_second_delivery(env):
    first = _seal(env)
    assert first.status_code == 200, first.text
    payload = first.json()
    replay = _seal(env)
    assert replay.status_code == 200, replay.text
    assert replay.json() == payload
    assert _count(env.db, "SELECT COUNT(*) FROM deliveries") == 1
    assert _count(env.db, "SELECT COUNT(*) FROM work_items WHERE source='delivery'") == 1
    assert _count(env.db, "SELECT COUNT(*) FROM delivery_operations") == 1
    row_before = _delivery_row(env.db, payload["delivery_id"])
    assert row_before["manifest_digest"] == payload["manifest_digest"]

    second = _seal(env, operation_id="seal-2")
    assert second.status_code == 409, second.text
    assert "已封版" in second.json()["error"]
    assert _count(env.db, "SELECT COUNT(*) FROM deliveries") == 1
    assert _count(env.db, "SELECT COUNT(*) FROM work_items WHERE source='delivery'") == 1
    row_after = _delivery_row(env.db, payload["delivery_id"])
    assert row_after["manifest_digest"] == row_before["manifest_digest"]


# ---------- US2 ----------

def test_us2_as1_sealed_changes_rollback_delete_and_rebuild_rejected(env):
    created = _seal(env)
    assert created.status_code == 200, created.text
    delivery_id = created.json()["delivery_id"]
    before = _delivery_row(env.db, delivery_id)
    H = _H(env.keys["a"]["key"])

    # 改配置/范围/说明/验收清单
    for field, value in (
        ("tf-v-note", "想改说明"),
        ("tf-v-owner", "someone-else"),
        ("tf-v-indep", []),
        ("tf-v-runs", []),
    ):
        resp = env.client.patch(
            f"/api/agent/tables/tf-ver/rows/{VERSION}", headers=H,
            json={"values": {field: value}},
        )
        assert resp.status_code in (400, 409), (field, resp.text)
    # 退灯（开发验收 done -> todo/failed）
    for field, value in (("tf-v-stage-dev-accept", "todo"), ("tf-v-stage-dev-accept", "failed")):
        resp = env.client.patch(
            f"/api/agent/tables/tf-ver/rows/{VERSION}", headers=H,
            json={"values": {field: value}},
        )
        assert resp.status_code in (400, 409), resp.text
    assert _value(env.db, "tf-ver", VERSION)["tf-v-stage-dev-accept"] == "done"
    assert _value(env.db, "tf-ver", VERSION)["tf-v-indep"] == [SPEC]
    # 改冻结规格与变更单/用例行
    for table, row_id, field, value in (
        ("tf-indep", SPEC, "tf-i-clause", "想改承诺"),
        ("tf-case", CASE, "tf-c-expect", "想改验收清单"),
    ):
        resp = env.client.patch(
            f"/api/agent/tables/{table}/rows/{row_id}", headers=H,
            json={"values": {field: value}},
        )
        assert resp.status_code in (400, 409), (table, resp.text)
    assert _value(env.db, "tf-indep", SPEC)["tf-i-clause"] == "第四灯一次封版与交付凭证"
    assert _value(env.db, "tf-case", CASE)["tf-c-expect"] == "交付摘要与版本用例清单逐项一致且封存后摘要不可被改写"
    # 硬删原件
    for table, row_id in (("tf-ver", VERSION), ("tf-indep", SPEC)):
        resp = env.client.delete(f"/api/agent/tables/{table}/rows/{row_id}", headers=H)
        assert resp.status_code in (400, 409), (table, resp.text)
    assert _value(env.db, "tf-ver", VERSION)
    # 生命周期动作（drop）不能摘走已封版需求
    resp = env.client.post(
        f"/api/agent/tables/tf-indep/rows/{SPEC}/drop", headers=H,
        json={"reason": "想重来", "at": "2026-12-16T02:00:00+08:00"},
    )
    assert resp.status_code in (400, 409), resp.text
    # 同号重建/新操作再次封版
    rebuild = _seal(env, operation_id="seal-rebuild")
    assert rebuild.status_code == 409, rebuild.text
    # 封版后旧版本初始化入口已清退：重新初始化不可达（404），版本与封版事实保持不变。
    resp = env.client.post(
        f"/api/agent/projects/{PROJECT}/init/version", headers=H,
        json={"version_id": VERSION, "use_defaults": True, "expected_revision": 1,
              "operation_id": "reinit-after-seal"},
    )
    assert resp.status_code in (404, 405), resp.text
    # 通用发布入口（无原件核对）也被拒绝，必须走交付发布
    status_field = "tf-v-status"
    resp = env.client.patch(
        f"/api/agent/tables/tf-ver/rows/{VERSION}", headers=H,
        json={"values": {status_field: "released"}},
    )
    assert resp.status_code in (400, 409), resp.text
    after = _delivery_row(env.db, delivery_id)
    assert after["manifest_digest"] == before["manifest_digest"]
    assert after["artifact_digest"] == before["artifact_digest"]


def test_us2_as2_refetch_and_append_receipt_preserves_manifest_and_authors(env):
    created = _seal(env)
    assert created.status_code == 200, created.text
    delivery_id = created.json()["delivery_id"]
    before = _delivery_row(env.db, delivery_id)
    H_b = _H(env.keys["b"]["key"])
    # 现场重置后再按待办取同一成品，字节与摘要不变。
    a1 = env.client.get(f"{RELEASE}/{delivery_id}/artifact", headers=H_b)
    a2 = env.client.get(f"{RELEASE}/{delivery_id}/artifact", headers=H_b)
    assert a1.status_code == 200 and a2.status_code == 200
    assert a1.content == a2.content == env.artifact.read_bytes()
    assert a1.headers["x-artifact-digest"] == before["artifact_digest"]
    # B 追加核验回执（只追加事件）。
    ev = env.client.post(
        f"{RELEASE}/{delivery_id}/events", headers=H_b,
        json={"operation_id": "ev-1", "expected_revision": 1, "kind": "receipt",
              "body": {"checked": True, "digest": before["artifact_digest"]}},
    )
    assert ev.status_code == 200, ev.text
    ev_data = ev.json()
    assert ev_data["revision"] == 2
    assert ev_data["manifest_digest"] == before["manifest_digest"]
    view = env.client.get(f"{RELEASE}/{delivery_id}", headers=H_b).json()
    assert view["manifest_digest"] == before["manifest_digest"]
    assert view["artifact"]["digest"] == before["artifact_digest"]
    kinds = [item["kind"] for item in view["events"]]
    assert kinds == ["sealed", "receipt"]
    sealed_event, receipt_event = view["events"]
    assert sealed_event["subject_id"] == "agent-a"
    assert receipt_event["subject_id"] == "agent-b"
    assert receipt_event["body"]["detail"]["checked"] is True
    # 重放同事件操作返回原回执，不重复追加。
    ev2 = env.client.post(
        f"{RELEASE}/{delivery_id}/events", headers=H_b,
        json={"operation_id": "ev-1", "expected_revision": 1, "kind": "receipt",
              "body": {"checked": True, "digest": before["artifact_digest"]}},
    )
    assert ev2.status_code == 200 and ev2.json() == ev_data
    view2 = env.client.get(f"{RELEASE}/{delivery_id}", headers=H_b).json()
    assert [item["kind"] for item in view2["events"]] == ["sealed", "receipt"]
    assert _delivery_row(env.db, delivery_id)["manifest_digest"] == before["manifest_digest"]


def test_us2_as3_release_rejects_resigned_or_repacked_artifact(env):
    created = _seal(env)
    assert created.status_code == 200, created.text
    delivery_id = created.json()["delivery_id"]
    H = _H(env.keys["a"]["key"])
    rev = _advance_test_accept(env)

    # 发布时声称换了新摘要（二次签名/重打包）→ 拒绝。
    wrong = env.client.post(
        f"{RELEASE}/{delivery_id}/release", headers=H,
        json={"operation_id": "rel-1", "expected_revision": rev,
              "artifact_digest": "sha256:" + "f" * 64},
    )
    assert wrong.status_code == 409, wrong.text
    assert "摘要" in wrong.json()["error"]
    # 归档文件内容被替换（重新打包）→ 即使不给摘要也拒绝。
    original = env.artifact.read_bytes()
    env.artifact.write_bytes(b"repacked-different-bytes")
    changed = env.client.post(
        f"{RELEASE}/{delivery_id}/release", headers=H,
        json={"operation_id": "rel-2", "expected_revision": rev},
    )
    assert changed.status_code == 409, changed.text
    assert "摘要" in changed.json()["error"] or "原件" in changed.json()["error"]
    assert _value(env.db, "tf-ver", VERSION)["tf-v-status"] == "planned"
    # 恢复封存原件后可正常提升同一成品。
    env.artifact.write_bytes(original)
    ok = env.client.post(
        f"{RELEASE}/{delivery_id}/release", headers=H,
        json={"operation_id": "rel-3", "expected_revision": rev,
              "artifact_digest": _digest(original)},
    )
    assert ok.status_code == 200, ok.text
    data = ok.json()
    assert data["status"] == "released" and data["version_status"] == "released"
    assert _value(env.db, "tf-ver", VERSION)["tf-v-status"] == "released"
    row = _delivery_row(env.db, delivery_id)
    assert row["status"] == "released"
    # 已发布后不能再次发布。
    again = env.client.post(
        f"{RELEASE}/{delivery_id}/release", headers=H,
        json={"operation_id": "rel-4", "expected_revision": rev + 1,
              "artifact_digest": _digest(original)},
    )
    assert again.status_code == 409, again.text


def test_prepare_records_lines_and_seal_uses_them(env):
    H = _H(env.keys["a"]["key"])
    prep = env.client.post(
        RELEASE + "/prepare", headers=H,
        json={"version_id": VERSION, "operation_id": "prep-1",
              "expected_revision": 0, "default_line": "main",
              "base_line": "v1.9.0-base", "actual_revision": "a" * 40,
              "contributors": ["agent-a"],
              "differences": "单线直接交付", "dev_evidence": {"self": "ok"}},
    )
    assert prep.status_code == 200, prep.text
    assert prep.json()["revision"] == 1
    body = _payload(env)
    body.pop("default_line")
    body.pop("base_line")
    resp = env.client.post(RELEASE, headers=H, json=body)
    assert resp.status_code == 200, resp.text
    view = env.client.get(
        f"{RELEASE}/{resp.json()['delivery_id']}", headers=_H(env.keys["b"]["key"])
    ).json()
    assert view["manifest"]["source"]["default_line"] == "main"
    assert view["manifest"]["source"]["base_line"] == "v1.9.0-base"
    assert view["manifest"]["prep"]["contributors"] == ["agent-a"]
    assert view["manifest"]["prep"]["actual_revision"] == "a" * 40

"""071 工作收件与双向接续（v1.8.0 / DEP-13-BR）回归测试。

覆盖 071 的 6 个验收场景：
- US1 AS1 启动查询（零副作用）/ AS2 并发领取只有一方有效 / AS3 空白会话领取并取得材料、检查点；
- US2 AS1 提问—答复—原责任续办 / AS2 操作号重放与异体冲突、预期修订 / AS3 接替后旧提交被拒、
  迟到补证只追加、新执行者看到原检查点；
- 配置缺口（无人有权领取）与看板六灯不被自动改动。
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from tableflow import auth
from tableflow.app import app
from tableflow.db import connect_write
from tableflow.seed import write_seed
from test_skill_e2e_083 import PROJECT, VERSION, skill_board

TZ = timezone(timedelta(hours=8))
WORK_BASE = f"/api/agent/v3/projects/{PROJECT}/work"
TAO = ("claim", "renew", "unclaim", "checkpoint", "ask", "complete")


def _h(key: str) -> dict[str, str]:
    return {"X-API-Key": key}


def _op(name: str) -> str:
    return hashlib.sha256(f"{name}-{datetime.now().timestamp()}".encode()).hexdigest()[:32]


def _issue(db: Path, label: str, subject: str, scope: list[str]) -> dict:
    conn = connect_write(db)
    try:
        record, raw = auth.issue_key(
            conn, label, subject_id=subject, project_id=PROJECT, scope=scope
        )
        return {"id": record["id"], "key": raw, "label": label}
    finally:
        conn.close()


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
        {"entry_id": "e-a", "credential": "unverified", "process": "shared",
         "data": "user_declared", "basis": "测试声明"},
        {"entry_id": "e-b", "credential": "unverified", "process": "shared",
         "data": "user_declared", "basis": "测试声明"},
    ]
    defaults = {
        "dev": {"agent_id": "agent-a", "entry_id": "e-a"},
        "test": {"agent_id": "agent-b", "entry_id": "e-b"},
    }
    settings = {"coordinator": "本机", "archive": "release/", "test_site": "本机"}
    conn = connect_write(db)
    try:
        conn.execute(
            "INSERT INTO project_inits"
            " (project_id, config_revision, managed_pilot, agents, devices, entries,"
            "  isolation, defaults, settings, updated_at, updated_by)"
            " VALUES (?, 1, 0, ?, ?, ?, ?, ?, ?, ?, 'agent-a')",
            (
                PROJECT, json.dumps(agents, ensure_ascii=False),
                json.dumps(devices, ensure_ascii=False),
                json.dumps(entries, ensure_ascii=False),
                json.dumps(isolation, ensure_ascii=False),
                json.dumps(defaults, ensure_ascii=False),
                json.dumps(settings, ensure_ascii=False), now,
            ),
        )
        conn.execute(
            "INSERT INTO init_drills"
            " (id, project_id, from_agent, to_agent, from_entry, to_entry, piece,"
            "  status, claimed_by, claimed_entry, claimed_key_id, claimed_at,"
            "  response, responded_at, acknowledged_at, created_at, created_by)"
            " VALUES ('drill-init', ?, 'agent-a', 'agent-b', 'e-a', 'e-b', '{}',"
            "  'acknowledged', 'agent-b', 'e-b', 'k-test', ?, '{}', ?, ?, ?, 'agent-a')",
            (PROJECT, now, now, now, now),
        )
        conn.commit()
    finally:
        conn.close()


@pytest.fixture()
def env(tmp_path, monkeypatch):
    db = tmp_path / "work071.db"
    write_seed(db, skill_board())
    _insert_init_state(db)
    keys = {
        "a": _issue(db, "agent-a-dev", "agent-a", ["init", "work"]),
        "a2": _issue(db, "agent-a-session2", "agent-a", ["work"]),
        "b": _issue(db, "agent-b-dev", "agent-b", ["work"]),
        "b2": _issue(db, "agent-b-session2", "agent-b", ["work"]),
    }
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    with TestClient(app) as client:
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/init/version",
            headers=_h(keys["a"]["key"]),
            json={"version_id": VERSION, "use_defaults": True},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["result"] == "success"
        assert data["delegation"]["dev_agent"] == "agent-a"
        assert data["delegation"]["test_agent"] == "agent-b"
        yield SimpleNamespace(client=client, db=db, keys=keys, version=VERSION)


def _post(env, key: str | dict, path: str, body: dict):
    real_key = key["key"] if isinstance(key, dict) else key
    return env.client.post(path, headers=_h(real_key), json=body)


def _get(env, key: str | dict, path: str):
    real_key = key["key"] if isinstance(key, dict) else key
    return env.client.get(path, headers=_h(real_key))


def _create_work(env, *, allowed=None, title="验收 v1.8.0 交付", materials=None,
                 checkpoint=None, role="test") -> dict:
    body = {
        "version_id": env.version,
        "required_role": role,
        "title": title,
        "summary": "交接说明",
        "materials": materials if materials is not None else [
            {"kind": "file", "ref": "release/_a-v180/pkg.tar"},
            "specs/071-work-inbox/spec.md",
        ],
        "checkpoint": checkpoint or {"stage": "handoff"},
        "priority": 20,
        "operation_id": _op("create"),
        "expected_revision": 1,
    }
    if allowed is not None:
        body["allowed_actions"] = allowed
    resp = _post(env, env.keys["a"], WORK_BASE, body)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["result"] == "success", data
    return data


def _claim(env, key, work_id: str, expected: int, *, op_id: str | None = None,
           ttl: int | None = None):
    body = {
        "operation_id": op_id or _op("claim"),
        "expected_revision": expected,
    }
    if ttl is not None:
        body["ttl_seconds"] = ttl
    return _post(env, key, f"{WORK_BASE}/{work_id}/claim", body)


def _version_row(db: Path) -> dict:
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT data FROM row_records WHERE table_id = 't-ver' AND id = ?",
            (VERSION,),
        ).fetchone()
        return json.loads(row["data"]) if row else {}
    finally:
        conn.close()


def _work_claims(db: Path, work_id: str) -> list[dict]:
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM work_claims WHERE work_id = ? ORDER BY attempt", (work_id,)
        ).fetchall()]
    finally:
        conn.close()


def _work_row(db: Path, work_id: str) -> dict:
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT * FROM work_items WHERE id = ?", (work_id,)
        ).fetchone()
        return dict(row) if row else {}
    finally:
        conn.close()


def _events(db: Path, work_id: str, kind: str | None = None) -> list[dict]:
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    sql = "SELECT * FROM work_events WHERE work_id = ?"
    params: list = [work_id]
    if kind:
        sql += " AND kind = ?"
        params.append(kind)
    try:
        return [dict(r) for r in conn.execute(sql + " ORDER BY id", params).fetchall()]
    finally:
        conn.close()


# ---------- US1 ----------

def test_us1_as1_as3_query_is_side_effect_free_and_blank_session_claims(env):
    nodes_before = _version_row(env.db)

    # 启动查询：B 尚无自己的工作，但能知道需启动谁，且不产生领取。
    resp = _get(env, env.keys["b"], WORK_BASE + "/next")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["next"] is None
    assert data["configuration_gaps"] == []
    assert data["others"], "应能看到其他责任主体的待办摘要"
    assert "启动" in data["hint"] or "等待" in data["hint"]
    assert _work_claims(env.db, data["others"][0]["work_id"]) == []

    # 版本初始化生成了唯一的开发首项；重复初始化不再生成。
    conn = sqlite3.connect(env.db)
    count = conn.execute(
        "SELECT COUNT(*) FROM work_items WHERE source = 'version_init'"
    ).fetchone()[0]
    conn.close()
    assert count == 1
    resp = env.client.post(
        f"/api/agent/projects/{PROJECT}/init/version",
        headers=_h(env.keys["a"]["key"]),
        json={"version_id": env.version, "use_defaults": True, "expected_revision": 1},
    )
    assert resp.status_code == 200, resp.text
    conn = sqlite3.connect(env.db)
    assert conn.execute(
        "SELECT COUNT(*) FROM work_items WHERE source = 'version_init'"
    ).fetchone()[0] == 1
    conn.close()

    # A 留下待办并退出（这里由 A 受理交接给 B），B 从空白会话自行发现。
    created = _create_work(env)
    work_id = created["work_id"]
    assert _work_claims(env.db, work_id) == []

    resp = _get(env, env.keys["b"], WORK_BASE + "/next")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["next"] and data["next"]["id"] == work_id
    assert data["next"]["status"] == "ready"
    assert data["next"]["materials"][0]["ref"] == "release/_a-v180/pkg.tar"
    assert data["next"]["checkpoint"] == {"stage": "handoff"}
    assert data["counts"]["actionable"] >= 1
    # 查询本身没有领取副作用，任务与修订不变。
    assert _work_claims(env.db, work_id) == []
    assert _work_row(env.db, work_id)["revision"] == 1
    assert _work_row(env.db, work_id)["status"] == "ready"

    # 领取后 show 展开材料、检查点与允许动作。
    claimed = _claim(env, env.keys["b"], work_id, 1)
    assert claimed.status_code == 200, claimed.text
    claim = claimed.json()
    assert claim["claim_id"] and claim["attempt"] == 1
    assert claim["expires_at"]
    assert claim["revision"] == 2
    shown = _get(env, env.keys["b"], f"{WORK_BASE}/{work_id}")
    assert shown.status_code == 200, shown.text
    detail = shown.json()
    assert detail["status"] == "claimed"
    assert detail["claim"]["claim_id"] == claim["claim_id"]
    assert detail["materials"] == [
        {"kind": "file", "ref": "release/_a-v180/pkg.tar"},
        "specs/071-work-inbox/spec.md",
    ]
    assert detail["checkpoint"] == {"stage": "handoff"}
    assert "claim" in detail["allowed_actions"]
    assert _version_row(env.db) == nodes_before


def test_us1_as2_two_sessions_claiming_same_work_only_one_wins(env):
    created = _create_work(env)
    work_id = created["work_id"]
    first = _claim(env, env.keys["b"], work_id, 1)
    assert first.status_code == 200, first.text
    winner = first.json()
    second = _claim(env, env.keys["b2"], work_id, 1)
    assert second.status_code == 409, second.text
    body = second.json()
    assert body["result"] == "failed"
    assert "领取冲突" in body["error"]
    assert "agent-b" in body["error"] and "代次 1" in body["error"]
    claims = _work_claims(env.db, work_id)
    assert len(claims) == 1
    assert claims[0]["attempt"] == 1 and claims[0]["active"] == 1
    assert claims[0]["id"] == winner["claim_id"]
    # 两方读回的是同一当前状态：工作已被有效领取，不存在第二条执行权。
    shown = _get(env, env.keys["b2"], f"{WORK_BASE}/{work_id}")
    assert shown.status_code == 200, shown.text
    assert shown.json()["claim"]["claim_id"] == winner["claim_id"]
    assert shown.json()["status"] == "claimed"


# ---------- US2 ----------

def test_us2_as1_question_reply_keeps_responsibility_and_does_not_light_nodes(env):
    created = _create_work(env)
    work_id = created["work_id"]
    nodes_before = _version_row(env.db)
    claimed = _claim(env, env.keys["b"], work_id, 1).json()
    claim_id = claimed["claim_id"]

    # B 缺少一条已有证据定位：保存进度、提问并释放执行权退出。
    asked = _post(env, env.keys["b"], f"{WORK_BASE}/{work_id}/ask", {
        "operation_id": _op("ask"),
        "expected_revision": 2,
        "claim_id": claim_id,
        "question": "证据 X 的原始文件路径缺失，请补充引用",
        "checkpoint": {"stage": "waiting_answer", "done": ["step-1"]},
    })
    assert asked.status_code == 200, asked.text
    ask = asked.json()
    question_id = ask["question_work_id"]
    assert ask["status"] == "waiting_answer" and ask["assignee"] == "agent-a"
    # B 的原领取已释放，工作保留等待原因与检查点。
    claims = _work_claims(env.db, work_id)
    assert claims[0]["active"] == 0 and claims[0]["release_reason"] == "asked"
    parent = _work_row(env.db, work_id)
    assert parent["status"] == "waiting_answer"
    assert json.loads(parent["checkpoint"])["stage"] == "waiting_answer"

    # B 重启后看到等待与原因，不会被派新任务；原责任仍是验收。
    b_next = _get(env, env.keys["b"], WORK_BASE + "/next").json()
    assert all(item["id"] != work_id for item in b_next["items"])
    waiting_ids = [item["id"] for item in b_next["waiting"]]
    assert work_id in waiting_ids
    assert "答复" in b_next["waiting"][0]["waiting_reason"]

    # A 启动后自行发现补证问题（阻塞项优先），领取并答复；A 不需要 B 在线。
    a_next = _get(env, env.keys["a"], WORK_BASE + "/next").json()
    assert a_next["next"] and a_next["next"]["id"] == question_id
    assert a_next["next"]["blocking"] is True
    q_claim = _claim(env, env.keys["a"], question_id, 1).json()
    replied = _post(env, env.keys["a"], f"{WORK_BASE}/{question_id}/reply", {
        "operation_id": _op("reply"),
        "expected_revision": 2,
        "claim_id": q_claim["claim_id"],
        "answer": "证据位于 release/_b-v165/evidence/v1.6.5/BUG101-WAIVER/report.md",
        "materials": [{"kind": "file", "ref": "release/_b-v165/evidence/v1.6.5/BUG101-WAIVER/report.md"}],
    })
    assert replied.status_code == 200, replied.text
    rep = replied.json()
    assert rep["status"] == "done"
    assert rep["parent_status"] == "ready"
    # 答复后原工作恢复就绪，原责任主体不变，六灯未自动推进。
    assert _work_row(env.db, question_id)["status"] == "done"
    assert _work_row(env.db, work_id)["status"] == "ready"
    assert _work_row(env.db, work_id)["required_role"] == "test"
    assert _version_row(env.db) == nodes_before

    # B 重启回到原工作，看到答复与原检查点，再领取续办（新代次）。
    b_next = _get(env, env.keys["b"], WORK_BASE + "/next").json()
    assert b_next["next"] and b_next["next"]["id"] == work_id
    shown = _get(env, env.keys["b"], f"{WORK_BASE}/{work_id}")
    assert shown.status_code == 200, shown.text
    detail = shown.json()
    assert detail["checkpoint"]["stage"] == "waiting_answer"
    reply_events = [e for e in detail["events"] if e["kind"] == "reply"]
    assert reply_events and "BUG101-WAIVER" in reply_events[0]["body"]["answer"]
    again = _claim(env, env.keys["b"], work_id, 4)
    assert again.status_code == 200, again.text
    assert again.json()["attempt"] == 2
    assert _version_row(env.db) == nodes_before


def test_us2_as2_operation_receipts_replay_conflict_and_revision(env):
    created = _create_work(env)
    work_id = created["work_id"]
    claim_op = _op("claim")
    claim_body = {"operation_id": claim_op, "expected_revision": 1}
    first = _post(env, env.keys["b"], f"{WORK_BASE}/{work_id}/claim", claim_body)
    assert first.status_code == 200, first.text
    first_data = first.json()
    # 响应丢失后同键同请求重放：返回首次结果，不新增领取或事件，修订不涨。
    replay = _post(env, env.keys["b"], f"{WORK_BASE}/{work_id}/claim", claim_body)
    assert replay.status_code == 200, replay.text
    assert replay.json() == first_data
    assert len(_work_claims(env.db, work_id)) == 1
    assert len(_events(env.db, work_id, "claimed")) == 1
    assert _work_row(env.db, work_id)["revision"] == 2

    # 同键异体：明确冲突。
    conflict = _post(env, env.keys["b"], f"{WORK_BASE}/{work_id}/claim", {
        "operation_id": claim_op, "expected_revision": 1, "ttl_seconds": 99,
    })
    assert conflict.status_code == 409, conflict.text
    assert "operation_id 冲突" in conflict.json()["error"]

    # 预期修订过期：拒绝且不落库。
    stale = _post(env, env.keys["b"], f"{WORK_BASE}/{work_id}/checkpoint", {
        "operation_id": _op("stale"),
        "expected_revision": 1,
        "claim_id": first_data["claim_id"],
        "checkpoint": {"x": 1},
    })
    assert stale.status_code == 409, stale.text
    assert "修订冲突" in stale.json()["error"]
    assert _work_row(env.db, work_id)["revision"] == 2

    # 新会话可按工作/操作号找到原意图与回执；已提交的同键操作不重做。
    cp_op = _op("checkpoint")
    cp_body = {
        "operation_id": cp_op,
        "expected_revision": 2,
        "claim_id": first_data["claim_id"],
        "checkpoint": {"progress": "half", "evidence": ["e1"]},
        "note": "已核对两条",
    }
    cp = _post(env, env.keys["b"], f"{WORK_BASE}/{work_id}/checkpoint", cp_body)
    assert cp.status_code == 200, cp.text
    cp_data = cp.json()
    assert cp_data["revision"] == 3
    cp_replay = _post(env, env.keys["b"], f"{WORK_BASE}/{work_id}/checkpoint", cp_body)
    assert cp_replay.status_code == 200, cp_replay.text
    assert cp_replay.json() == cp_data
    assert len(_events(env.db, work_id, "checkpoint")) == 1
    assert _work_row(env.db, work_id)["revision"] == 3

    receipt = _get(env, env.keys["b"], f"{WORK_BASE}/operations/{cp_op}")
    assert receipt.status_code == 200, receipt.text
    data = receipt.json()
    assert data["work_id"] == work_id
    assert data["result"] == {k: v for k, v in cp_data.items() if k != "result"}
    # 其他主体的凭据不能读取该回执。
    other = _get(env, env.keys["a"], f"{WORK_BASE}/operations/{cp_op}")
    assert other.status_code == 403, other.text

    shown = _get(env, env.keys["b"], f"{WORK_BASE}/{work_id}").json()
    op_ids = [item["operation_id"] for item in shown["operations"]]
    assert cp_op in op_ids and claim_op in op_ids
    assert shown["last_operation"]["operation_id"] == cp_op
    nxt = _get(env, env.keys["b"], WORK_BASE + "/next").json()
    assert nxt["next"]["last_operation"]["operation_id"] == cp_op


def test_us2_as3_takeover_rejects_old_submission_and_preserves_checkpoint(env):
    created = _create_work(env, allowed=list(TAO))
    work_id = created["work_id"]
    first = _claim(env, env.keys["b"], work_id, 1).json()
    old_claim = first["claim_id"]
    cp = _post(env, env.keys["b"], f"{WORK_BASE}/{work_id}/checkpoint", {
        "operation_id": _op("cp1"),
        "expected_revision": 2,
        "claim_id": old_claim,
        "checkpoint": {"progress": "step-1", "remaining": ["step-2"]},
    })
    assert cp.status_code == 200, cp.text
    assert cp.json()["revision"] == 3

    # 领取超时后由新会话接替（唯一有效代次递增）。
    conn = connect_write(env.db)
    try:
        conn.execute(
            "UPDATE work_claims SET expires_at = '2020-01-01T00:00:00+08:00'"
            " WHERE id = ?",
            (old_claim,),
        )
        conn.commit()
    finally:
        conn.close()
    takeover = _claim(env, env.keys["b2"], work_id, 3)
    assert takeover.status_code == 200, takeover.text
    new_claim = takeover.json()
    assert new_claim["attempt"] == 2 and new_claim["claim_id"] != old_claim
    assert new_claim["revision"] == 4

    # 旧会话用旧领取补交通过：被拒绝，状态不变。
    old_submit = _post(env, env.keys["b"], f"{WORK_BASE}/{work_id}/complete", {
        "operation_id": _op("old-complete"),
        "expected_revision": 4,
        "claim_id": old_claim,
        "result": {"passed": True},
    })
    assert old_submit.status_code == 409, old_submit.text
    assert "领取已失效" in old_submit.json()["error"] or "领取已过期" in old_submit.json()["error"]
    assert _work_row(env.db, work_id)["status"] == "claimed"
    assert _work_row(env.db, work_id)["revision"] == 4

    # 新执行者看到原检查点（由旧会话保存），并完成工作。
    shown = _get(env, env.keys["b2"], f"{WORK_BASE}/{work_id}").json()
    assert shown["checkpoint"] == {
        "stage": "handoff", "progress": "step-1", "remaining": ["step-2"],
    }
    done = _post(env, env.keys["b2"], f"{WORK_BASE}/{work_id}/complete", {
        "operation_id": _op("complete"),
        "expected_revision": 4,
        "claim_id": new_claim["claim_id"],
        "result": {"passed": True, "evidence": "release/_b-v180/evidence"},
    })
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "done"
    row = _work_row(env.db, work_id)
    assert row["status"] == "done" and row["revision"] == 5

    # 迟到风险的独立补证路径：旧执行者可追加事件，但不改状态与修订。
    late = _post(env, env.keys["b"], f"{WORK_BASE}/{work_id}/late-evidence", {
        "operation_id": _op("late"),
        "expected_revision": 5,
        "claim_id": old_claim,
        "evidence": {"note": "旧会话在超时后补交的现场日志", "ref": "release/_b-v180/late.log"},
    })
    assert late.status_code == 200, late.text
    assert late.json()["late"] is True
    assert _work_row(env.db, work_id)["status"] == "done"
    assert _work_row(env.db, work_id)["revision"] == 5
    assert _events(env.db, work_id, "late_evidence")


def test_us2_as3_revoked_credential_cannot_query_or_submit(env):
    created = _create_work(env, allowed=list(TAO))
    work_id = created["work_id"]
    claim = _claim(env, env.keys["b"], work_id, 1).json()
    conn = connect_write(env.db)
    try:
        auth.revoke_key(conn, env.keys["b"]["id"], by="test")
    finally:
        conn.close()
    gone = _get(env, env.keys["b"], WORK_BASE + "/next")
    assert gone.status_code == 401, gone.text
    submit = _post(env, env.keys["b"], f"{WORK_BASE}/{work_id}/complete", {
        "operation_id": _op("revoked"),
        "expected_revision": 2,
        "claim_id": claim["claim_id"],
        "result": {"passed": True},
    })
    assert submit.status_code == 401, submit.text
    assert _work_row(env.db, work_id)["status"] == "claimed"


def test_configuration_gap_is_reported_when_role_entry_inactive(env):
    conn = connect_write(env.db)
    try:
        row = conn.execute(
            "SELECT entries FROM project_inits WHERE project_id = ?", (PROJECT,)
        ).fetchone()
        entries = json.loads(row["entries"])
        for entry in entries:
            if entry["id"] == "e-b":
                entry["active"] = False
        conn.execute(
            "UPDATE project_inits SET entries = ? WHERE project_id = ?",
            (json.dumps(entries, ensure_ascii=False), PROJECT),
        )
        conn.commit()
    finally:
        conn.close()
    resp = _get(env, env.keys["b"], WORK_BASE + "/next")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["next"] is None
    assert data["configuration_gaps"], data
    assert any("停用" in gap["problem"] or "无效" in gap["problem"]
               for gap in data["configuration_gaps"])
    assert "配置缺口" in data["hint"]
    conn = sqlite3.connect(env.db)
    initial = conn.execute(
        "SELECT id FROM work_items WHERE source = 'version_init'"
    ).fetchone()[0]
    conn.close()
    claim = _claim(env, env.keys["a"], initial, 1)
    assert claim.status_code in (400, 409), claim.text
    assert _work_claims(env.db, initial) == []


def test_claim_renew_unclaim_receipts_and_release(env):
    created = _create_work(env, allowed=list(TAO))
    work_id = created["work_id"]
    first = _claim(env, env.keys["b"], work_id, 1, ttl=60)
    assert first.status_code == 200, first.text
    claim = first.json()
    renewed = _post(env, env.keys["b"], f"{WORK_BASE}/{work_id}/renew", {
        "operation_id": _op("renew"),
        "expected_revision": 2,
        "claim_id": claim["claim_id"],
        "ttl_seconds": 120,
    })
    assert renewed.status_code == 200, renewed.text
    ren = renewed.json()
    assert ren["attempt"] == 1 and ren["claim_id"] == claim["claim_id"]
    assert ren["expires_at"] != claim["expires_at"]
    assert ren["revision"] == 3

    released = _post(env, env.keys["b"], f"{WORK_BASE}/{work_id}/unclaim", {
        "operation_id": _op("unclaim"),
        "expected_revision": 3,
        "claim_id": claim["claim_id"],
        "checkpoint": {"progress": "half"},
        "note": "等待答复再继续",
    })
    assert released.status_code == 200, released.text
    rel = released.json()
    assert rel["status"] == "ready" and rel["revision"] == 4
    row = _work_row(env.db, work_id)
    assert row["status"] == "ready"
    assert json.loads(row["checkpoint"])["progress"] == "half"
    claims = _work_claims(env.db, work_id)
    assert claims[0]["active"] == 0 and claims[0]["release_reason"] == "returned"
    # 归还后的旧领取不能再提交。
    stale = _post(env, env.keys["b"], f"{WORK_BASE}/{work_id}/checkpoint", {
        "operation_id": _op("stale"),
        "expected_revision": 4,
        "claim_id": claim["claim_id"],
        "checkpoint": {"x": 1},
    })
    assert stale.status_code == 409, stale.text
    # 另一会话领取新代次，且看到归还时保存的检查点。
    again = _claim(env, env.keys["b2"], work_id, 4)
    assert again.status_code == 200, again.text
    assert again.json()["attempt"] == 2
    shown = _get(env, env.keys["b2"], f"{WORK_BASE}/{work_id}").json()
    assert shown["checkpoint"]["progress"] == "half"


def test_us2_as3_delegation_reassignment_invalidates_old_claim(env):
    created = _create_work(env, allowed=list(TAO))
    work_id = created["work_id"]
    first = _claim(env, env.keys["b"], work_id, 1).json()
    old_claim = first["claim_id"]
    cp = _post(env, env.keys["b"], f"{WORK_BASE}/{work_id}/checkpoint", {
        "operation_id": _op("cp-old"),
        "expected_revision": 2,
        "claim_id": old_claim,
        "checkpoint": {"progress": "old-checkpoint"},
    })
    assert cp.status_code == 200, cp.text
    assert cp.json()["revision"] == 3

    # 项目名册增加验收 C 与入口 e-c（已联测），再把本版验收改派给 C。
    conn = connect_write(env.db)
    try:
        row = conn.execute(
            "SELECT agents, entries, isolation FROM project_inits WHERE project_id = ?",
            (PROJECT,),
        ).fetchone()
        agents = json.loads(row["agents"])
        entries = json.loads(row["entries"])
        isolation = json.loads(row["isolation"])
        agents.append({"id": "agent-c", "name": "验收 C", "capabilities": ["test"]})
        entries.append({
            "id": "e-c", "device_id": "dev-local", "agent_id": "agent-c",
            "receive_mode": "manual", "credential_ref": "ref-c",
            "capabilities": ["test"], "active": True,
        })
        isolation.append({
            "entry_id": "e-c", "credential": "unverified", "process": "shared",
            "data": "user_declared", "basis": "测试声明",
        })
        conn.execute(
            "UPDATE project_inits SET agents=?, entries=?, isolation=? WHERE project_id=?",
            (
                json.dumps(agents, ensure_ascii=False),
                json.dumps(entries, ensure_ascii=False),
                json.dumps(isolation, ensure_ascii=False), PROJECT,
            ),
        )
        now = datetime.now(TZ).isoformat(timespec="seconds")
        conn.execute(
            "INSERT INTO init_drills"
            " (id, project_id, from_agent, to_agent, from_entry, to_entry, piece,"
            "  status, claimed_by, claimed_entry, claimed_key_id, claimed_at,"
            "  response, responded_at, acknowledged_at, created_at, created_by)"
            " VALUES ('drill-c', ?, 'agent-a', 'agent-c', 'e-a', 'e-c', '{}',"
            "  'acknowledged', 'agent-c', 'e-c', 'k-test', ?, '{}', ?, ?, ?, 'agent-a')",
            (PROJECT, now, now, now, now),
        )
        conn.commit()
    finally:
        conn.close()
    resp = env.client.post(
        f"/api/agent/projects/{PROJECT}/init/version",
        headers=_h(env.keys["a"]["key"]),
        json={
            "version_id": env.version, "test_agent": "agent-c", "test_entry": "e-c",
            "expected_revision": 1,
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["delegation"]["test_agent"] == "agent-c"
    assert resp.json()["revision"] == 2

    key_c = _issue(env.db, "agent-c-dev", "agent-c", ["work"])
    # 改派立即终止旧执行权：旧主体不能再提交。
    old_submit = _post(env, env.keys["b"], f"{WORK_BASE}/{work_id}/complete", {
        "operation_id": _op("old-reassigned"),
        "expected_revision": 3,
        "claim_id": old_claim,
        "result": {"passed": True},
    })
    assert old_submit.status_code == 403, old_submit.text
    assert "验收" in old_submit.json()["error"]
    # 新责任主体可以领取，旧领取失效且原检查点保留。
    takeover = _claim(env, key_c, work_id, 3)
    assert takeover.status_code == 200, takeover.text
    data = takeover.json()
    assert data["attempt"] == 2
    shown = _get(env, key_c, f"{WORK_BASE}/{work_id}").json()
    assert shown["checkpoint"]["progress"] == "old-checkpoint"
    assert _work_claims(env.db, work_id)[0]["release_reason"] == "reassigned"
    # 旧主体已无待办。
    b_next = _get(env, env.keys["b"], WORK_BASE + "/next").json()
    assert b_next["next"] is None

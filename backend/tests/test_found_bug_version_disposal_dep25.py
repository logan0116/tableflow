"""DEP-25-BR：本版发现非空 ⇒ ⑥不得 done + 发布状态 dropped 的回归。

覆盖 d ep25 C01~C08 的核心路径：后端原子处置/幂等/多生命周期、
通用写与发布/关闭门禁拒绝绕过、tf-register/tf-release/tf-test-check 技能同步。
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed
from test_dual_state_117_118 import ADMIN, _dual_seed
from test_skill_e2e_083 import PROJECT, REPO_ROOT, VERSION, run_skill, running_board, skill_board

SKILLS = REPO_ROOT / "skills"


def _field(fid, name, type_, options, order):
    return {"id": fid, "name": name, "type": type_, "options": options, "order": order, "visible": 1}


def _field_id(conn: sqlite3.Connection, table_id: str, name: str) -> str:
    row = conn.execute(
        "SELECT id FROM fields WHERE table_id=? AND name=?", (table_id, name)
    ).fetchone()
    assert row is not None, (table_id, name)
    return row[0]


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


def _h(key: str) -> dict:
    return {"X-API-Key": key, "X-Origin": "agent"}


@pytest.fixture()
def dual_env(tmp_path, monkeypatch):
    def make(
        *,
        last: str = "done",
        status: str = "planned",
        found: bool = False,
        close_reason: str | None = None,
        close_at: str | None = None,
        keep_close_fields: bool = True,
    ):
        seed = _dual_seed(version_done=("开发", "开发验收", "测试", "测试验收"))
        fids = seed.pop("field_ids")
        by_id = {t["id"]: t for t in seed["projects"][0]["tables"]}
        vf = fids["t-ver"]
        ver_values = by_id["t-ver"]["rows"][0]["values"]
        ver_values[vf["测试验收"]] = last
        ver_values[vf["发布状态"]] = status
        for node in ("版本需求设计", "测试设计", "开发", "开发验收", "测试"):
            ver_values[vf[node]] = "done"
        ver_values[vf["关联的已知bug"]] = []
        if close_reason is not None:
            ver_values[vf["关闭理由"]] = close_reason
        if close_at is not None:
            ver_values[vf["关闭时间"]] = close_at
        if not keep_close_fields:
            for name in ("关闭理由", "关闭时间"):
                ver_values.pop(vf[name], None)
            by_id["t-ver"]["fields"] = [
                f for f in by_id["t-ver"]["fields"] if f["name"] not in ("关闭理由", "关闭时间")
            ]
        if found:
            bf = fids["t-bug"]
            bug_id = "BUG-v1.0.0-01"
            bug_values = {
                bf["编号"]: bug_id,
                bf["标题"]: "本版发现缺陷",
                bf["严重度"]: "major",
                bf["来源"]: "manual",
                bf["发现版本号"]: ["v1.0.0"],
                bf["证据"]: "复现证据",
                bf["开发状态"]: "pending",
                bf["测试状态"]: "pending",
            }
            by_id["t-bug"]["rows"] = [{"id": bug_id, "values": bug_values}]
            if "本版发现" in vf:
                ver_values[vf["本版发现"]] = [bug_id]
            if "本版发现数" in vf:
                ver_values[vf["本版发现数"]] = 1
        db = tmp_path / f"dep25-{last}-{status}-{int(found)}-{int(keep_close_fields)}.db"
        write_seed(db, seed)
        monkeypatch.setenv("TABLEFLOW_DB", str(db))
        monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
        monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
        monkeypatch.delenv("TF_SKILLS_DIR", raising=False)
        client = TestClient(app)
        return client, db, fids

    yield make


# ---------------------------------------------------------------------------
# 后端领域动作/门禁 (C01~C06)
# ---------------------------------------------------------------------------


def test_dep25_bug_found_disposes_found_version_and_is_idempotent(dual_env):
    """R-BUG-011：发现版本处置⑥failed/dropped/关闭理由时间/发布条件与幂等，保留其他灯/范围/历史。"""
    client, db, fids = dual_env(found=True, last="done", status="planned")
    with client:
        resp = client.post(
            f"/api/admin/projects/{PROJECT}/identity/init", json={},
            headers={"X-Admin-Token": ADMIN},
        )
        assert resp.status_code == 200, resp.text
        keys = {k["role"]: k["api_key"] for k in resp.json()["keys"]}
        dev = _h(keys["dev"])
        conn = sqlite3.connect(db)
        try:
            before = _row(db, "t-ver", "v1.0.0")
            fields_before = set(before)
        finally:
            conn.close()
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/bug-found",
            json={"reason": "发现缺陷 BUG-v1.0.0-01"}, headers=dev,
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["changed"] is True
        assert "测试验收" in body["fields"] and "发布状态" in body["fields"]
        assert "关闭理由" in body["fields"] and "关闭时间" in body["fields"]
        after = _row(db, "t-ver", "v1.0.0")
        assert set(after) == fields_before or fields_before <= set(after)
        assert after[fids["t-ver"]["测试验收"]] == "failed"
        assert after[fids["t-ver"]["发布状态"]] == "dropped"
        assert after[fids["t-ver"]["关闭理由"]]
        assert after[fids["t-ver"]["关闭时间"]]
        assert after[fids["t-ver"]["本版发现"]] == ["BUG-v1.0.0-01"]
        assert after[fids["t-ver"]["本版发现数"]] == 1
        for node in ("版本需求设计", "测试设计", "开发", "开发验收", "测试"):
            assert after[fids["t-ver"][node]] == "done"
        # 范围/用例清单/run/测试版本号/已知bug集合保留
        for name in ("独立需求管理", "依赖需求管理", "用例清单", "测试用例", "测试版本号", "关联的已知bug"):
            if name in fids["t-ver"]:
                assert after.get(fids["t-ver"][name]) == before.get(fids["t-ver"][name])
        reason, at = after[fids["t-ver"]["关闭理由"]], after[fids["t-ver"]["关闭时间"]]
        conn = sqlite3.connect(db)
        try:
            change_count = conn.execute(
                "SELECT COUNT(*) FROM business_changes WHERE table_id='t-ver' AND row_id='v1.0.0'"
            ).fetchone()[0]
        finally:
            conn.close()
        resp2 = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/bug-found",
            json={"reason": "重复处置"}, headers=dev,
        )
        assert resp2.status_code == 200, resp2.text
        assert resp2.json()["changed"] is False
        after2 = _row(db, "t-ver", "v1.0.0")
        assert after2[fids["t-ver"]["关闭理由"]] == reason
        assert after2[fids["t-ver"]["关闭时间"]] == at
        conn = sqlite3.connect(db)
        try:
            change_count2 = conn.execute(
                "SELECT COUNT(*) FROM business_changes WHERE table_id='t-ver' AND row_id='v1.0.0'"
            ).fetchone()[0]
        finally:
            conn.close()
        assert change_count2 == change_count


@pytest.mark.parametrize("last", ["todo", "doing", "failed"])
def test_dep25_found_bug_blocks_or_disposes_before_last_done(dual_env, last):
    """R-BUG-011：本版发现非空时⑥todo/doing/failed 均触发处置且⑥done 绕过被拒。"""
    client, db, fids = dual_env(found=True, last=last, status="planned")
    with client:
        resp = client.post(
            f"/api/admin/projects/{PROJECT}/identity/init", json={},
            headers={"X-Admin-Token": ADMIN},
        )
        assert resp.status_code == 200
        key = {k["role"]: k["api_key"] for k in resp.json()["keys"]}["dev"]
        headers = _h(key)
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/bug-found",
            json={"reason": "本版发现非空"}, headers=headers,
        )
        assert resp.status_code == 200, resp.text
        after = _row(db, "t-ver", "v1.0.0")
        assert after[fids["t-ver"]["测试验收"]] == "failed"
        assert after[fids["t-ver"]["发布状态"]] == "dropped"
        assert after[fids["t-ver"]["关闭理由"]]
        assert after[fids["t-ver"]["关闭时间"]]
        # 通用写尝试置⑥done/普通关闭绕过均拒绝
        resp = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0",
            json={"values": {fids["t-ver"]["测试验收"]: "done"}}, headers=headers,
        )
        assert resp.status_code in (400, 409), resp.text
        assert "本版发现" in resp.text or "dropped" in resp.text
        assert _row(db, "t-ver", "v1.0.0")[fids["t-ver"]["测试验收"]] == "failed"


def test_dep25_dropped_done_preserves_close_fields_and_missing_close_safe(dual_env):
    """R-BUG-011：已 dropped/⑥done 补失败并保留首次关闭字段；旧契约缺关闭字段兼容。"""
    client, db, fids = dual_env(
        found=True, last="done", status="dropped",
        close_reason="已有理由", close_at="2026-01-01T00:00:00+08:00",
    )
    with client:
        resp = client.post(
            f"/api/admin/projects/{PROJECT}/identity/init", json={}, headers={"X-Admin-Token": ADMIN},
        )
        assert resp.status_code == 200
        headers = _h({k["role"]: k["api_key"] for k in resp.json()["keys"]}["dev"])
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/bug-found",
            json={"reason": "新理由"}, headers=headers,
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["changed"] is True
        # 已 dropped 但⑥done：只补⑥failed；已有理由/时间不覆盖
        assert "测试验收" in body["fields"]
        assert "关闭理由" not in body["fields"] and "关闭时间" not in body["fields"]
        after = _row(db, "t-ver", "v1.0.0")
        assert after[fids["t-ver"]["测试验收"]] == "failed"
        assert after[fids["t-ver"]["关闭理由"]] == "已有理由"
        assert after[fids["t-ver"]["关闭时间"]] == "2026-01-01T00:00:00+08:00"
    # 缺关闭字段的旧契约：安全跳过，不崩溃
    client2, db2, fids2 = dual_env(
        found=True, last="done", status="planned", keep_close_fields=False,
    )
    with client2:
        resp = client2.post(
            f"/api/admin/projects/{PROJECT}/identity/init", json={}, headers={"X-Admin-Token": ADMIN},
        )
        assert resp.status_code == 200
        headers = _h({k["role"]: k["api_key"] for k in resp.json()["keys"]}["dev"])
        resp = client2.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/bug-found",
            json={"reason": "缺字段兼容"}, headers=headers,
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["changed"] is True
        after = _row(db2, "t-ver", "v1.0.0")
        assert after[fids2["t-ver"]["测试验收"]] == "failed"
        assert after[fids2["t-ver"]["发布状态"]] == "dropped"


def test_dep25_release_and_generic_gates_reject_bypass(dual_env):
    """R-BUG-011：本版发现非空时通用写⑥done/删除发现/普通关闭/挂已知bug/发布预检与发布均不得绕过。"""
    client, db, fids = dual_env(found=True, last="done", status="planned")
    with client:
        resp = client.post(
            f"/api/admin/projects/{PROJECT}/identity/init", json={}, headers={"X-Admin-Token": ADMIN},
        )
        assert resp.status_code == 200
        headers = _h({k["role"]: k["api_key"] for k in resp.json()["keys"]}["dev"])
        before = _row(db, "t-ver", "v1.0.0")
        # 本版发现非空时，通用写不得置⑥done
        resp = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0",
            json={"values": {fids["t-ver"]["测试验收"]: "done"}}, headers=headers,
        )
        assert resp.status_code in (400, 409), resp.text
        assert "本版发现" in resp.text
        # 通用写删除本版发现被拒
        resp = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0",
            json={"values": {fids["t-ver"]["本版发现"]: []}}, headers=headers,
        )
        assert resp.status_code in (400, 403, 409), resp.text
        # 普通关闭绕过（⑥仍 done）被拒
        resp = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0",
            json={"values": {
                fids["t-ver"]["发布状态"]: "dropped",
                fids["t-ver"]["关闭理由"]: "绕过关闭",
                fids["t-ver"]["关闭时间"]: "2026-01-01T00:00:00+08:00",
            }}, headers=headers,
        )
        assert resp.status_code in (400, 409), resp.text
        # 把本版发现缺陷挂入待清集合被拒
        resp = client.patch(
            "/api/agent/tables/t-ver/rows/v1.0.0",
            json={"values": {fids["t-ver"]["关联的已知bug"]: ["BUG-v1.0.0-01"]}},
            headers=headers,
        )
        assert resp.status_code in (400, 409), resp.text
        # 发布预检/正式发布被拒
        for path in ("release/preflight", "release"):
            resp = client.post(
                f"/api/agent/projects/{PROJECT}/versions/v1.0.0/{path}",
                json={}, headers=headers,
            )
            assert resp.status_code in (400, 409), (path, resp.text)
        # 未发生绕过写入（除可能的失败审计外，版本业务字段未变）
        after = _row(db, "t-ver", "v1.0.0")
        assert after[fids["t-ver"]["测试验收"]] == before[fids["t-ver"]["测试验收"]]
        assert after[fids["t-ver"]["发布状态"]] == "planned"


def test_dep25_bug_found_missing_reason_is_zero_write(dual_env):
    client, db, fids = dual_env(found=True, last="done", status="planned")
    with client:
        resp = client.post(
            f"/api/admin/projects/{PROJECT}/identity/init", json={}, headers={"X-Admin-Token": ADMIN},
        )
        assert resp.status_code == 200
        headers = _h({k["role"]: k["api_key"] for k in resp.json()["keys"]}["dev"])
        before = _row(db, "t-ver", "v1.0.0")
        resp = client.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/bug-found",
            json={"reason": "  "}, headers=headers,
        )
        assert resp.status_code == 400
        assert _row(db, "t-ver", "v1.0.0") == before


# ---------------------------------------------------------------------------
# tf-register / tf-release / tf-test-check 技能回归 (C01~C07)
# ---------------------------------------------------------------------------


def _skill_board(*, last_light: str = "done", status: str = "planned",
                 with_found_field: bool = True, with_close: bool = True,
                 found: bool = False):
    version = {"id": VERSION, "values": {
        "v-version": VERSION, "v-status": status,
        **{f"v-node-{i}": ("done" if i < 5 else last_light) for i in range(6)},
        "v-indep": [], "v-dep": [], "v-runs": [], "v-bug": [],
        "v-test-version": f"{VERSION}test",
    }}
    data = skill_board(versions=[version])
    ver = next(t for t in data["projects"][0]["tables"] if t["id"] == "t-ver")
    if with_close:
        ver["fields"] += [
            _field("v-close-reason", "关闭理由", "text", None, 16),
            _field("v-closed-at", "关闭时间", "datetime", None, 17),
        ]
        ver["rows"][0]["values"]["v-close-reason"] = ""
        ver["rows"][0]["values"]["v-closed-at"] = ""
    if not with_found_field:
        ver["fields"] = [f for f in ver["fields"] if f["name"] != "本版发现"]
        for row in ver["rows"]:
            row["values"].pop("v-found", None)
    if found:
        bug_table = next(t for t in data["projects"][0]["tables"] if t["id"] == "t-bug")
        bug_table["rows"].append({"id": "BUG-v0.8.3-01", "values": {
            "b-id": "BUG-v0.8.3-01", "b-title": "本版发现缺陷", "b-status": "open",
            "b-severity": "major", "b-source": "manual", "b-found": [VERSION],
            "b-evidence": "复现",
        }})
        if with_found_field:
            ver["rows"][0]["values"]["v-found"] = ["BUG-v0.8.3-01"]
    return data


def _bugs(db: Path) -> dict[str, dict]:
    return _table_rows(db, "t-bug")


def test_dep25_register_effect_done_todo_doing_failed_and_replay(tmp_path):
    """R-BUG-011：登记新 bug 命中发现版本触发处置，⑥各状态一致且重放幂等保留历史。"""
    for last in ("done", "todo", "doing", "failed"):
        with running_board(_skill_board(last_light=last), tmp_path / last) as (base, db):
            args = [
                "--bug", "--title", f"缺陷-{last}", "--severity", "major",
                "--source", "manual", "--found-version", VERSION, "--evidence", "复现步骤",
            ]
            code, preview, raw = run_skill("tf-register", args, base=base)
            assert code == 0, raw[-2000:]
            conf = preview["confirmation"][0]
            assert conf["version_effect"] == {
                "version": VERSION, "test_accept": "failed", "release_status": "dropped",
            }
            code, applied, raw2 = run_skill(
                "tf-register", [*args, "--apply", "--confirm", preview["confirmation_id"]],
                base=base,
            )
            assert code == 0, raw2[-3000:]
            ver = _row(db, "t-ver", VERSION)
            assert ver["v-status"] == "dropped", last
            assert ver["v-node-5"] == "failed", last
            assert ver["v-close-reason"] and ver["v-closed-at"], last
            assert ver["v-test-version"] == f"{VERSION}test"
            assert len(_bugs(db)) == 1
            assert applied.get("version_effects")
            assert len(applied["version_effects"]) == 1
            reason, at = ver["v-close-reason"], ver["v-closed-at"]
            # 重放：重新预览识别 reconcile，再次 apply 幂等，不改关闭时间/历史
            code3, preview2, raw3 = run_skill("tf-register", args, base=base)
            assert code3 == 0, raw3[-2000:]
            assert preview2["confirmation"][0]["action"] == "reconcile"
            assert preview2["confirmation"][0]["version_effect"] is not None
            code4, applied2, raw4 = run_skill(
                "tf-register",
                [*args, "--apply", "--confirm", preview2["confirmation_id"]], base=base,
            )
            assert code4 == 0, raw4[-3000:]
            ver2 = _row(db, "t-ver", VERSION)
            assert ver2["v-close-reason"] == reason
            assert ver2["v-closed-at"] == at
            assert len(_bugs(db)) == 1
            assert applied2["version_effects"][0]["changed"] is False


def test_dep25_register_multi_bug_same_version_single_disposition(tmp_path):
    """R-BUG-011：同批多 bug 命中同版只处置一次且旧确认失效。"""
    with running_board(_skill_board(), tmp_path) as (base, db):
        items = [
            {"type": "bug", "id": "BUG-v0.8.3-11", "title": "同批缺陷1", "severity": "major",
             "source": "manual", "found_version": VERSION, "evidence": "证据1"},
            {"type": "bug", "id": "BUG-v0.8.3-12", "title": "同批缺陷2", "severity": "major",
             "source": "manual", "found_version": VERSION, "evidence": "证据2"},
        ]
        payload = json.dumps({"items": items}, ensure_ascii=False)
        code, preview, raw = run_skill("tf-register", ["--json", payload], base=base)
        assert code == 0, raw[-3000:]
        assert all(c["version_effect"] for c in preview["confirmation"])
        code, applied, raw2 = run_skill(
            "tf-register", ["--json", payload, "--apply", "--confirm", preview["confirmation_id"]],
            base=base,
        )
        assert code == 0, raw2[-3000:]
        ver = _row(db, "t-ver", VERSION)
        assert ver["v-status"] == "dropped" and ver["v-node-5"] == "failed"
        assert len(_bugs(db)) >= 2
        assert len(applied["version_effects"]) == 1
        assert sorted(applied["version_effects"][0]["bugs"]) == ["BUG-v0.8.3-11", "BUG-v0.8.3-12"]
        conn = sqlite3.connect(db)
        try:
            close_changes = conn.execute(
                "SELECT COUNT(*) FROM business_changes WHERE table_id='t-ver' AND row_id=? AND field_name='关闭时间'",
                (VERSION,),
            ).fetchone()[0]
        finally:
            conn.close()
        assert close_changes == 1
        # 旧确认号在版本变化后失效
        code3, _, raw3 = run_skill(
            "tf-register", ["--json", payload, "--apply", "--confirm", preview["confirmation_id"]],
            base=base,
        )
        assert code3 != 0
        assert "过期" in raw3 or "不一致" in raw3


def test_dep25_register_confirmation_binds_version_state(tmp_path):
    with running_board(_skill_board(), tmp_path) as (base, db):
        args = [
            "--bug", "--title", "确认单版本绑定", "--severity", "major",
            "--source", "manual", "--found-version", VERSION, "--evidence", "复现步骤",
        ]
        code, preview, raw = run_skill("tf-register", args, base=base)
        assert code == 0, raw[-2000:]
        # 预览后版本行被外部处置变化
        conn = sqlite3.connect(db)
        try:
            row = conn.execute(
                "SELECT data FROM row_records WHERE table_id='t-ver' AND id=?", (VERSION,)
            ).fetchone()
            data = json.loads(row[0])
            data["v-status"] = "dropped"
            data["v-node-5"] = "failed"
            conn.execute(
                "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id=?",
                (json.dumps(data, ensure_ascii=False), VERSION),
            )
            conn.commit()
        finally:
            conn.close()
        code2, _, raw2 = run_skill(
            "tf-register", [*args, "--apply", "--confirm", preview["confirmation_id"]],
            base=base,
        )
        assert code2 != 0
        assert "过期" in raw2 or "不一致" in raw2
        assert _bugs(db) == {}


def test_dep25_register_old_contract_and_append_boundaries(tmp_path):
    """R-BUG-011：旧契约缺本版发现/关闭字段兼容，追加已有 bug 不触发处置。"""
    # 旧契约缺本版发现字段：⑥failed 不触发，⑥done 保持 094 兼容
    with running_board(_skill_board(last_light="failed", with_found_field=False),
                       tmp_path / "old-failed") as (base, db):
        args = ["--bug", "--title", "旧契约红版", "--severity", "major",
                "--source", "manual", "--found-version", VERSION, "--evidence", "复现"]
        code, preview, raw = run_skill("tf-register", args, base=base)
        assert code == 0, raw[-2000:]
        assert preview["confirmation"][0]["version_effect"] is None
        code, _, raw2 = run_skill(
            "tf-register", [*args, "--apply", "--confirm", preview["confirmation_id"]], base=base,
        )
        assert code == 0, raw2[-2000:]
        ver = _row(db, "t-ver", VERSION)
        assert ver["v-status"] == "planned" and ver["v-node-5"] == "failed"
    with running_board(_skill_board(with_found_field=False, with_close=False),
                       tmp_path / "old-done") as (base, db):
        args = ["--bug", "--title", "缺关闭字段", "--severity", "major",
                "--source", "manual", "--found-version", VERSION, "--evidence", "复现"]
        code, preview, raw = run_skill("tf-register", args, base=base)
        assert code == 0, raw[-2000:]
        assert preview["confirmation"][0]["version_effect"] is not None
        code, _, raw2 = run_skill(
            "tf-register", [*args, "--apply", "--confirm", preview["confirmation_id"]], base=base,
        )
        assert code == 0, raw2[-3000:]
        ver = _row(db, "t-ver", VERSION)
        assert ver["v-status"] == "dropped" and ver["v-node-5"] == "failed"
    # 追加已有 bug 证据不触发版本处置
    with running_board(_skill_board(found=True), tmp_path / "append") as (base, db):
        payload = json.dumps({"items": [{
            "type": "bug", "existing_bug_id": "BUG-v0.8.3-01",
            "evidence": "补充证据",
        }]}, ensure_ascii=False)
        code, preview, raw = run_skill("tf-register", ["--json", payload], base=base)
        assert code == 0, raw[-2000:]
        assert preview["confirmation"][0].get("version_effect") is None
        code, _, raw2 = run_skill(
            "tf-register",
            ["--json", payload, "--apply", "--confirm", preview["confirmation_id"]], base=base,
        )
        assert code == 0, raw2[-3000:]
        assert _row(db, "t-ver", VERSION)["v-status"] == "planned"


def test_dep25_tf_release_drop_close_and_release_gates(tmp_path):
    """R-BUG-011：drop-for-bug 处置/幂等/关闭发布门禁及批量关闭整批拒绝。"""
    with running_board(_skill_board(last_light="todo", found=True),
                       tmp_path / "drop") as (base, db):
        code, rep, raw = run_skill(
            "tf-release",
            ["--version", VERSION, "--drop-for-bug", "--reason", "发现缺陷", "--apply"],
            base=base,
        )
        assert code == 0, raw[-3000:]
        ver = _row(db, "t-ver", VERSION)
        assert ver["v-node-5"] == "failed" and ver["v-status"] == "dropped"
        assert ver["v-close-reason"] and ver["v-closed-at"]
        code, rep, raw = run_skill(
            "tf-release",
            ["--version", VERSION, "--drop-for-bug", "--reason", "重复", "--apply"],
            base=base,
        )
        assert code == 0, raw[-3000:]
        assert rep["bug_found_effect"]["changed"] is False
        assert _row(db, "t-ver", VERSION)["v-closed-at"] == ver["v-closed-at"]

    # 本版发现非空且⑥done：普通 close/close-drafts 拒绝且整批不半关闭
    board = _skill_board(last_light="done", found=True)
    ver = next(t for t in board["projects"][0]["tables"] if t["id"] == "t-ver")
    ver["rows"].append({"id": "v0.8.2", "values": {
        "v-version": "v0.8.2", "v-status": "planned",
        **{f"v-node-{i}": "done" for i in range(6)},
        "v-indep": [], "v-dep": [], "v-runs": [], "v-bug": [],
        "v-close-reason": "", "v-closed-at": "",
    }})
    with running_board(board, tmp_path / "close") as (base, db):
        for args in (
            ["--version", VERSION, "--close", "--reason", "普通关闭", "--apply"],
            ["--close-drafts", "--reason", "批量关闭", "--apply"],
        ):
            code, _, raw = run_skill("tf-release", args, base=base)
            assert code != 0, raw[-2000:]
            assert "本版发现" in raw
        assert _row(db, "t-ver", VERSION)["v-status"] == "planned"
        assert _row(db, "t-ver", "v0.8.2")["v-status"] == "planned"
        # 发布预检/发布拒绝
        code, _, raw = run_skill("tf-release", ["--version", VERSION], base=base)
        assert code != 0 or "不可发布" in raw
        code, _, raw = run_skill("tf-release", ["--version", VERSION, "--apply"], base=base)
        assert code != 0, raw[-2000:]
        assert _row(db, "t-ver", VERSION)["v-status"] == "planned"


def test_dep25_tf_test_check_failed_registers_and_drops(tmp_path):
    """R-BUG-011：失败登记触发发现版本处置且发现非空时⑥不得 done。"""
    # 用失败 run 夹具触发 tf-test-check 失败 -> failed + bug确认 -> 登记后版本 dropped
    from test_skill_e2e_083 import _rejected_board  # 复用既有夹具

    with running_board(_rejected_board(tmp_path), tmp_path / "tc") as (base, db):
        code, first, raw = run_skill(
            "tf-test-check", ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--apply"],
            base=base,
        )
        assert code != 0, raw[-1500:]
        ver = _row(db, "t-ver", VERSION)
        assert ver["v-node-5"] == "failed"
        cid = first["bug_confirmation_id"]
        run_before = _table_rows(db, "t-run")
        code2, second, raw2 = run_skill(
            "tf-test-check",
            ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--apply", "--confirm", cid],
            base=base,
        )
        assert code2 != 0, raw2[-1500:]
        ver2 = _row(db, "t-ver", VERSION)
        assert ver2["v-node-5"] == "failed"
        assert ver2["v-status"] == "dropped"
        assert _table_rows(db, "t-run") == run_before  # 失败 run/历史不丢
        # 本版发现非空时，即使所有 run pass，tf-test-check 也拒绝写⑥done
        board = _rejected_board(tmp_path, run_result="pass")
        with running_board(board, tmp_path / "tc-pass") as (base2, db2):
            # 注入本版发现关系与 bug
            conn = sqlite3.connect(db2)
            try:
                bug_id = "BUG-v0.8.3-99"
                conn.execute(
                    "INSERT INTO row_records (table_id, id, data) VALUES ('t-bug', ?, ?)",
                    (bug_id, json.dumps({
                        "b-id": bug_id, "b-title": "已登记发现缺陷", "b-status": "open",
                        "b-severity": "major", "b-source": "manual", "b-found": [VERSION],
                        "b-evidence": "复现", "b-cases": [],
                    }, ensure_ascii=False)),
                )
                row = conn.execute(
                    "SELECT data FROM row_records WHERE table_id='t-ver' AND id=?", (VERSION,)
                ).fetchone()
                data = json.loads(row[0])
                data["v-found"] = [bug_id]
                if "v-found-count" in data:
                    data["v-found-count"] = 1
                conn.execute(
                    "UPDATE row_records SET data=? WHERE table_id='t-ver' AND id=?",
                    (json.dumps(data, ensure_ascii=False), VERSION),
                )
                conn.commit()
            finally:
                conn.close()
            code3, rep3, raw3 = run_skill(
                "tf-test-check",
                ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--apply"],
                base=base2,
            )
            assert code3 != 0, raw3[-2000:]
            assert "本版发现" in raw3
            assert _row(db2, "t-ver", VERSION)["v-node-5"] != "done"

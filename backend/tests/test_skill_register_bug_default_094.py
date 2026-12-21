"""094：tf-register bug默认发现版本与版本影响端到端。

覆盖规则：R-REL-010（106-AR 专项证据）。"""

from __future__ import annotations

import json
import sqlite3

from test_skill_e2e_083 import SPEC_ID, VERSION, run_skill, running_board, skill_board


def _field(fid, name, type_, options, order):
    return {"id": fid, "name": name, "type": type_, "options": options, "order": order, "visible": 1}


def _board(*, last_light: str = "done", status: str = "planned"):
    version = {"id": VERSION, "values": {
        "v-version": VERSION, "v-status": status,
        **{f"v-node-{i}": ("done" if i < 5 else last_light) for i in range(6)},
        "v-indep": [SPEC_ID], "v-dep": [], "v-runs": [], "v-bug": [],
        "v-test-version": f"{VERSION}test",
    }}
    data = skill_board(versions=[version])
    ver = next(t for t in data["projects"][0]["tables"] if t["id"] == "t-ver")
    ver["fields"] += [
        _field("v-close-reason", "关闭理由", "text", None, 16),
        _field("v-closed-at", "关闭时间", "datetime", None, 17),
    ]
    # 更老的已完成版本（failed），确保默认取版本号最大的 VERSION
    ver["rows"].append({"id": "v0.8.2", "values": {
        "v-version": "v0.8.2", "v-status": "planned",
        **{f"v-node-{i}": ("done" if i < 5 else "failed") for i in range(6)},
        "v-indep": [], "v-dep": [], "v-runs": [], "v-bug": [],
    }})
    # 更高但未完成的版本，不是候选
    ver["rows"].append({"id": "v0.8.4", "values": {
        "v-version": "v0.8.4", "v-status": "planned",
        **{f"v-node-{i}": "todo" for i in range(6)},
        "v-indep": [], "v-dep": [], "v-runs": [], "v-bug": [],
    }})
    return data


def _row(db, table_id: str, row_id: str) -> dict:
    conn = sqlite3.connect(db)
    try:
        raw = conn.execute(
            "SELECT data FROM row_records WHERE table_id=? AND id=?", (table_id, row_id)
        ).fetchone()
    finally:
        conn.close()
    return json.loads(raw[0]) if raw else {}


def _bugs(db) -> dict:
    conn = sqlite3.connect(db)
    try:
        rows = conn.execute(
            "SELECT id, data FROM row_records WHERE table_id='t-bug'"
        ).fetchall()
    finally:
        conn.close()
    return {rid: json.loads(data) for rid, data in rows}


def test_default_found_version_turns_last_light_red_and_drops_version(tmp_path) -> None:
    with running_board(_board(), tmp_path) as (base, db):
        args = ["--bug", "--title", "默认发现版本缺陷", "--severity", "major",
                "--source", "manual", "--evidence", "复现步骤"]
        code, preview, raw = run_skill("tf-register", args, base=base)
        assert code == 0, raw[-2000:]
        assert _bugs(db) == {}
        conf = preview["confirmation"][0]
        assert conf["found_version"] == VERSION
        assert conf["found_version_source"] == "default_latest_completed"
        assert conf["version_effect"] == {
            "version": VERSION, "test_accept": "failed", "release_status": "dropped",
        }
        assert _row(db, "t-ver", VERSION)["v-status"] == "planned"
        assert _row(db, "t-ver", VERSION)["v-node-5"] == "done"

        code, applied, raw2 = run_skill(
            "tf-register", [*args, "--apply", "--confirm", preview["confirmation_id"]],
            base=base,
        )
        assert code == 0, raw2[-3000:]
        bugs = _bugs(db)
        assert len(bugs) == 1
        bug_id, bug = next(iter(bugs.items()))
        assert bug["b-found"] == [VERSION]
        ver = _row(db, "t-ver", VERSION)
        assert ver["v-status"] == "dropped"
        assert ver["v-node-5"] == "failed"
        assert ver["v-close-reason"].startswith(f"发现缺陷 {bug_id}")
        assert ver["v-test-version"] == f"{VERSION}test"
        assert applied.get("version_effects")
        assert applied["version_effects"][0]["version"] == VERSION


def test_explicit_found_version_failed_last_light_still_disposes_version(tmp_path) -> None:
    """DEP-25-BR：⑥已 failed 时登记新 bug 仍转 dropped 并写关闭理由/时间。"""
    with running_board(_board(last_light="failed"), tmp_path) as (base, db):
        args = ["--bug", "--title", "已红版本缺陷", "--severity", "major",
                "--source", "manual", "--found-version", VERSION, "--evidence", "复现步骤"]
        code, preview, raw = run_skill("tf-register", args, base=base)
        assert code == 0, raw[-2000:]
        assert preview["confirmation"][0]["version_effect"] == {
            "version": VERSION, "test_accept": "failed", "release_status": "dropped",
        }
        code, applied, raw2 = run_skill(
            "tf-register", [*args, "--apply", "--confirm", preview["confirmation_id"]],
            base=base,
        )
        assert code == 0, raw2[-3000:]
        bugs = _bugs(db)
        assert len(bugs) == 1
        ver = _row(db, "t-ver", VERSION)
        assert ver["v-node-5"] == "failed" and ver["v-status"] == "dropped"
        assert ver["v-close-reason"] and ver["v-closed-at"]
        assert applied.get("version_effects")


def test_default_found_version_can_target_released_and_drops_it(tmp_path) -> None:
    with running_board(_board(status="released"), tmp_path) as (base, db):
        args = ["--bug", "--title", "已发布版本缺陷", "--severity", "major",
                "--source", "manual", "--evidence", "复现步骤"]
        code, preview, raw = run_skill("tf-register", args, base=base)
        assert code == 0, raw[-2000:]
        assert preview["confirmation"][0]["found_version"] == VERSION
        code, applied, raw2 = run_skill(
            "tf-register", [*args, "--apply", "--confirm", preview["confirmation_id"]],
            base=base,
        )
        assert code == 0, raw2[-3000:]
        ver = _row(db, "t-ver", VERSION)
        assert ver["v-status"] == "dropped" and ver["v-node-5"] == "failed"

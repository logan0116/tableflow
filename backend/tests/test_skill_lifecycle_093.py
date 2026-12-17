"""093：tf-lifecycle split 确认/原子回退与 unlink 技能 e2e。"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from test_skill_e2e_083 import (
    SPEC_ID, VERSION, run_skill, running_board, skill_board,
)

NEW_SPEC = "094-AR"


def _board():
    version = {"id": VERSION, "values": {
        "v-version": VERSION, "v-status": "planned",
        "v-node-0": "done", "v-node-1": "done", "v-node-2": "done",
        "v-node-3": "todo", "v-node-4": "todo", "v-node-5": "todo",
        "v-indep": [SPEC_ID], "v-dep": [], "v-runs": [], "v-bug": [],
        "v-test-version": f"{VERSION}test",
    }}
    data = skill_board(versions=[version], indep_accept="pending")
    indep = next(t for t in data["projects"][0]["tables"] if t["id"] == "t-indep")
    indep["fields"].append({
        "id": "i-split", "name": "拆分记录", "type": "text",
        "options": None, "order": 20, "visible": 1,
    })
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


def test_split_preview_requires_confirm_then_atomically_creates_and_rolls_back(tmp_path) -> None:
    with running_board(_board(), tmp_path) as (base, db):
        preview = run_skill(
            "tf-lifecycle",
            ["--version", VERSION, "--action", "split", "--spec", SPEC_ID,
             "--to", NEW_SPEC, "--clauses", "US2", "--clause", "拆分承接条款",
             "--dir", "specs/094-split"],
            base=base,
        )
        assert preview[0] == 0, preview[2][-2000:]
        cid = preview[1]["confirmation_id"]
        assert cid and preview[1]["confirmation"]["split"]["to"] == NEW_SPEC
        assert _row(db, "t-indep", NEW_SPEC) == {}, "预览不能写承接需求"
        assert "i-split" not in _row(db, "t-indep", SPEC_ID), "预览不能写拆分记录"
        assert _row(db, "t-ver", VERSION)["v-node-2"] == "done"

        # 未带确认号不能写
        no_confirm = run_skill(
            "tf-lifecycle",
            ["--version", VERSION, "--action", "split", "--spec", SPEC_ID,
             "--to", NEW_SPEC, "--clauses", "US2", "--clause", "拆分承接条款",
             "--dir", "specs/094-split", "--apply"],
            base=base,
        )
        assert no_confirm[0] != 0
        assert "确认" in no_confirm[2]
        assert _row(db, "t-indep", NEW_SPEC) == {}

        # 确认号不一致拒绝
        bad = run_skill(
            "tf-lifecycle",
            ["--version", VERSION, "--action", "split", "--spec", SPEC_ID,
             "--to", NEW_SPEC, "--clauses", "US2", "--clause", "拆分承接条款",
             "--dir", "specs/094-split", "--apply", "--confirm", "wrong"],
            base=base,
        )
        assert bad[0] != 0
        assert _row(db, "t-indep", NEW_SPEC) == {}

        applied = run_skill(
            "tf-lifecycle",
            ["--version", VERSION, "--action", "split", "--spec", SPEC_ID,
             "--to", NEW_SPEC, "--clauses", "US2", "--clause", "拆分承接条款",
             "--dir", "specs/094-split", "--apply", "--confirm", cid],
            base=base,
        )
        assert applied[0] == 0, applied[2][-2500:]
        target = _row(db, "t-indep", NEW_SPEC)
        assert target["i-clause"] == "拆分承接条款"
        assert target["i-accept"] == "pending"
        assert target["i-dir"] == "specs/094-split"
        assert "移交 US2 -> 094-AR" in _row(db, "t-indep", SPEC_ID)["i-split"]
        ver = _row(db, "t-ver", VERSION)
        assert ver["v-node-0"] == "done"
        for i in range(1, 6):
            assert ver[f"v-node-{i}"] == "todo"
        assert ver["v-indep"] == [SPEC_ID], "split 不改版本关联"
        assert ver["v-test-version"] == f"{VERSION}test"


def test_unlink_detaches_and_rolls_back_via_skill(tmp_path) -> None:
    with running_board(_board(), tmp_path) as (base, db):
        code, rep, raw = run_skill(
            "tf-lifecycle",
            ["--version", VERSION, "--action", "unlink", "--spec", SPEC_ID, "--apply"],
            base=base,
        )
        assert code == 0, raw[-2500:]
        ver = _row(db, "t-ver", VERSION)
        assert ver["v-indep"] == []
        assert ver["v-node-0"] == "done"
        for i in range(1, 6):
            assert ver[f"v-node-{i}"] == "todo"
        assert ver["v-test-version"] == f"{VERSION}test"
        assert _row(db, "t-indep", SPEC_ID)["i-accept"] == "pending"
        assert (rep.get("reset_stages") or [])

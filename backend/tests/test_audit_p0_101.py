"""101：复评P0并行批 R04/R05/R07 正式回归（先红后绿）。"""

from __future__ import annotations

import json
import sqlite3

import pytest

from test_skill_dev_status_shortcuts_089 import _clean_repo, _row, _set_dev_done
from test_skill_e2e_083 import VERSION, run_skill, running_board, skill_board
from test_skill_test_plan_087 import _case


def _register(base: str, items, confirmation=None):
    args = ["--json", json.dumps(items)]
    if confirmation:
        args += ["--apply", "--confirm", confirmation]
    return run_skill("tf-register", args, base=base)


def test_r04_preview_waiting_does_not_advance_second_light(tmp_path):
    data = skill_board(cases=[_case("C-01")])
    _set_dev_done(data, 1)
    with running_board(data, tmp_path) as (base, db):
        code, report, raw = run_skill(
            "tf-dev-plan",
            ["--version", VERSION,
             "--new-requirement", json.dumps(
                 {"id": "080-AR", "clause": "demo", "kind": "new_spec"}),
             "--to", "2"],
            base=base,
        )
        row = _row(db, "t-ver", VERSION)
        assert code == 0, raw[-2000:]
        assert report.get("mode") == "preview"
        assert report.get("awaiting_confirmation") is True or report.get("registration", {}).get("confirmation")
        assert row["v-node-1"] == "todo"
        assert not row["v-case-list"]
        assert not report.get("internal_calls")


def test_r04_new_requirement_rejects_bug_type(tmp_path):
    data = skill_board(cases=[_case("C-01")])
    _set_dev_done(data, 1)
    with running_board(data, tmp_path) as (base, db):
        code, report, raw = run_skill(
            "tf-dev-plan",
            ["--version", VERSION, "--new-requirement", json.dumps({
                "type": "bug", "title": "走错入口的bug", "severity": "major",
                "source": "manual", "found_version": VERSION, "evidence": "x",
            })],
            base=base,
        )
        assert code != 0, raw[-2000:]
        assert "需求" in raw and ("bug" in raw or "缺陷" in raw)
        conn = sqlite3.connect(db)
        try:
            assert conn.execute(
                "SELECT COUNT(*) FROM row_records WHERE table_id='t-bug'"
            ).fetchone()[0] == 0
        finally:
            conn.close()


def test_r05_changed_clause_invalidates_confirmation(tmp_path):
    def param(value):
        return [{"type": "requirement", "kind": "in_place",
                 "specs": ["042-AR"], "clause": value}]

    from test_skill_e2e_083 import SPEC_ID
    with running_board(skill_board(), tmp_path) as (base, db):
        a, preview, raw = _register(base, param("after"))
        b, other, raw2 = _register(base, param("intermediate"))
        assert a == b == 0, (raw, raw2)
        assert _register(base, param("intermediate"), other["confirmation_id"])[0] == 0
        assert _row(db, "t-indep", SPEC_ID)["i-clause"] == "intermediate"
        code, _, _ = _register(base, param("after"), preview["confirmation_id"])
        final = _row(db, "t-indep", SPEC_ID)["i-clause"]
        assert code != 0, "旧确认在目标行变化后必须失效"
        assert final == "intermediate"


def test_r05_same_bug_two_appends_preserve_both_or_neither(tmp_path):
    data = skill_board(
        bugs=[{"id": "BUG-1", "values": {
            "b-id": "BUG-1", "b-title": "demo", "b-status": "open",
            "b-source": "test", "b-evidence": "original",
            "b-found": [VERSION], "b-severity": "major",
        }}]
    )
    items = [
        {"type": "bug", "existing_bug_id": "BUG-1", "evidence": v}
        for v in ("extra-A", "extra-B")
    ]
    with running_board(data, tmp_path) as (base, db):
        code, preview, raw = _register(base, items)
        if code == 0:
            code, _ = _register(base, items, preview["confirmation_id"])
        final = _row(db, "t-bug", "BUG-1")["b-evidence"]
        assert (code != 0 and final == "original") or (
            code == 0 and all(v in final for v in ("original", "extra-A", "extra-B"))
        ), (code, final)


def test_r07_mixed_scope_protects_failed_bug(tmp_path):
    repo = _clean_repo(tmp_path)
    data = skill_board(
        version_bugs=["BUG-1"],
        bugs=[{"id": "BUG-1", "values": {
            "b-id": "BUG-1", "b-title": "demo", "b-status": "open",
            "b-unit": "fail", "b-rest": "pending", "b-evidence": "reproduction",
        }}],
    )
    _set_dev_done(data, 2)
    with running_board(data, tmp_path) as (base, db):
        code, report, raw = run_skill(
            "tf-dev-implement",
            ["--version", VERSION, "--repo-root", str(repo),
             "--apply", "--test-cmd", "true"],
            base=base,
        )
        row = _row(db, "t-bug", "BUG-1")
        assert code != 0, raw[-2000:]
        assert row["b-status"] == "open"
        assert row["b-unit"] == "fail"
        assert row["b-rest"] == "pending"


def test_r07_mixed_scope_missing_bug_evidence_blocks_plan(tmp_path):
    from test_skill_e2e_083 import SPEC_ID
    from test_skill_dev_status_shortcuts_089 import _clean_repo

    repo = _clean_repo(tmp_path)
    data = skill_board(
        version_bugs=["BUG-1"],
        bugs=[{"id": "BUG-1", "values": {
            "b-id": "BUG-1", "b-title": "缺证据缺陷", "b-status": "open",
            "b-source": "manual", "b-evidence": "",
        }}],
    )
    with running_board(data, tmp_path) as (base, db):
        code, report, raw = run_skill(
            "tf-dev-plan",
            ["--version", VERSION, "--repo-root", str(repo), "--apply"],
            base=base,
        )
        assert code != 0, raw[-2000:]
        assert "缺陷" in raw and ("证据" in raw or "缺证据" in raw)
        assert _row(db, "t-ver", VERSION)["v-node-0"] == "todo"

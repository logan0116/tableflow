"""082：tf-register 统一登记端到端。

覆盖：需求登记不挂版本、bug必填字段/来源、确认单与确认号、批量一次确认、
已有bug追加证据保留首次发现版本。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from test_skill_e2e_083 import PROJECT, REPO_ROOT, VERSION, run_skill, running_board, skill_board

sys.path.insert(0, str(REPO_ROOT / "skills" / "tf-register" / "scripts"))
import tf_register  # noqa: E402


def _run(base: str, *args: str):
    return run_skill("tf-register", list(args), base=base)


def _rows(db: Path, table_id: str) -> dict[str, dict]:
    import sqlite3

    conn = sqlite3.connect(db)
    try:
        rows = conn.execute(
            "SELECT id, data FROM row_records WHERE table_id = ?", (table_id,)
        ).fetchall()
    finally:
        conn.close()
    return {row_id: json.loads(data) for row_id, data in rows}


def _preview_apply(base: str, *args: str):
    code, preview, raw = _run(base, *args)
    assert code == 0, raw
    assert preview["mode"] == "preview"
    assert "confirmation_id" in preview
    assert not preview["writes"]
    code, applied, raw2 = _run(
        base, *args, "--apply", "--confirm", preview["confirmation_id"]
    )
    assert code == 0, raw2
    assert applied["mode"] == "apply"
    return preview, applied


def test_requirement_registration_is_versionless(tmp_path) -> None:
    data = skill_board(indep_accept="accepted")
    dep_table = next(t for t in data["projects"][0]["tables"] if t["id"] == "t-dep")
    dep_table["fields"].extend([
        {"id": "d-impact", "name": "影响面", "type": "text", "options": None, "order": 7, "visible": 1},
        {"id": "d-affected", "name": "受影响条款", "type": "text", "options": None, "order": 8, "visible": 1},
    ])
    with running_board(data, tmp_path) as (base, db):
        before_ver = _rows(db, "t-ver")[VERSION]
        preview, applied = _preview_apply(
            base, "--clause", "新增能力", "--id", "099-AR", "--dir", "specs/099-demo/"
        )
        assert preview["confirmation"][0]["classification"] == "new_spec"
        indep = _rows(db, "t-indep")
        assert indep["099-AR"]["i-clause"] == "新增能力"
        assert indep["099-AR"]["i-accept"] == "pending"
        after_ver = _rows(db, "t-ver")[VERSION]
        assert after_ver["v-indep"] == before_ver["v-indep"]

        preview, _ = _preview_apply(
            base, "--clause", "改进旧能力", "--spec", "042-AR", "--id", "DEP-01-BR",
            "--impact", "影响旧接口", "--affected", "042-US1-AS1",
        )
        assert preview["confirmation"][0]["classification"] == "change"
        deps = _rows(db, "t-dep")
        assert deps["DEP-01-BR"]["d-regress"] == "todo"
        assert deps["DEP-01-BR"]["d-specs"] == ["042-AR"]
        assert _rows(db, "t-ver")[VERSION]["v-dep"] == []


def test_bug_registration_requires_fields_source_and_confirmation(tmp_path) -> None:
    with running_board(skill_board(), tmp_path) as (base, db):
        # 未带确认号不写
        code, preview, raw = _run(
            base, "--bug", "--title", "按钮无响应", "--severity", "major",
            "--source", "manual", "--found-version", VERSION, "--evidence", "点击后无反应",
        )
        assert code == 0, raw
        assert _rows(db, "t-bug") == {}
        token = preview["confirmation_id"]
        code, failed, raw = _run(
            base, "--bug", "--title", "按钮无响应", "--severity", "major",
            "--source", "manual", "--found-version", VERSION, "--evidence", "点击后无反应",
            "--apply", "--confirm", "wrong-token",
        )
        assert code != 0, raw
        assert _rows(db, "t-bug") == {}

        preview, applied = _preview_apply(
            base, "--bug", "--title", "按钮无响应", "--severity", "major",
            "--source", "manual", "--found-version", VERSION, "--evidence", "点击后无反应",
        )
        bugs = _rows(db, "t-bug")
        (bug_id, bug), = bugs.items()
        assert bug_id == f"BUG-{VERSION}-01"
        assert bug["b-status"] == "open"
        assert bug["b-source"] == "manual"
        assert bug["b-found"] == [VERSION]
        assert bug["b-evidence"] == "点击后无反应"

        # 缺证据/来源不受支持：拒绝
        code, _rep, raw = _run(
            base, "--bug", "--title", "缺证据", "--severity", "major",
            "--source", "manual", "--found-version", VERSION,
        )
        assert code != 0, raw
        assert _rows(db, "t-bug") == bugs

        # 追加已有bug：不新建、不改首次发现版本
        _preview_apply(
            base, "--bug", "--existing-bug-id", bug_id,
            "--evidence", "补充：仅在窄屏出现",
        )
        after = _rows(db, "t-bug")
        assert len(after) == 1
        assert after[bug_id]["b-found"] == [VERSION]
        assert "点击后无反应" in after[bug_id]["b-evidence"]
        assert "补充：仅在窄屏出现" in after[bug_id]["b-evidence"]


def test_batch_confirmation_and_source_test(tmp_path) -> None:
    with running_board(skill_board(indep_accept="accepted"), tmp_path) as (base, db):
        payload = tmp_path / "batch.json"
        payload.write_text(json.dumps({"items": [
            {"type": "requirement", "clause": "新点子", "id": "099-AR"},
            {"type": "bug", "title": "测试发现问题", "severity": "minor",
             "source": "test", "found_version": VERSION, "evidence": "断言失败"},
        ]}, ensure_ascii=False), encoding="utf-8")
        code, preview, raw = _run(base, "--payload", str(payload))
        assert code == 0, raw
        assert len(preview["confirmation"]) == 2
        assert _rows(db, "t-indep").get("099-AR") is None
        assert _rows(db, "t-bug") == {}
        code, applied, raw = _run(
            base, "--payload", str(payload),
            "--apply", "--confirm", preview["confirmation_id"],
        )
        assert code == 0, raw
        assert "099-AR" in _rows(db, "t-indep")
        bug = next(iter(_rows(db, "t-bug").values()))
        assert bug["b-source"] == "test"


def test_user_edit_changes_confirmation_id(tmp_path) -> None:
    with running_board(skill_board(), tmp_path) as (base, db):
        first = [
            "--bug", "--title", "旧标题", "--severity", "major",
            "--source", "manual", "--found-version", VERSION, "--evidence", "证据一",
        ]
        code, preview, raw = _run(base, *first)
        assert code == 0, raw
        old_id = preview["confirmation_id"]
        second = [
            "--bug", "--title", "旧标题（用户已改）", "--severity", "minor",
            "--source", "manual", "--found-version", VERSION, "--evidence", "证据二",
        ]
        code, preview, raw = _run(base, *second)
        assert code == 0, raw
        new_id = preview["confirmation_id"]
        assert old_id != new_id
        code, _rep, raw = _run(base, *second, "--apply", "--confirm", old_id)
        assert code != 0, raw
        assert _rows(db, "t-bug") == {}
        code, _rep, raw = _run(base, *second, "--apply", "--confirm", new_id)
        assert code == 0, raw
        assert next(iter(_rows(db, "t-bug").values()))["b-title"] == "旧标题（用户已改）"


def test_requirement_rejects_version_and_missing_source(tmp_path) -> None:
    with running_board(skill_board(indep_accept="accepted"), tmp_path) as (base, _db):
        payload = tmp_path / "bad.json"
        payload.write_text(json.dumps([
            {"type": "requirement", "clause": "带版本", "id": "099-AR", "version": VERSION},
            {"type": "bug", "title": "来源非法", "severity": "major",
             "source": "review", "found_version": VERSION, "evidence": "x"},
        ], ensure_ascii=False), encoding="utf-8")
        code, report, raw = _run(base, "--payload", str(payload))
        assert code != 0, raw
        assert report is not None and report["result"] != "success"
        assert "P7" in raw and "P9" in raw


def test_migration_source_mapping() -> None:
    assert tf_register._text({"x": "  a  "}, "x") == "a"
    sys.path.insert(0, str(REPO_ROOT / "backend" / "scripts"))
    import migrate_bug_fields_082 as migration

    assert migration.mapped_source("BUG-104", "ms_case", "旧问题") == "test"
    assert migration.mapped_source("BUG-v1.12.0-01", "review", "[v1.12.0] 执行结果未通过 · 1 项") == "test"
    assert migration.mapped_source("BUG-02", "review", "代码评审问题") == "manual"
    assert migration.mapped_source("BUG-94", "prod", "线上问题") == "manual"
    assert migration.mapped_source("BUG-03", "manual", "人工登记") is None
    assert migration.mapped_source("BUG-04", "test", "测试登记") is None

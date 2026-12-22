"""086：tf-register bug登记内部调用 tf-bug-link-case（1.20.7）。"""

from __future__ import annotations

import json
import sqlite3

from test_skill_e2e_083 import run_skill, running_board
from test_skill_tf_case_085 import _board_data, _case_payload, _values


def _bug_values(db, bug_id):
    return _values(db, "tf-bug", bug_id)


def _case_count(db) -> int:
    conn = sqlite3.connect(db)
    try:
        return conn.execute("SELECT COUNT(*) FROM row_records WHERE table_id='tf-case'").fetchone()[0]
    finally:
        conn.close()


def _preview_apply(base: str, *args: str):
    code, preview, raw = run_skill("tf-register", list(args), base=base)
    assert code == 0, raw
    assert preview["mode"] == "preview"
    assert "confirmation_id" in preview
    assert not preview["writes"]
    code, applied, raw2 = run_skill(
        "tf-register", [*args, "--apply", "--confirm", preview["confirmation_id"]], base=base
    )
    assert code == 0, raw2
    return preview, applied


def _seed_case(base: str) -> str:
    code, report, raw = run_skill("tf-create-case", _case_payload([
        {"name": "可复用的规格场景用例", "source": "indep", "source_id": "085-REQ",
         "steps": "执行操作", "expect": "用例写入用例库后回读来源为085-REQ且缺陷关联用例与版本表不变"},
    ]), base=base)
    assert code == 0, raw
    return "085-REQ-C01"


def test_register_bug_internal_links_existing_case_and_hides_cases(tmp_path) -> None:
    with running_board(_board_data(), tmp_path) as (base, db):
        case_id = _seed_case(base)
        preview, applied = _preview_apply(
            base, "--bug", "--title", "测试发现的问题", "--severity", "major",
            "--source", "test", "--found-version", "v1.20.7", "--evidence", "断言失败",
            "--case", case_id,
        )
        # 确认单不展示用例
        assert "cases" not in preview["confirmation"][0]
        assert "cases" not in json.dumps(preview["confirmation"], ensure_ascii=False)
        assert "internal_calls" in applied and applied["internal_calls"][0]["skill"] == "tf-bug-link-case"
        bug = _bug_values(db, "BUG-v1.20.7-01")
        assert bug["来源"] == "test"
        assert bug["关联用例"] == [case_id]
        # test来源只复用已有用例：不创建新case、不改case来源、不写版本关系
        assert _case_count(db) == 1
        case = _values(db, "tf-case", case_id)
        assert case["来源独立需求"] == ["085-REQ"]
        assert case.get("来源bug") in (None, [])
        # 重复登记+重复关联：用例关联幂等
        preview2, applied2 = _preview_apply(
            base, "--bug", "--title", "测试发现的问题", "--severity", "major",
            "--source", "test", "--found-version", "v1.20.7", "--evidence", "断言失败",
            "--case", case_id,
        )
        assert "cases" not in preview2["confirmation"][0]
        assert _bug_values(db, "BUG-v1.20.7-01")["关联用例"] == [case_id]


def test_register_manual_bug_existing_case_and_no_case_creation(tmp_path) -> None:
    with running_board(_board_data(), tmp_path) as (base, db):
        case_id = _seed_case(base)
        preview, applied = _preview_apply(
            base, "--bug", "--title", "用户手工bug", "--severity", "major",
            "--source", "manual", "--found-version", "v1.20.6", "--evidence", "复现步骤",
            "--case", case_id,
        )
        assert "cases" not in preview["confirmation"][0]
        bug = _bug_values(db, "BUG-v1.20.6-01")
        assert bug["来源"] == "manual"
        assert bug["关联用例"] == [case_id]
        assert _case_count(db) == 1  # 只复用已有用例，不创建新case
        assert applied["internal_calls"][0]["cases"] == [case_id]


def test_register_bug_without_cases_does_not_create_case(tmp_path) -> None:
    with running_board(_board_data(), tmp_path) as (base, db):
        _preview_apply(
            base, "--bug", "--title", "无关联用例bug", "--severity", "minor",
            "--source", "test", "--found-version", "v1.20.6", "--evidence", "失败",
        )
        bug = _bug_values(db, "BUG-v1.20.6-01")
        assert bug["来源"] == "test"
        assert not bug.get("关联用例")
        assert _case_count(db) == 0


def test_append_existing_bug_cases_via_internal_link(tmp_path) -> None:
    with running_board(_board_data(), tmp_path) as (base, db):
        case_id = _seed_case(base)
        _preview_apply(
            base, "--bug", "--title", "待补充bug", "--severity", "major",
            "--source", "manual", "--found-version", "v1.20.6", "--evidence", "初始证据",
        )
        bug_id = "BUG-v1.20.6-01"
        auto_case = f"{bug_id}-C01"
        bug = _bug_values(db, bug_id)
        assert bug["关联用例"] == [auto_case], "manual bug无已有cases时应自动创建并关联验证用例"
        assert _values(db, "tf-case", auto_case)["来源bug"] == [bug_id]
        assert _case_count(db) == 2
        preview, applied = _preview_apply(
            base, "--bug", "--existing-bug-id", bug_id,
            "--evidence", "补充证据", "--case", case_id,
        )
        assert "cases" not in preview["confirmation"][0]
        bug = _bug_values(db, bug_id)
        assert bug["关联用例"] == [auto_case, case_id]
        assert "补充证据" in bug["证据"]
        assert applied["internal_calls"][0]["bug"] == bug_id


def test_register_bug_rejects_missing_case_before_write(tmp_path) -> None:
    with running_board(_board_data(), tmp_path) as (base, db):
        code, preview, raw = run_skill("tf-register", [
            "--bug", "--title", "引用不存在用例", "--severity", "major",
            "--source", "test", "--found-version", "v1.20.6", "--evidence", "x",
            "--case", "NOT-EXIST-CASE",
        ], base=base)
        assert code != 0, raw
        assert _bug_values(db, "BUG-v1.20.6-01") == {}
        assert _case_count(db) == 0


def test_register_bug_does_not_write_version_and_test_stage_allowed(tmp_path) -> None:
    with running_board(_board_data(), tmp_path) as (base, db):
        case_id = _seed_case(base)

        def snapshot():
            conn = sqlite3.connect(db)
            try:
                run_count = conn.execute(
                    "SELECT COUNT(*) FROM row_records WHERE table_id='tf-run'"
                ).fetchone()[0]
                raw = conn.execute(
                    "SELECT data FROM row_records WHERE table_id='tf-ver' AND id='v1.20.7'"
                ).fetchone()[0]
            finally:
                conn.close()
            data = json.loads(raw)
            # 本版发现由引擎按发现版本自动维护；这里校验阶段/范围关系/run不被登记改写
            fields = {
                "tf-v-node-1": data.get("tf-v-node-1"), "tf-v-node-2": data.get("tf-v-node-2"),
                "tf-v-node-3": data.get("tf-v-node-3"), "tf-v-node-4": data.get("tf-v-node-4"),
                "tf-v-node-5": data.get("tf-v-node-5"), "tf-v-node-6": data.get("tf-v-node-6"),
                "tf-v-indep": data.get("tf-v-indep"), "tf-v-dep": data.get("tf-v-dep"),
                "tf-v-bug": data.get("tf-v-bug"), "tf-v-runs": data.get("tf-v-runs"),
            }
            return run_count, fields

        run_before, ver_before = snapshot()
        # v1.20.7 的发现版本第四灯已绿；test bug 在测试阶段仍可登记并关联已有用例
        _preview_apply(
            base, "--bug", "--title", "测试阶段bug", "--severity", "major",
            "--source", "test", "--found-version", "v1.20.7", "--evidence", "失败",
            "--case", case_id,
        )
        run_after, ver_after = snapshot()
        assert run_after == run_before == 0
        assert ver_after == ver_before
        bug = _bug_values(db, "BUG-v1.20.7-01")
        assert bug["发现版本号"] == ["v1.20.7"]
        assert bug["关联用例"] == [case_id]


def test_register_manual_bug_without_cases_creates_validation_case(tmp_path) -> None:
    with running_board(_board_data(), tmp_path) as (base, db):
        preview, applied = _preview_apply(
            base, "--bug", "--title", "手工发现的问题", "--severity", "major",
            "--source", "manual", "--found-version", "v1.20.6", "--evidence", "点击无响应",
        )
        assert "cases" not in preview["confirmation"][0]
        bug_id = "BUG-v1.20.6-01"
        case_id = f"{bug_id}-C01"
        bug = _bug_values(db, bug_id)
        assert bug["关联用例"] == [case_id]
        case = _values(db, "tf-case", case_id)
        assert case["来源bug"] == [bug_id]
        assert case["优先级"] == "P1"
        skills = [call["skill"] for call in applied["internal_calls"]]
        assert skills == ["tf-create-case", "tf-bug-link-case"]

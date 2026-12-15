"""v1.6.3 BUG-97：字段默认值机制（模板、写服务、seed）与配置期校验。"""

from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tableflow.app import app
from tableflow.seed import write_seed

ROOT = Path(__file__).resolve().parents[2]
HEADERS = {"X-Agent-Id": "agent-test", "X-Origin": "human-request"}
STAGE_KEYS = (
    "t-v-stage-plan",
    "t-v-stage-test-design",
    "t-v-stage-dev",
    "t-v-stage-dev-accept",
    "t-v-stage-test",
    "t-v-stage-test-accept",
)


def _template_tables() -> list[dict]:
    spec = importlib.util.spec_from_file_location(
        "template_board5_defaults_v163", ROOT / "data/template_board5.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    tables = []
    for table in module.build_tables("t", "t"):
        tables.append(
            {
                "id": table["id"],
                "name": table["name"],
                "order": table["order"],
                "kind": table.get("kind", "board"),
                "fields": [
                    {
                        "id": fid,
                        "name": name,
                        "type": ftype,
                        "options": options,
                        "order": i + 1,
                        "visible": 1,
                    }
                    for i, (fid, name, ftype, options) in enumerate(table["fields"])
                ],
                "rows": [],
            }
        )
    return tables


def _project_tables() -> list[dict]:
    tables = _template_tables()
    by_id = {table["id"]: table for table in tables}
    by_id["t-ver"]["rows"] = [
        {
            "id": "v1.6.3",
            "values": {
                "t-v-ver": "v1.6.3",
                "t-v-status": "planned",
                **{key: "todo" for key in STAGE_KEYS},
            },
        }
    ]
    by_id["t-case"]["rows"] = [
        {"id": "T-1", "values": {"t-c-id": "T-1", "t-c-name": "用例一"}},
        {"id": "T-2", "values": {"t-c-id": "T-2", "t-c-name": "用例二"}},
    ]
    return tables


@pytest.fixture()
def env(tmp_path: Path, monkeypatch):
    db = tmp_path / "defaults.db"
    write_seed(
        db,
        {"projects": [{"id": "pdefaults", "name": "默认值测试", "tables": _project_tables()}]},
    )
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as client:
        yield client, db


def _post_run(client, case: str = "T-1", *, waiver: str | None = None, include_waiver: bool = False):
    row_id = f"v1.6.3--{case}"
    values = {
        "t-r-id": row_id,
        "t-r-case_no": case,
        "t-r-case": [case],
        "t-r-state": "todo",
    }
    if include_waiver:
        values["t-r-waived"] = waiver
    return client.post(
        f"/api/agent/tables/t-run/rows/{row_id}",
        json={"values": values},
        headers=HEADERS,
    )


def _read_run(client, row_id: str) -> dict:
    return client.get(f"/api/tables/t-run/rows/{row_id}").json()["row"]["values"]


def _changes(db: Path, table_id: str, row_id: str, field_name: str) -> list[tuple]:
    conn = sqlite3.connect(db)
    try:
        return conn.execute(
            "SELECT field_name, old_value, new_value, change_kind FROM business_changes"
            " WHERE table_id = ? AND row_id = ? AND field_name = ?",
            (table_id, row_id, field_name),
        ).fetchall()
    finally:
        conn.close()


def test_template_create_run_gets_waiver_default(env) -> None:
    client, db = env
    resp = _post_run(client)
    assert resp.status_code == 200, resp.text
    values = _read_run(client, "v1.6.3--T-1")
    assert values["t-r-waived"] == "none"
    assert _changes(db, "t-run", "v1.6.3--T-1", "放行标记") == [
        ("放行标记", None, '"none"', "create")
    ]


def test_explicit_empty_waiver_is_not_defaulted(env) -> None:
    client, _db = env
    resp = _post_run(client, "T-2", waiver="", include_waiver=True)
    assert resp.status_code == 400
    assert "放行标记" in resp.json().get("error", "")
    assert client.get("/api/tables/t-run/rows/v1.6.3--T-2").status_code == 404


def test_update_legacy_row_heals_missing_default(env) -> None:
    client, db = env
    row_id = "v1.6.3--T-2"
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "INSERT INTO row_records (id, table_id, data) VALUES (?, ?, ?)",
            (
                row_id,
                "t-run",
                json.dumps(
                    {
                        "t-r-id": row_id,
                        "t-r-case_no": "T-2",
                        "t-r-case": ["T-2"],
                        "t-r-state": "todo",
                    },
                    ensure_ascii=False,
                ),
            ),
        )
        conn.commit()
    finally:
        conn.close()

    resp = client.patch(
        f"/api/agent/tables/t-run/rows/{row_id}",
        json={"values": {"t-r-note": "补默认值前的存量行"}},
        headers=HEADERS,
    )
    assert resp.status_code == 200, resp.text
    values = _read_run(client, row_id)
    assert values["t-r-waived"] == "none"
    assert values["t-r-note"] == "补默认值前的存量行"
    assert any(
        row[:2] == ("放行标记", None)
        for row in _changes(db, "t-run", row_id, "放行标记")
    )


def test_seed_applies_default_only_when_key_missing(tmp_path: Path) -> None:
    tables = _template_tables()
    run = next(table for table in tables if table["id"] == "t-run")
    run["rows"] = [
        {
            "id": "v1.6.3--T-1",
            "values": {
                "t-r-id": "v1.6.3--T-1",
                "t-r-case_no": "T-1",
                "t-r-case": ["T-1"],
                "t-r-state": "todo",
            },
        },
        {
            "id": "v1.6.3--T-2",
            "values": {
                "t-r-id": "v1.6.3--T-2",
                "t-r-case_no": "T-2",
                "t-r-case": ["T-2"],
                "t-r-state": "todo",
                "t-r-waived": "",
            },
        },
    ]
    db = tmp_path / "seed-defaults.db"
    write_seed(db, {"projects": [{"id": "pseed", "name": "seed", "tables": tables}]})
    conn = sqlite3.connect(db)
    try:
        first = json.loads(
            conn.execute(
                "SELECT data FROM row_records WHERE table_id = 't-run' AND id = 'v1.6.3--T-1'"
            ).fetchone()[0]
        )
        second = json.loads(
            conn.execute(
                "SELECT data FROM row_records WHERE table_id = 't-run' AND id = 'v1.6.3--T-2'"
            ).fetchone()[0]
        )
    finally:
        conn.close()
    assert first["t-r-waived"] == "none"
    assert second["t-r-waived"] == ""


def test_config_validation_rejects_bad_defaults(env) -> None:
    client, _db = env
    cases = [
        (
            "t-run",
            {
                "id": "t-x-enum",
                "name": "枚举默认",
                "type": "enum",
                "options": {
                    "items": [{"value": "a", "label": "A", "tone": "neutral"}],
                    "default": "b",
                },
            },
        ),
        (
            "t-run",
            {
                "id": "t-x-number",
                "name": "数字默认",
                "type": "number",
                "options": {
                    "decimals": 0,
                    "constraints": {"min": 0, "max": 10},
                    "default": 99,
                },
            },
        ),
        (
            "t-run",
            {
                "id": "t-x-datetime",
                "name": "时间默认",
                "type": "datetime",
                "options": {"with_time": False, "default": "不是时间"},
            },
        ),
        (
            "t-ver",
            {
                "id": "t-x-relation",
                "name": "关系默认",
                "type": "relation",
                "options": {"table_id": "t-case", "default": ["T-1"]},
            },
        ),
    ]
    for table_id, body in cases:
        resp = client.post(
            f"/api/agent/tables/{table_id}/fields", json=body, headers=HEADERS
        )
        assert resp.status_code == 400, (body["id"], resp.text)
        assert "default" in resp.json().get("error", "")


def test_computed_and_run_result_reject_default(env) -> None:
    client, _db = env
    ver = client.get("/api/tables/t-ver/table").json()
    computed = next(f for f in ver["fields"] if f["name"] == "六节点是否全部完成")
    resp = client.patch(
        f"/api/agent/fields/{computed['id']}",
        json={"options": {**computed["options"], "default": True}},
        headers=HEADERS,
    )
    assert resp.status_code == 400, resp.text
    assert "default" in resp.json().get("error", "")

    run = client.get("/api/tables/t-run/table").json()
    result = next(f for f in run["fields"] if f["name"] == "执行结果")
    resp = client.patch(
        f"/api/agent/fields/{result['id']}",
        json={"options": {**result["options"], "default": "pass"}},
        headers=HEADERS,
    )
    assert resp.status_code == 400, resp.text
    assert "default" in resp.json().get("error", "")


def test_valid_text_default_is_applied(env) -> None:
    client, _db = env
    resp = client.post(
        "/api/agent/tables/t-run/fields",
        json={
            "id": "t-r-text-default",
            "name": "文本默认",
            "type": "text",
            "options": {"default": "hello"},
        },
        headers=HEADERS,
    )
    assert resp.status_code == 200, resp.text
    resp = _post_run(client)
    assert resp.status_code == 200, resp.text
    values = _read_run(client, "v1.6.3--T-1")
    assert values["t-r-text-default"] == "hello"


def test_check_board_default_warning_is_report_only() -> None:
    import sys

    spec = importlib.util.spec_from_file_location(
        "check_board_defaults_v163", ROOT / "backend/scripts/check_board.py"
    )
    gate = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = gate
    spec.loader.exec_module(gate)
    contract = gate.load_contract(ROOT / "specs/019-test-contract/board@5.yaml")
    tables = gate.template_tables()
    assert gate.check_field_defaults("template", tables, contract) == []
    assert gate.check_tables("template", tables, contract) == []

    run = next(table for table in tables if table["id"].endswith("-run"))
    waived = next(field for field in run["fields"] if field["name"] == "放行标记")
    waived["options"].pop("default")
    warnings = gate.check_field_defaults("template", tables, contract)
    assert any("放行标记" in item and "default" in item for item in warnings)
    assert gate.check_tables("template", tables, contract) == []

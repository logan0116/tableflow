"""DEP-26-BR：四类进度口径、有效 na、测试未开始、跨版本首次快照与旧契约兼容。"""

from __future__ import annotations

import copy
import json

import pytest
from fastapi.testclient import TestClient

from tableflow import calculation
from tableflow.app import app
from tableflow.seed import write_seed
from test_dual_state_117_118 import ADMIN, PROJECT, _dual_seed


def _h(key: str) -> dict[str, str]:
    return {"X-API-Key": key, "X-Origin": "agent"}


def _ten_indep_seed(*, passed: int = 8, failed: int = 2, test_status: str | None = None):
    seed = _dual_seed()
    fids = seed.pop("field_ids")
    tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
    vf, rf = fids["t-ver"], fids["t-indep"]
    ver = tables["t-ver"]["rows"][0]["values"]
    ver[vf["独立需求管理"]] = []
    ver[vf["依赖需求管理"]] = []
    ver[vf["关联的已知bug"]] = []
    ver[vf["本版发现"]] = []
    ver[vf["本版发现数"]] = 0
    ver[vf["测试验收"]] = "failed"
    ver[vf["alive"]] = False
    if "测试用例" in vf:
        ver[vf["测试用例"]] = []
    for name in ("测试", "测试验收"):
        ver[vf[name]] = "todo"
    template = copy.deepcopy(tables["t-indep"]["rows"][0]["values"])
    tables["t-indep"]["rows"] = []
    tables["t-dep"]["rows"] = []
    tables["t-bug"]["rows"] = []
    if "t-run" in tables:
        tables["t-run"]["rows"] = []
    for i in range(1, passed + failed + 1):
        rid = f"REQ-{i:02d}"
        values = copy.deepcopy(template)
        values[rf["编号"]] = rid
        values[rf["条款"]] = f"条款 {rid}"
        values[rf["规格目录"]] = "specs/dep26"
        # BUG-v1.23.39-01：需求完成按开发状态 done 判定；历史测试状态仅作只读历史保留
        values[rf["开发状态"]] = "done" if i <= passed else "pending"
        if test_status is not None:
            values[rf["测试状态"]] = test_status
        else:
            values[rf["测试状态"]] = "passed" if i <= passed else "failed"
        tables["t-indep"]["rows"].append({"id": rid, "values": values})
        ver[vf["独立需求管理"]].append(rid)
    return seed, fids


@pytest.fixture()
def make_env(tmp_path, monkeypatch):
    opened: list[TestClient] = []

    def make(seed_factory=None):
        seed, fids = seed_factory() if seed_factory else _ten_indep_seed()
        db = tmp_path / f"dep26-{len(opened)}.db"
        write_seed(db, seed)
        monkeypatch.setenv("TABLEFLOW_DB", str(db))
        monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
        monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
        client = TestClient(app)
        client.__enter__()
        opened.append(client)
        resp = client.post(
            f"/api/admin/projects/{PROJECT}/identity/init",
            json={}, headers={"X-Admin-Token": ADMIN},
        )
        assert resp.status_code == 200, resp.text
        keys = {item["role"]: item["api_key"] for item in resp.json()["keys"]}
        return client, db, keys, fids

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def _row(client, table_id, row_id):
    return client.get(f"/api/tables/{table_id}/rows/{row_id}").json()["row"]["values"]


def _progress(client, version="v1.0.0"):
    resp = client.get(f"/api/projects/{PROJECT}/versions/{version}/progress")
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def _create_target(client, key, version="v1.1.0"):
    resp = client.post(
        f"/api/agent/projects/{PROJECT}/versions", json={"version": version}, headers=_h(key)
    )
    assert resp.status_code == 200, resp.text


def _remount(client, key, obj, source="v1.0.0", target="v1.1.0"):
    return client.post(
        f"/api/agent/projects/{PROJECT}/versions/{target}/remount",
        json={"object_id": obj, "reason": "DEP-26 重挂测试", "source_version": source},
        headers=_h(key),
    )


def test_dep26_four_rates_separated_and_original_plan_constant_across_remount(make_env):
    client, db, keys, fids = make_env()
    dev = keys["dev"]
    vf, rf = fids["t-ver"], fids["t-indep"]
    src_row = _row(client, "t-ver", "v1.0.0")
    assert src_row[vf["独立需求已完成/总数"]] == "8/10"
    data = _progress(client)
    assert data["mode"] == "board8"
    assert data["total"] == 10 and data["planned_total"] == 10
    assert data["dev_done_count"] == 8
    assert data["test_passed_count"] == 8
    assert data["original_plan_completed_count"] == 8
    assert data["dev_completion_rate"] == "8/10"
    assert data["test_pass_rate"] == "8/10"
    assert data["original_plan_completion_rate"] == "8/10"
    assert data["effective_scope_completion_rate"] == "8/10"
    assert data["rates"] == {
        "dev_completion": "8/10",
        "test_pass": "8/10",
        "original_plan_completion": "8/10",
        "effective_scope_completion": "8/10",
    }
    assert data["counts"]["test_passed"] == 8 and data["counts"]["valid_na"] == 0
    # 只重挂 1 项：原计划分母与完成率不变；有效范围单独变为 8/9
    _create_target(client, dev)
    r = _remount(client, dev, "REQ-09")
    assert r.status_code == 200, r.text
    src = _row(client, "t-ver", "v1.0.0")
    tgt = _row(client, "t-ver", "v1.1.0")
    assert len(src[vf["独立需求管理"]]) == 10
    assert src[vf["独立需求已完成/总数"]] == "8/10"
    assert len(tgt[vf["独立需求管理"]]) == 1
    assert tgt[vf["独立需求已完成/总数"]] == "0/1"
    data = _progress(client)
    assert data["original_plan_completion_rate"] == "8/10"
    assert data["test_pass_ratio"] == "8/10"
    assert data["effective_scope_total"] == 9
    assert data["effective_scope_passed_count"] == 8
    assert data["effective_scope_completion_rate"] == "8/9"
    assert data["dev_completion_rate"] == "8/10"
    # 全部重挂 2 项：原计划仍 8/10；有效范围 8/8
    r2 = _remount(client, dev, "REQ-10")
    assert r2.status_code == 200, r2.text
    data = _progress(client)
    assert data["total"] == 10 and data["original_plan_completion_rate"] == "8/10"
    assert data["effective_scope_total"] == 8
    assert data["effective_scope_passed_count"] == 8
    assert data["effective_scope_completion_rate"] == "8/8"
    # 目标版本对象完成：目标独立计算 2/2，源版本保持首次快照 8/10（计算字段+接口）
    assert client.patch(
        "/api/agent/tables/t-indep/rows/REQ-09",
        json={"values": {rf["开发状态"]: "done"}}, headers=_h(dev),
    ).status_code == 200
    assert client.patch(
        "/api/agent/tables/t-indep/rows/REQ-10",
        json={"values": {rf["开发状态"]: "done"}}, headers=_h(dev),
    ).status_code == 200
    src = _row(client, "t-ver", "v1.0.0")
    tgt = _row(client, "t-ver", "v1.1.0")
    assert src[vf["独立需求已完成/总数"]] == "8/10"
    assert tgt[vf["独立需求已完成/总数"]] == "2/2"
    data = _progress(client)
    assert data["original_plan_completion_rate"] == "8/10"
    assert data["test_passed_count"] == 8
    target_data = _progress(client, "v1.1.0")
    assert target_data["total"] == 2
    assert target_data["test_passed_count"] == 2
    assert target_data["original_plan_completion_rate"] == "2/2"


def test_dep26_valid_na_invalid_and_historical_na_not_passed(make_env):
    def na_seed():
        seed, fids = _ten_indep_seed(passed=8, failed=2)
        tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
        rf = fids["t-indep"]
        bf = fids["t-bug"]
        vf = fids["t-ver"]
        # BUG-v1.23.39-01：需求历史 na 只读保留，不参与有效/无效/历史 na 或完成率统计
        rows = {row["id"]: row for row in tables["t-indep"]["rows"]}
        rows["REQ-09"]["values"].update({
            rf["测试状态"]: "na",
            rf["测试不适用理由"]: "本轮不适用",
            rf["测试裁决人"]: "测试 Agent",
            rf["测试证据"]: "当轮裁决证据",
        })
        # 有效 na 口径仅适用于缺陷对象（BUG-1：开发 done + 当轮三字段齐备）
        tables["t-bug"]["rows"] = [{"id": "BUG-1", "values": {
            bf["编号"]: "BUG-1", bf["标题"]: "缺陷一", bf["严重度"]: "major",
            bf["来源"]: "test", bf["发现版本号"]: ["v0.9.0"], bf["证据"]: "复现证据",
            bf["开发状态"]: "done",
            bf["测试状态"]: "na",
            bf["测试不适用理由"]: "本轮不适用",
            bf["测试裁决人"]: "测试 Agent",
            bf["测试证据"]: "当轮裁决证据",
        }}]
        ver = tables["t-ver"]["rows"][0]["values"]
        ver[vf["关联的已知bug"]] = ["BUG-1"]
        return seed, fids

    client, _db, keys, fids = make_env(na_seed)
    vf = fids["t-ver"]
    src = _row(client, "t-ver", "v1.0.0")
    assert src[vf["独立需求已完成/总数"]] == "8/10"
    data = _progress(client)
    assert data["total"] == 10
    assert data["dev_done_count"] == 8
    assert data["test_passed_count"] == 8
    assert data["valid_na_count"] == 0
    assert data["invalid_na_count"] == 0
    assert data["historical_na_count"] == 0
    assert data["original_plan_completion_rate"] == "8/10"
    assert data["test_pass_ratio"] == "8/10"
    assert data["bugs"]["total"] == 1 and data["bugs"]["passed_count"] == 0
    assert data["bugs"]["ratio"] == "0/1"
    assert data["bugs"]["valid_na_count"] == 1
    assert data["bugs"]["valid_na"]["items"][0]["row_id"] == "BUG-1"
    assert data["bugs"]["valid_na"]["items"][0]["reason"] == "本轮不适用"
    assert data["bugs"]["invalid_na_count"] == 0

    # 历史映射 na 与无效 na（缺陷）：单列标注，不冒充有效 na/passed；需求原计划仍按开发 done
    def na_mix_seed():
        seed, fids = _ten_indep_seed(passed=8, failed=2)
        tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
        bf = fids["t-bug"]
        vf = fids["t-ver"]
        base = {
            bf["标题"]: "缺陷", bf["严重度"]: "major", bf["来源"]: "test",
            bf["发现版本号"]: ["v0.9.0"], bf["证据"]: "证据", bf["开发状态"]: "done",
        }
        tables["t-bug"]["rows"] = [
            {"id": "BUG-H", "values": {
                **base, bf["编号"]: "BUG-H", bf["测试状态"]: "na",
                bf["测试不适用理由"]: "迁移说明：历史未记录测试状态，旧验收状态=accepted",
                bf["测试裁决人"]: "迁移映射（历史记录）",
                bf["测试证据"]: "旧验收状态=accepted（迁移前历史状态）",
            }},
            {"id": "BUG-X", "values": {
                **base, bf["编号"]: "BUG-X", bf["测试状态"]: "na",
                bf["测试不适用理由"]: " ",
            }},
        ]
        ver = tables["t-ver"]["rows"][0]["values"]
        ver[vf["关联的已知bug"]] = ["BUG-H", "BUG-X"]
        return seed, fids

    client2, _db2, _keys2, _fids2 = make_env(na_mix_seed)
    data2 = _progress(client2)
    assert data2["bugs"]["valid_na_count"] == 0
    assert data2["bugs"]["historical_na_count"] == 1
    assert data2["bugs"]["invalid_na_count"] == 1
    assert data2["bugs"]["historical_na"]["items"][0]["row_id"] == "BUG-H"
    assert data2["bugs"]["invalid_na"]["items"][0]["row_id"] == "BUG-X"
    assert data2["dev_done_count"] == 8
    assert data2["original_plan_completion_rate"] == "8/10"
    assert data2["test_pass_ratio"] == "8/10"
    assert data2["bugs"]["passed_count"] == 0


def test_dep26_not_started_no_dev_fallback_then_real_result_updates(make_env):
    # BUG-v1.23.39-01：需求不再有测试未开始/测试通过结论；需求完成只看开发 done。
    # 历史需求测试状态 pending 即使存在也不影响需求完成进度。
    client, db, keys, fids = make_env(lambda: _ten_indep_seed(test_status="pending"))
    vf, rf = fids["t-ver"], fids["t-indep"]
    src = _row(client, "t-ver", "v1.0.0")
    assert src[vf["独立需求已完成/总数"]] == "8/10"
    assert src[vf["独立需求是否完成"]] is False
    data = _progress(client)
    assert data["dev_done_count"] == 8
    assert data["dev_completion_rate"] == "8/10"
    assert data["test_started"] is True
    assert data["test_status"] == "started"
    assert data["test_pass_rate"] == "8/10"
    assert data["original_plan_completion_rate"] == "8/10"
    assert data["test_pass_ratio"] == "8/10"
    assert data["original_plan_completion_ratio"] == "8/10"
    assert data["test_passed_count"] == 8
    assert data["original_plan_completed_count"] == 8
    assert data["test_pass"]["started"] is True
    # 历史需求测试状态写入已停用：测试 Agent 写 passed 被拒且进度不变
    denied = client.patch(
        "/api/agent/tables/t-indep/rows/REQ-09",
        json={"values": {rf["测试状态"]: "passed"}}, headers=_h(keys["test"]),
    )
    assert denied.status_code == 400, denied.text
    assert _progress(client)["original_plan_completion_rate"] == "8/10"
    # 通过开发 done 真实推进需求完成（不依赖需求测试状态）
    for rid in ("REQ-09", "REQ-10"):
        resp = client.patch(
            f"/api/agent/tables/t-indep/rows/{rid}",
            json={"values": {rf["开发状态"]: "done"}}, headers=_h(keys["dev"]),
        )
        assert resp.status_code == 200, resp.text
    data = _progress(client)
    assert data["dev_done_count"] == 10
    assert data["test_passed_count"] == 10
    assert data["test_pass_rate"] == "10/10"
    assert data["original_plan_completion_rate"] == "10/10"
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "10/10"


def test_dep26_mixed_states_indep_dep_empty_plan_and_known_bugs(make_env):
    def mixed_seed():
        seed = _dual_seed()
        fids = seed.pop("field_ids")
        tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
        vf, rf, df, bf = fids["t-ver"], fids["t-indep"], fids["t-dep"], fids["t-bug"]
        ver = tables["t-ver"]["rows"][0]["values"]
        ver[vf["独立需求管理"]] = []
        ver[vf["依赖需求管理"]] = []
        ver[vf["关联的已知bug"]] = []
        ver[vf["本版发现"]] = []
        ver[vf["本版发现数"]] = 0
        ver[vf["测试验收"]] = "failed"
        ver[vf["alive"]] = False
        ver[vf["测试"]] = "doing"
        indep_template = copy.deepcopy(tables["t-indep"]["rows"][0]["values"])
        dep_template = copy.deepcopy(tables["t-dep"]["rows"][0]["values"])
        tables["t-indep"]["rows"] = []
        tables["t-dep"]["rows"] = []
        tables["t-bug"]["rows"] = []
        # 需求：完成只看开发状态；历史测试状态（passed/failed/pending/doing/na）均不参与
        indep_cases = [
            ("REQ-1", "done", "passed"),
            ("REQ-2", "done", "failed"),
            ("REQ-3", "pending", "passed"),
            ("REQ-4", "doing", "failed"),
            ("REQ-5", "done", "na"),
        ]
        for rid, dev, test in indep_cases:
            vals = copy.deepcopy(indep_template)
            vals[rf["编号"]] = rid
            vals[rf["条款"]] = rid
            vals[rf["规格目录"]] = "specs/dep26"
            vals[rf["开发状态"]] = dev
            vals[rf["测试状态"]] = test
            tables["t-indep"]["rows"].append({"id": rid, "values": vals})
            ver[vf["独立需求管理"]].append(rid)
        for rid, dev in [("DEP-1", "done"), ("DEP-2", "pending")]:
            vals = copy.deepcopy(dep_template)
            vals[df["编号"]] = rid
            vals[df["条款"]] = rid
            vals[df["影响面"]] = "影响"
            vals[df["关联的独立规格需求"]] = ["REQ-1"]
            vals[df["开发状态"]] = dev
            vals[df["测试状态"]] = "passed"
            tables["t-dep"]["rows"].append({"id": rid, "values": vals})
            ver[vf["依赖需求管理"]].append(rid)
        # 缺陷仍按测试状态 passed/有效 na 判定
        for rid, test in (("BUG-1", "passed"), ("BUG-2", "failed"), ("BUG-3", "na")):
            vals = {
                bf["编号"]: rid, bf["标题"]: rid, bf["严重度"]: "major",
                bf["来源"]: "test", bf["发现版本号"]: ["v0.9.0"], bf["证据"]: "证据",
                bf["开发状态"]: "done", bf["测试状态"]: test,
            }
            if test == "na":
                vals.update({
                    bf["测试不适用理由"]: "不适用",
                    bf["测试裁决人"]: "测试 Agent",
                    bf["测试证据"]: "na 证据",
                })
            tables["t-bug"]["rows"].append({"id": rid, "values": vals})
            ver[vf["关联的已知bug"]].append(rid)
        return seed, fids

    client, _db, _keys, fids = make_env(mixed_seed)
    vf = fids["t-ver"]
    data = _progress(client)
    assert data["indep"]["total"] == 5
    assert data["indep"]["dev_done_count"] == 3
    assert data["indep"]["test_passed_count"] == 3
    assert data["indep"]["original_plan_completion_rate"] == "3/5"
    assert data["indep"]["dev_completion_rate"] == "3/5"
    assert data["indep"]["valid_na_count"] == 0
    assert data["dep"]["total"] == 2
    assert data["dep"]["dev_done_count"] == 1
    assert data["dep"]["test_passed_count"] == 1
    assert data["dep"]["original_plan_completion_rate"] == "1/2"
    assert data["requirements"]["total"] == 7
    assert data["requirements"]["dev_done_count"] == 4
    assert data["requirements"]["test_passed_count"] == 4
    assert data["requirements"]["original_plan_completion_rate"] == "4/7"
    assert data["requirements"]["valid_na_count"] == 0
    assert data["bugs"]["total"] == 3
    assert data["bugs"]["passed_count"] == 1
    assert data["bugs"]["ratio"] == "1/3"
    assert data["bugs"]["valid_na_count"] == 1
    assert data["bugs"]["valid_na"]["items"][0]["row_id"] == "BUG-3"
    src = _row(client, "t-ver", "v1.0.0")
    assert src[vf["独立需求已完成/总数"]] == "3/5"
    assert src[vf["依赖需求已完成/总数"]] == "1/2"
    assert src[vf["Bug已修复/总数"]] == "1/3"


def test_dep26_empty_plan_and_all_na_safe_zero_rates(make_env):
    def empty_seed():
        seed, fids = _ten_indep_seed(passed=0, failed=0)
        return seed, fids

    client, _db, _keys, fids = make_env(empty_seed)
    vf = fids["t-ver"]
    data = _progress(client)
    assert data["total"] == 0
    assert data["dev_completion_rate"] == "0/0"
    assert data["test_pass_rate"] == "0/0"
    assert data["original_plan_completion_rate"] == "0/0"
    assert data["effective_scope_completion_rate"] == "0/0"
    assert data["effective_scope_completion"]["percent"] == 0.0
    assert "NaN" not in json.dumps(data, ensure_ascii=False)
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "0/0"

    # 缺陷全有效 na：0 通过/0 冒充 passed；有效 na 单列，分母安全不除零
    def all_na_seed():
        seed, fids = _ten_indep_seed(passed=0, failed=0)
        tables = {t["id"]: t for t in seed["projects"][0]["tables"]}
        bf = fids["t-bug"]
        vf_local = fids["t-ver"]
        rows = []
        for rid in ("BUG-1", "BUG-2"):
            rows.append({"id": rid, "values": {
                bf["编号"]: rid, bf["标题"]: rid, bf["严重度"]: "major",
                bf["来源"]: "test", bf["发现版本号"]: ["v0.9.0"], bf["证据"]: "证据",
                bf["开发状态"]: "done", bf["测试状态"]: "na",
                bf["测试不适用理由"]: "全部不适用",
                bf["测试裁决人"]: "测试 Agent",
                bf["测试证据"]: "na 证据",
            }})
        tables["t-bug"]["rows"] = rows
        ver = tables["t-ver"]["rows"][0]["values"]
        ver[vf_local["关联的已知bug"]] = ["BUG-1", "BUG-2"]
        return seed, fids

    client2, _db2, _keys2, _fids2 = make_env(all_na_seed)
    data2 = _progress(client2)
    assert data2["total"] == 0
    assert data2["bugs"]["total"] == 2
    assert data2["bugs"]["passed_count"] == 0
    assert data2["bugs"]["ratio"] == "0/2"
    assert data2["bugs"]["valid_na_count"] == 2
    assert {item["row_id"] for item in data2["bugs"]["valid_na"]["items"]} == {"BUG-1", "BUG-2"}
    assert "NaN" not in json.dumps(data2, ensure_ascii=False)


def test_dep26_legacy_contract_progress_read_compatible_without_mutation(tmp_path, monkeypatch):
    from test_skill_e2e_083 import skill_board

    db = tmp_path / "legacy_dep26.db"
    write_seed(db, skill_board(version_indep=["042-AR"], version_dep=[], version_bugs=[], indep_accept="accepted"))
    monkeypatch.setenv("TABLEFLOW_DB", str(db))
    monkeypatch.setenv("TABLEFLOW_ADMIN_TOKEN", ADMIN)
    monkeypatch.delenv("TABLEFLOW_AUTH_MODE", raising=False)
    with TestClient(app) as client:
        resp = client.get(f"/api/projects/{PROJECT}/versions/{'v0.8.3'}/progress")
        assert resp.status_code == 200, resp.text
        data = resp.json()["data"]
        assert data["mode"] == "legacy"
        assert data["legacy_behavior"] is True
        assert data["contract"].startswith("board@5")
        assert data["dev_completion_rate"] == "1/1"
        assert data["test_passed_count"] == 0
        assert data["test_pass_ratio"] == "0/1"
        fields = {
            f["name"] for f in client.get("/api/tables/t-indep/table").json()["fields"]
        }
        assert "验收状态" in fields and "开发状态" not in fields
        row = client.get("/api/tables/t-indep/rows/042-AR").json()["row"]["values"]
        assert row["i-accept"] == "accepted"


def test_dep26_rules_spec_contracts_skills_and_implementation_consistent():
    from pathlib import Path
    import inspect

    root = Path(__file__).resolve().parents[2]
    rule = (root / "docs/rules/current/platform/dual-state.yaml").read_text(encoding="utf-8")
    schema4 = rule.split("- id: R-SCHEMA-004", 1)[1].split("- id: R-SCHEMA-005", 1)[0]
    for term in (
        "需求对象（独立需求/依赖需求）不再设测试状态", "开发完成率", "缺陷测试通过率",
        "有效交付范围完成率", "有效 na", "测试未开始", "passed", "不读取需求历史",
    ):
        assert term in schema4, term
    assert "独立需求/依赖需求\n    完成类计算按开发状态 done 判定" not in schema4
    contract = (root / "docs/rules/contracts/board@8.yaml").read_text(encoding="utf-8")
    assert "未测试时按开发完成兜底" not in contract
    assert "不再设测试状态" in contract and "开发状态 done" in contract
    assert "不参与 gate" in contract
    spec144 = (root / "specs/144-original-plan-progress-rate/spec.md").read_text(encoding="utf-8")
    assert "DEP-26-BR" in spec144 and "不再以开发 `done` 兜底" in spec144
    spec_dep = (root / "specs/DEP-26-BR-progress-rate-definition/spec.md").read_text(encoding="utf-8")
    assert "开发完成率" in spec_dep and "有效交付范围完成率" in spec_dep
    skills_text = "\n".join(
        (root / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
        for name in ("tf-lifecycle", "tf-dev-plan")
    )
    for term in ("开发完成率", "测试通过率", "原计划完成率", "有效交付范围完成率", "有效 na"):
        assert term in skills_text, term
    source = inspect.getsource(calculation._progress_completed)
    assert "dev_done_values" in source
    assert "return dev in dev_done" in source
    assert "test_status" not in source and "test_passed" not in source


def test_dep26_source_first_snapshot_preserved_across_target_doing_reconfirm_remount_and_passed(make_env):
    client, db, keys, fids = make_env()
    dev, test = keys["dev"], keys["test"]
    vf, rf = fids["t-ver"], fids["t-indep"]
    _create_target(client, dev)
    for rid in ("REQ-09", "REQ-10"):
        assert _remount(client, dev, rid).status_code == 200
    # 目标版本建立测试责任（仅验证不改变进度口径；需求测试状态写入已停用）
    sel = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/test-agent",
        json={}, headers=_h(test),
    )
    assert sel.status_code == 200, sel.text
    assert client.patch(
        "/api/agent/tables/t-indep/rows/REQ-09",
        json={"values": {rf["测试状态"]: "doing"}}, headers=_h(test),
    ).status_code == 400
    # 目标版本把 REQ-09 开发状态改为 doing：来源仍按首次快照 8/10
    assert client.patch(
        "/api/agent/tables/t-indep/rows/REQ-09",
        json={"values": {rf["开发状态"]: "doing"}}, headers=_h(dev),
    ).status_code == 200
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
    # 再次确认同一目标重挂（新理由产生新账本快照）：来源仍取首次结论快照 8/10
    again = client.post(
        f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
        json={"object_id": "REQ-09", "reason": "目标确认重挂", "source_version": "v1.0.0"},
        headers=_h(dev),
    )
    assert again.status_code == 200, again.text
    data = _progress(client)
    assert data["total"] == 10
    assert data["test_passed_count"] == 8
    assert data["original_plan_completion_rate"] == "8/10"
    assert data["test_pass_ratio"] == "8/10"
    assert data["effective_scope_total"] == 8
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
    target = _progress(client, "v1.1.0")
    assert target["total"] == 2
    assert target["test_passed_count"] == 0
    assert target["original_plan_completion_rate"] == "0/2"
    # 目标对象最终开发 done：目标独立 1/2，来源仍为首次快照 8/10
    assert client.patch(
        "/api/agent/tables/t-indep/rows/REQ-09",
        json={"values": {rf["开发状态"]: "done"}}, headers=_h(dev),
    ).status_code == 200
    assert _row(client, "t-ver", "v1.0.0")[vf["独立需求已完成/总数"]] == "8/10"
    src = _progress(client)
    assert src["test_passed_count"] == 8 and src["original_plan_completion_rate"] == "8/10"
    tgt = _progress(client, "v1.1.0")
    assert tgt["test_passed_count"] == 1 and tgt["original_plan_completion_rate"] == "1/2"

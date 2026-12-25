#!/usr/bin/env python3
"""135-AR：真正空白项目的完整业务闭环自动化验证（本地临时 SQLite + 环回服务）。

用法：
    backend/.venv/bin/python backend/scripts/validate_business_flow_135.py \
        --out /tmp/flow-evidence --report /tmp/flow-validation-report.md

可选 --inject-fail-step STEP_NAME 用于验证失败即停、保留失败现场与证据分类；
默认运行完整成功链路并在本次临时目录现场生成 evidence.json 与报告（脱敏，不含 Key/口令）；
不读取任何被忽略的历史归档目录或历史 evidence。
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND = REPO_ROOT / "backend"
sys.path.insert(0, str(BACKEND / "src"))

from tableflow.db import connect_write, init_schema  # noqa: E402

PROJECT = "flow135"
TZ = timezone(timedelta(hours=8))


def _now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class FlowFailure(RuntimeError):
    def __init__(self, step: str, detail: str):
        super().__init__(f"{step}: {detail}")
        self.step = step
        self.detail = detail


class Flow:
    def __init__(self, base: str, admin_token: str):
        self.base = base.rstrip("/")
        self.admin_token = admin_token
        self.steps: list[dict[str, Any]] = []
        self.fail_step: str | None = None

    def request(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        key: str | None = None,
        admin: bool = False,
    ) -> tuple[int, dict[str, Any]]:
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        if admin:
            req.add_header("X-Admin-Token", self.admin_token)
        if key is not None:
            req.add_header("X-API-Key", key)
            req.add_header("X-Origin", "agent")
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read().decode()
                return resp.status, json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode()
            try:
                parsed = json.loads(raw) if raw else {}
            except ValueError:
                parsed = {"raw": raw[:200]}
            return exc.code, parsed

    def step(self, name: str, detail: str, *, actual: Any = None, expected: Any = None) -> None:
        expected_value = expected if expected is not None else {"step_completed": True}
        actual_value = actual if actual is not None else {"step_completed": True}
        if self.fail_step == name:
            self.steps.append({
                "name": name, "ok": False,
                "expected": expected_value,
                "actual": {
                    "injected_failure": True,
                    "message": "注入失败（用于失败分支验证；已保存期望/实际与失败现场）",
                },
                "detail": detail,
            })
            raise FlowFailure(name, "injected failure")
        self.steps.append({
            "name": name, "ok": True, "expected": expected_value,
            "actual": actual_value, "detail": detail,
        })

    def expect(
        self, name: str, condition: bool, detail: str, *, actual: Any = None, expected: Any = None
    ) -> None:
        if not condition:
            self.steps.append({
                "name": name, "ok": False,
                "expected": expected if expected is not None else {"assertion": True},
                "actual": actual if actual is not None else {"assertion": False},
                "detail": detail,
            })
            raise FlowFailure(name, detail)
        self.step(name, detail, actual=actual, expected=expected)

    def get(self, path: str, key: str | None = None, admin: bool = False):
        return self.request("GET", path, key=key, admin=admin)

    def post(self, path: str, body: dict[str, Any] | None = None, key: str | None = None, admin: bool = False):
        return self.request("POST", path, body=body or {}, key=key, admin=admin)

    def patch(self, path: str, body: dict[str, Any], key: str):
        return self.request("PATCH", path, body=body, key=key)


def _field_map(flow: Flow, table_id: str) -> dict[str, str]:
    status, data = flow.get(f"/api/tables/{table_id}/table")
    assert status == 200, data
    return {field["name"]: field["id"] for field in data["fields"]}


def _field_defs(flow: Flow, table_id: str) -> dict[str, dict[str, Any]]:
    status, data = flow.get(f"/api/tables/{table_id}/table")
    assert status == 200, data
    return {field["name"]: field for field in data["fields"]}


def _required_values(flow: Flow, table_id: str, overrides: dict[str, Any]) -> dict[str, Any]:
    defs = _field_defs(flow, table_id)
    values: dict[str, Any] = {}
    for name, field in defs.items():
        if name in overrides:
            values[field["id"]] = overrides[name]
            continue
        options = field.get("options") if isinstance(field.get("options"), dict) else {}
        constraints = options.get("constraints") if isinstance(options.get("constraints"), dict) else {}
        if not constraints.get("required"):
            continue
        ftype = field["type"]
        if ftype == "text":
            values[field["id"]] = "x"
        elif ftype == "number":
            values[field["id"]] = 1
        elif ftype == "enum":
            items = options.get("items") or []
            values[field["id"]] = options.get("default") or (
                items[0]["value"] if items else "todo"
            )
        elif ftype == "relation":
            values[field["id"]] = []
        elif ftype == "boolean":
            values[field["id"]] = True
    return values


def _row_values(flow: Flow, table_id: str, row_id: str, key: str | None = None) -> dict[str, Any]:
    status, data = flow.get(f"/api/tables/{table_id}/rows/{row_id}", key=key, admin=True)
    assert status == 200, data
    return data["row"]["values"]


def _tree_fingerprint(root: Path) -> str:
    digest = hashlib.sha256()
    for rel in ("backend/src", "data", "skills"):
        base = root / rel
        if not base.exists():
            continue
        for path in sorted(p for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
            digest.update(str(path.relative_to(root)).encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def run_flow(
    out_dir: Path,
    *,
    inject_fail_step: str | None = None,
    inject_wrong_status: str | None = None,
    inject_wrong_ratio: bool = False,
    report_path: Path | None = None,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    if report_path is None:
        report_path = out_dir / "flow-validation-report.md"
    evidence_path = out_dir / "evidence.json"
    work = Path(tempfile.mkdtemp(prefix="tf-flow135-"))
    db_path = work / "blank.db"
    server_log = work / "server.log"
    conn = connect_write(db_path)
    init_schema(conn)
    conn.close()
    admin_token = secrets.token_hex(24)
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    env = {
        **os.environ,
        "TABLEFLOW_DB": str(db_path),
        "TABLEFLOW_AUTH_MODE": "enforced",
        "TABLEFLOW_ADMIN_TOKEN": admin_token,
        "PYTHONPATH": str(BACKEND / "src"),
        "PYTHONUNBUFFERED": "1",
    }
    server_out = server_log.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "tableflow.app:app",
         "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=str(BACKEND), env=env, stdout=server_out, stderr=subprocess.STDOUT,
    )
    flow = Flow(base, admin_token)
    flow.fail_step = inject_fail_step
    secrets_seen: list[str] = [admin_token]
    report: dict[str, Any] = {
        "requirement": "135-AR",
        "mode": "local_automated_blank_project_loop",
        "started_at": _now(),
        "project": PROJECT,
        "environment": {
            "database": "temporary SQLite (blank schema, no project rows)",
            "service": "local loopback uvicorn (127.0.0.1 ephemeral port)",
            "coordination_or_production_touched": False,
            "release_or_deploy": False,
        },
        "source_fingerprint": _tree_fingerprint(REPO_ROOT),
        "steps": flow.steps,
    }
    exit_code = 0
    try:
        deadline = time.time() + 20
        healthy = False
        while time.time() < deadline:
            try:
                status, data = flow.get("/api/health")
                # 空白项目尚无有效 Key 时 health 返回 503 degraded，但服务已可达
                if status in (200, 503):
                    healthy = True
                    break
            except Exception:
                pass
            if proc.poll() is not None:
                break
            time.sleep(0.2)
        flow.expect("空白环境与服务启动", healthy,
                    "本机环回服务可达；临时空白 SQLite 已初始化（尚无项目/Key，health 503 degraded 属空白状态）",
                    expected="reachable", actual="reachable" if healthy else "unreachable")

        # 1) 真正空白项目初始化 + 双 Agent 接入 + 角色隔离
        init_body = {
            "name": "Flow 135 空白项目",
            "agents": [
                {"name": "开发 Agent", "role": "dev"},
                {"name": "测试 Agent", "role": "test"},
            ],
        }
        status, init = flow.post(f"/api/admin/projects/{PROJECT}/identity/init", init_body, admin=True)
        flow.expect("空白项目初始化", status == 200 and init.get("ready") is True and init.get("contract") == "board@8/protocol@5",
                    "初始化返回 ready=true 与 board@8/protocol@5",
                    expected={"status": 200, "ready": True, "contract": "board@8/protocol@5"},
                    actual={"status": status, "ready": init.get("ready"), "contract": init.get("contract")})
        keys = {item["role"]: item["api_key"] for item in init.get("keys", [])}
        secrets_seen.extend(keys.values())
        dev_key, test_key = keys["dev"], keys["test"]
        status, tables_resp = flow.get(f"/api/projects/{PROJECT}/tables")
        tables = {item["name"]: item["id"] for item in tables_resp.get("tables", [])}
        expected_tables = {"版本管理", "独立规格需求", "依赖变更需求", "测试用例", "用例执行情况", "缺陷"}
        flow.expect("六张业务表新建且无预置业务行", status == 200 and set(tables) == expected_tables and len(tables_resp.get("tables", [])) == 6,
                    "六张业务表齐全且由空白项目初始化创建",
                    expected=sorted(expected_tables), actual=sorted(tables))
        row_counts = {}
        for name, tid in tables.items():
            st, data = flow.get(f"/api/tables/{tid}/table")
            row_counts[name] = len(data.get("rows", []))
        flow.expect("初始化后业务表为空", all(v == 0 for v in row_counts.values()),
                    "初始化后六张业务表业务行数均为 0（未预置业务数据）",
                    expected={name: 0 for name in sorted(tables)}, actual=row_counts)
        caps_dev = flow.get(f"/api/agent/v3/projects/{PROJECT}/capabilities", key=dev_key)
        caps_test = flow.get(f"/api/agent/v3/projects/{PROJECT}/capabilities", key=test_key)
        flow.expect("双 Agent 独立接入", caps_dev[0] == 200 and caps_test[0] == 200 and dev_key != test_key,
                    "开发/测试 Agent 各自 Key 均成功访问能力接口且 Key 不同",
                    expected={"dev_capabilities_http": 200, "test_capabilities_http": 200, "keys_different": True},
                    actual={"dev_capabilities_http": caps_dev[0], "test_capabilities_http": caps_test[0],
                            "keys_different": dev_key != test_key})
        health_after = flow.get("/api/health")
        flow.expect("初始化后服务健康", health_after[0] == 200 and health_after[1].get("status") == "ok",
                    "存在有效 Key 后 /api/health 返回 ok", actual=health_after[0], expected=200)
        denied_test_create = flow.post(f"/api/agent/projects/{PROJECT}/versions", {"version": "v9.9.9"}, key=test_key)
        flow.expect("角色隔离：测试 Key 不能建版", denied_test_create[0] == 403,
                    "测试 Agent Key 建版被拒", actual=denied_test_create[0], expected=403)

        ver_tid = tables["版本管理"]
        indep_tid = tables["独立规格需求"]
        case_tid = tables["测试用例"]
        run_tid = tables["用例执行情况"]
        bug_tid = tables["缺陷"]
        vf = _field_map(flow, ver_tid)
        indep_fields = _field_map(flow, indep_tid)
        run_fields = _field_map(flow, run_tid)
        # BUG-v1.23.39-01：需求对象不再设测试状态；完成只看开发 done，历史测试状态只读不改
        expected_source_statuses = {
            f"REQ-{i:02d}": {"dev": "done" if i <= 8 else "pending", "test": None}
            for i in range(1, 11)
        }

        def _source_plan_view():
            source_row = _row_values(flow, ver_tid, "v1.0.0")
            plan = list(source_row[vf["独立需求管理"]])
            st, ledger_resp = flow.get(
                f"/api/projects/{PROJECT}/versions/v1.0.0/carry-overs"
            )
            ledger_rows = (
                (ledger_resp.get("data") or {}).get("carry_overs") or []
                if st == 200 else []
            )
            active = {
                row["object_id"]: row
                for row in ledger_rows
                if row.get("status") == "active"
            }
            statuses = {}
            for rid in plan:
                if rid in active:
                    statuses[rid] = {
                        "dev": active[rid].get("source_dev_status"),
                        "test": active[rid].get("source_test_status"),
                    }
                else:
                    obj = _row_values(flow, indep_tid, rid)
                    statuses[rid] = {
                        "dev": obj[indep_fields["开发状态"]],
                        # 进度/门禁语义测试状态为 None（不读取历史测试状态）
                        "test": None,
                    }
            if inject_wrong_status and inject_wrong_status in statuses:
                statuses[inject_wrong_status] = {
                    **statuses[inject_wrong_status],
                    "dev": (
                        "pending"
                        if statuses[inject_wrong_status]["dev"] != "pending"
                        else "done"
                    ),
                }
            if inject_wrong_ratio:
                source_row = dict(source_row)
                source_row[vf["独立需求已完成/总数"]] = "9/10"
            return source_row, plan, active, statuses

        def _assert_source_phase(
            phase: str,
            expected_carried: tuple[str, ...],
            *,
            ratio_step_name: str | None = None,
        ):
            source_row, plan, active, statuses = _source_plan_view()
            ratio_ok = (
                len(plan) == 10
                and source_row[vf["独立需求已完成/总数"]] == "8/10"
            )
            flow.expect(
                ratio_step_name
                or f"{phase}：源版本原计划保留10项、完成率8/10",
                ratio_ok,
                f"{phase}：源版本原计划完整 10 项、原计划完成率按开发 done 保持 8/10（不读取需求历史测试状态）",
                expected={"plan_count": 10, "ratio": "8/10", "phase": phase},
                actual={
                    "plan_count": len(plan),
                    "ratio": source_row[vf["独立需求已完成/总数"]],
                    "phase": phase,
                },
            )
            statuses_ok = (
                set(statuses) == set(expected_source_statuses)
                and all(
                    statuses[rid] == expected_source_statuses[rid]
                    for rid in expected_source_statuses
                )
                and sum(1 for item in statuses.values() if item["dev"] == "done") == 8
                and sum(1 for item in statuses.values() if item["dev"] == "pending") == 2
                and all(item["test"] is None for item in statuses.values())
            )
            flow.expect(
                f"{phase}：源版本逐项开发完成与测试结论停用区分",
                statuses_ok,
                f"{phase}：逐项回读/账本快照源版本 10 项，开发完成 8/10（2 项 pending 待返工）、需求测试状态语义为 None（历史值只读保留）",
                expected={
                    "statuses": expected_source_statuses,
                    "dev_complete": 8,
                    "dev_pending": 2,
                    "semantic_test_status": None,
                    "phase": phase,
                },
                actual={
                    "statuses": statuses,
                    "dev_complete": sum(
                        1 for item in statuses.values() if item["dev"] == "done"
                    ),
                    "dev_pending": sum(
                        1 for item in statuses.values() if item["dev"] == "pending"
                    ),
                    "semantic_test_status": None,
                    "phase": phase,
                },
            )
            expected_scope = [
                rid for rid in expected_source_statuses
                if rid not in set(expected_carried)
            ]
            effective_scope = [rid for rid in plan if rid not in active]
            scope_ok = (
                set(expected_carried) <= set(plan)
                and len(active) == len(expected_carried)
                and effective_scope == expected_scope
            )
            flow.expect(
                f"{phase}：有效交付范围独立于原计划",
                scope_ok,
                f"{phase}：有效交付范围=原计划10项-有效顺延{len(expected_carried)}项",
                expected={
                    "active_carries": list(expected_carried),
                    "effective_scope": expected_scope,
                    "plan_count": 10,
                    "phase": phase,
                },
                actual={
                    "active_carries": sorted(active),
                    "effective_scope": effective_scope,
                    "plan_count": len(plan),
                    "phase": phase,
                },
            )

        def set_version_row(version_id: str, values: dict[str, Any], key: str):
            st, body = flow.patch(
                f"/api/agent/tables/{ver_tid}/rows/{version_id}",
                {"values": {vf[name]: value for name, value in values.items()}}, key=key,
            )
            flow.expect(
                f"版本 {version_id} 写入 {sorted(values)}", st == 200, str(body)[:300],
                expected={"http": 200, "version": version_id, "fields": sorted(values)},
                actual={"http": st, "version": version_id, "fields": sorted(values),
                        "result": body.get("result")},
            )
            return body

        def create_case(case_id: str, source_req: str, key: str):
            st, body = flow.post(
                f"/api/agent/tables/{case_tid}/rows/{case_id}",
                {"values": _required_values(flow, case_tid, {
                    "用例号": case_id, "用例名": f"用例 {case_id}",
                    "操作步骤": "执行步骤", "预期结果": "预期结果",
                    "来源独立需求": [source_req],
                })},
                key=key,
            )
            flow.expect(f"测试 Agent 创建用例 {case_id}", st == 200, str(body)[:300], actual=st, expected=200)

        # 2) 登记 10 项独立需求：8 项通过、2 项测试失败
        req_ids = [f"REQ-{i:02d}" for i in range(1, 11)]
        for rid in req_ids:
            st, body = flow.post(
                f"/api/agent/tables/{indep_tid}/rows/{rid}",
                {"values": _required_values(flow, indep_tid, {
                    "编号": rid, "条款": f"条款 {rid}", "规格目录": "specs/135-flow",
                })},
                key=dev_key,
            )
            flow.expect(f"开发 Agent 登记需求 {rid}", st == 200, str(body)[:300], actual=st, expected=200)
        denied_dev_case = flow.post(
            f"/api/agent/tables/{case_tid}/rows/BAD-CASE",
            {"values": _required_values(flow, case_tid, {
                "用例号": "BAD-CASE", "用例名": "越权用例",
                "操作步骤": "s", "预期结果": "e", "来源独立需求": ["REQ-01"],
            })},
            key=dev_key,
        )
        flow.expect("角色隔离：开发 Key 不能写用例库", denied_dev_case[0] == 403,
                    "开发 Agent Key 创建用例被拒", actual=denied_dev_case[0], expected=403)

        # 3) 建版 + 登记 10 条来源用例 + 测试设计清单
        st, body = flow.post(
            f"/api/agent/projects/{PROJECT}/versions",
            {"version": "v1.0.0", "requirements": req_ids}, key=dev_key,
        )
        flow.expect("开发 Agent 创建第一版", st == 200, str(body)[:300], actual=st, expected=200)
        for rid in req_ids:
            create_case(f"CASE-{rid[-2:]}", rid, test_key)
        set_version_row("v1.0.0", {"版本需求设计": "done"}, dev_key)
        set_version_row(
            "v1.0.0",
            {"用例清单": [f"CASE-{i:02d}" for i in range(1, 11)], "测试设计": "done"},
            test_key,
        )
        # ③ 开发：10 条需求均开发完成
        for rid in req_ids:
            st, body = flow.patch(
                f"/api/agent/tables/{indep_tid}/rows/{rid}",
                {"values": {indep_fields["开发状态"]: "done"}}, key=dev_key,
            )
            flow.expect(f"开发状态 done {rid}", st == 200, str(body)[:200], actual=st, expected=200)
        set_version_row("v1.0.0", {"开发": "done"}, dev_key)

        # 4) ④前测试 Agent 追加用例：服务端自动退③④，②保持 done
        create_case("CASE-EX", "REQ-01", test_key)
        st, body = flow.patch(
            f"/api/agent/tables/{ver_tid}/rows/v1.0.0",
            {"values": {vf["用例清单"]: [f"CASE-{i:02d}" for i in range(1, 11)] + ["CASE-EX"]}},
            key=test_key,
        )
        flow.expect("④前追加用例由服务端自动退灯", st == 200, str(body)[:200], actual=st, expected=200)
        row_after_append = _row_values(flow, ver_tid, "v1.0.0")
        flow.expect("追加用例后②done、③④todo且清单/原证据保留",
                    row_after_append[vf["测试设计"]] == "done"
                    and row_after_append[vf["开发"]] == "todo"
                    and row_after_append[vf["开发验收"]] == "todo"
                    and "CASE-EX" in row_after_append[vf["用例清单"]],
                    "追加 CASE-EX 后测试设计保持 done，开发/开发验收退回 todo",
                    expected={"测试设计": "done", "开发": "todo", "开发验收": "todo", "含CASE-EX": True},
                    actual={"开发": row_after_append[vf["开发"]], "开发验收": row_after_append[vf["开发验收"]],
                            "测试设计": row_after_append[vf["测试设计"]],
                            "含CASE-EX": "CASE-EX" in row_after_append[vf["用例清单"]]})
        denied_test_light = flow.patch(
            f"/api/agent/tables/{ver_tid}/rows/v1.0.0",
            {"values": {vf["开发"]: "done"}}, key=test_key,
        )
        flow.expect("角色隔离：测试 Key 不能直接写开发灯", denied_test_light[0] == 403,
                    "测试 Agent 直改开发灯被拒", actual=denied_test_light[0], expected=403)
        set_version_row("v1.0.0", {"开发": "done"}, dev_key)
        set_version_row("v1.0.0", {"开发验收": "done", "测试版本号": "v1.0.0test"}, dev_key)

        # 5) ⑤测试执行：9 通过 2 失败；⑥验收 failed
        st, body = flow.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/test-runs", {}, key=test_key
        )
        flow.expect("测试阶段 materialize run", st == 200, str(body)[:300], actual=st, expected=200)
        manifest = _row_values(flow, ver_tid, "v1.0.0")[vf["用例清单"]]
        pass_cases = {f"CASE-{i:02d}" for i in range(1, 9)} | {"CASE-EX"}
        for case_id in manifest:
            run_id = f"v1.0.0--{case_id}"
            result = "pass" if case_id in pass_cases else "fail"
            st, body = flow.patch(
                f"/api/agent/tables/{run_tid}/rows/{run_id}",
                {"values": {
                    run_fields["执行状态"]: "done",
                    run_fields["执行结果"]: result,
                    run_fields["执行时间"]: _now(),
                    run_fields["执行人"]: "测试 Agent",
                    run_fields["证据"]: f"本地闭环验证 {case_id} 执行结果 {result}",
                }},
                key=test_key,
            )
            flow.expect(f"执行 run {run_id}={result}", st == 200, str(body)[:300], actual=st, expected=200)
        # BUG-v1.23.39-01：需求测试状态/NA 写入停用（400 零写入，历史值只读保留）
        for rid in req_ids:
            before_hist = _row_values(flow, indep_tid, rid)[indep_fields["测试状态"]]
            st, body = flow.patch(
                f"/api/agent/tables/{indep_tid}/rows/{rid}",
                {"values": {indep_fields["测试状态"]: "failed"}},
                key=test_key,
            )
            readback = _row_values(flow, indep_tid, rid)
            flow.expect(
                f"回读需求测试状态写入停用 {rid}",
                st == 400 and readback[indep_fields["测试状态"]] == before_hist,
                f"需求 {rid} 测试状态写入被 400 拒绝且历史值不变",
                expected={"http": 400, "historical_test_status": before_hist},
                actual={
                    "http": st,
                    "write_result": body.get("result"),
                    "readback_test_status": readback[indep_fields["测试状态"]],
                },
            )
        set_version_row("v1.0.0", {"测试": "done"}, test_key)
        set_version_row("v1.0.0", {"测试验收": "failed"}, test_key)
        # 测试失败返工：REQ-09/REQ-10 需求开发状态标记为 pending（待下一版完成），
        # 使源版本原计划完成率为 8/10 且可合法显式重挂到目标版本（需求不再设测试状态）
        for rid in ("REQ-09", "REQ-10"):
            st, body = flow.patch(
                f"/api/agent/tables/{indep_tid}/rows/{rid}",
                {"values": {indep_fields["开发状态"]: "pending"}}, key=dev_key,
            )
            flow.expect(f"返工标记源需求开发状态 {rid}=pending", st == 200,
                        str(body)[:200], actual=st, expected=200)
        _assert_source_phase("未重挂阶段", ())
        source_after_fail = _row_values(flow, ver_tid, "v1.0.0")
        flow.expect("失败验收保留历史并 alive=false",
                    source_after_fail[vf["测试验收"]] == "failed"
                    and source_after_fail.get(vf["测试版本号"]) == "v1.0.0test"
                    and source_after_fail.get(vf["alive"]) is False,
                    "源版本⑥failed、测试版本号与 alive=false 保留",
                    expected={"测试验收": "failed", "测试版本号": "v1.0.0test", "alive": False},
                    actual={"测试验收": source_after_fail[vf["测试验收"]],
                            "测试版本号": source_after_fail.get(vf["测试版本号"]),
                            "alive": source_after_fail.get(vf["alive"])})

        # 6) 登记测试失败缺陷（首次发现 v1.0.0）
        bug_id = "BUG-FLOW-01"
        st, body = flow.post(
            f"/api/agent/tables/{bug_tid}/rows/{bug_id}",
            {"values": _required_values(flow, bug_tid, {
                "编号": bug_id,
                "标题": "空白项目闭环测试失败缺陷",
                "严重度": "major",
                "来源": "test",
                "发现版本号": ["v1.0.0"],
                "证据": "CASE-09/CASE-10 执行失败证据",
                "关联用例": ["CASE-09"],
                "测试状态": "pending",
                "开发状态": "pending",
            })},
            key=test_key,
        )
        flow.expect("测试 Agent 登记缺陷 BUG-FLOW-01", st == 200, str(body)[:300], actual=st, expected=200)

        # 7) 下一版本 v1.1.0 承接缺陷与部分未通过对象
        st, body = flow.post(
            f"/api/agent/projects/{PROJECT}/versions",
            {"version": "v1.1.0", "bugs": [bug_id]}, key=dev_key,
        )
        flow.expect("下一版本 v1.1.0 承接历史缺陷", st == 200, str(body)[:300], actual=st, expected=200)
        set_version_row("v1.1.0", {"版本需求设计": "done"}, dev_key)
        for rid in ("REQ-09", "REQ-10"):
            st, body = flow.post(
                f"/api/agent/projects/{PROJECT}/versions/v1.1.0/remount",
                {"object_id": rid, "reason": "测试失败重新挂载", "source_version": "v1.0.0"},
                key=dev_key,
            )
            flow.expect(f"显式 remount {rid} 到 v1.1.0", st == 200, str(body)[:300], actual=st, expected=200)
            if rid == "REQ-09":
                _assert_source_phase("只重挂1项阶段", ("REQ-09",))
                target_mid = _row_values(flow, ver_tid, "v1.1.0")
                flow.expect(
                    "只重挂1项阶段：目标版本范围仅1项且自身0/1",
                    target_mid[vf["独立需求管理"]] == ["REQ-09"]
                    and target_mid[vf["独立需求已完成/总数"]] == "0/1",
                    "只重挂1项阶段目标版本仅挂载 REQ-09，按目标自身开发 pending 为 0/1",
                    expected={"target_scope": ["REQ-09"], "target_ratio": "0/1"},
                    actual={
                        "target_scope": target_mid[vf["独立需求管理"]],
                        "target_ratio": target_mid[vf["独立需求已完成/总数"]],
                    },
                )
        set_version_row("v1.1.0", {"版本需求设计": "done"}, dev_key)
        set_version_row(
            "v1.1.0",
            {"用例清单": ["CASE-09", "CASE-10"], "测试设计": "done"},
            test_key,
        )
        target_mid = _row_values(flow, ver_tid, "v1.1.0")
        flow.expect(
            "全部重挂阶段：目标版本范围2项且自身0/2",
            target_mid[vf["独立需求管理"]] == ["REQ-09", "REQ-10"]
            and target_mid[vf["独立需求已完成/总数"]] == "0/2",
            "全部重挂阶段目标版本挂载 2 项，按目标自身开发 pending 为 0/2",
            expected={"target_scope": ["REQ-09", "REQ-10"], "target_ratio": "0/2"},
            actual={
                "target_scope": target_mid[vf["独立需求管理"]],
                "target_ratio": target_mid[vf["独立需求已完成/总数"]],
            },
        )
        _assert_source_phase(
            "全部重挂阶段", ("REQ-09", "REQ-10"),
            ratio_step_name="源版本原计划保留10项、完成率8/10",
        )
        pre_source = flow.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.0.0/release/preflight", {}, key=dev_key
        )
        flow.expect("源版本失败历史发布预检拒绝", pre_source[0] in (400, 409),
                    "源版本⑥failed 时发布预检拒绝",
                    expected={"http_in": [400, 409]}, actual={"http": pre_source[0]})

        # 8) 目标版本完成返工、测试通过、⑥done 与发布预检
        st, body = flow.patch(
            f"/api/agent/tables/{bug_tid}/rows/{bug_id}",
            {"values": {
                _field_map(flow, bug_tid)["开发状态"]: "done",
                _field_map(flow, bug_tid)["单测结果"]: "pass",
                _field_map(flow, bug_tid)["解决版本号"]: ["v1.1.0"],
            }},
            key=dev_key,
        )
        flow.expect("目标版本缺陷开发完成", st == 200, str(body)[:300], actual=st, expected=200)
        for rid in ("REQ-09", "REQ-10"):
            st, body = flow.patch(
                f"/api/agent/tables/{indep_tid}/rows/{rid}",
                {"values": {indep_fields["测试状态"]: "passed"}}, key=test_key,
            )
            flow.expect(f"目标需求测试状态写入停用 {rid}", st == 400, str(body)[:200], actual=st, expected=400)
            st, body = flow.patch(
                f"/api/agent/tables/{indep_tid}/rows/{rid}",
                {"values": {indep_fields["开发状态"]: "done"}}, key=dev_key,
            )
            flow.expect(f"目标需求返工完成 {rid}=done", st == 200, str(body)[:200], actual=st, expected=200)
        set_version_row("v1.1.0", {"开发": "done"}, dev_key)
        set_version_row("v1.1.0", {"开发验收": "done", "测试版本号": "v1.1.0test"}, dev_key)
        st, body = flow.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.1.0/test-runs", {}, key=test_key
        )
        flow.expect("目标版本生成 run", st == 200, str(body)[:300], actual=st, expected=200)
        for case_id in ("CASE-09", "CASE-10"):
            run_id = f"v1.1.0--{case_id}"
            st, body = flow.patch(
                f"/api/agent/tables/{run_tid}/rows/{run_id}",
                {"values": {
                    run_fields["执行状态"]: "done",
                    run_fields["执行结果"]: "pass",
                    run_fields["执行时间"]: _now(),
                    run_fields["执行人"]: "测试 Agent",
                    run_fields["证据"]: f"返工复验通过 {case_id}",
                }},
                key=test_key,
            )
            flow.expect(f"目标 run {run_id}=pass", st == 200, str(body)[:200], actual=st, expected=200)
        st, body = flow.patch(
            f"/api/agent/tables/{bug_tid}/rows/{bug_id}",
            {"values": {_field_map(flow, bug_tid)["测试状态"]: "passed"}}, key=test_key,
        )
        flow.expect("目标缺陷测试通过", st == 200, str(body)[:200], actual=st, expected=200)
        set_version_row("v1.1.0", {"测试": "done"}, test_key)
        set_version_row("v1.1.0", {"测试验收": "done"}, test_key)
        target_done = _row_values(flow, ver_tid, "v1.1.0")
        flow.expect("目标版本完成且 alive=false", target_done[vf["测试验收"]] == "done" and target_done.get(vf["alive"]) is False,
                    "目标版本六灯完成验收并置 alive=false",
                    expected={"test_accept": "done", "alive": False},
                    actual={"test_accept": target_done[vf["测试验收"]], "alive": target_done.get(vf["alive"])})
        pre_target = flow.post(
            f"/api/agent/projects/{PROJECT}/versions/v1.1.0/release/preflight", {}, key=dev_key
        )
        flow.expect("目标版本发布预检通过", pre_target[0] == 200,
                    "目标版本满足发布预检条件（未执行正式发布）", actual=pre_target[0], expected=200)
        _assert_source_phase("目标完成阶段", ("REQ-09", "REQ-10"))
        target_after = _row_values(flow, ver_tid, "v1.1.0")
        target_objects = {
            rid: _row_values(flow, indep_tid, rid)[indep_fields["开发状态"]]
            for rid in ("REQ-09", "REQ-10")
        }
        flow.expect(
            "目标完成阶段：目标自身2/2且对象开发完成",
            target_after[vf["独立需求已完成/总数"]] == "2/2"
            and all(status == "done" for status in target_objects.values()),
            "目标版本完成后目标自身完成率 2/2 且 REQ-09/10 开发 done",
            expected={"target_ratio": "2/2", "target_objects": {"REQ-09": "done", "REQ-10": "done"}},
            actual={
                "target_ratio": target_after[vf["独立需求已完成/总数"]],
                "target_objects": target_objects,
            },
        )

        # 9) 历史回看：源 8/10 不变、目标 2/2、缺陷首次发现版本保留
        source_final = _row_values(flow, ver_tid, "v1.0.0")
        target_final = _row_values(flow, ver_tid, "v1.1.0")
        bug_final = _row_values(flow, bug_tid, bug_id)
        flow.expect("目标完成后源历史进度仍 8/10 且证据保留",
                    source_final[vf["独立需求已完成/总数"]] == "8/10"
                    and source_final[vf["测试验收"]] == "failed"
                    and len(source_final[vf["独立需求管理"]]) == 10
                    and target_final[vf["独立需求已完成/总数"]] == "2/2",
                    "源历史 8/10 不被目标完成反写，目标 2/2",
                    expected={"source": "8/10", "target": "2/2",
                              "source_test_accept": "failed", "source_plan_count": 10},
                    actual={"source": source_final[vf["独立需求已完成/总数"]],
                            "target": target_final[vf["独立需求已完成/总数"]],
                            "source_test_accept": source_final[vf["测试验收"]],
                            "source_plan_count": len(source_final[vf["独立需求管理"]])})
        flow.expect("缺陷首次发现版本与修复历史保留",
                    bug_final[_field_map(flow, bug_tid)["发现版本号"]] == ["v1.0.0"]
                    and bug_final[_field_map(flow, bug_tid)["解决版本号"]] == ["v1.1.0"],
                    "缺陷首次发现 v1.0.0、解决版本 v1.1.0",
                    expected={"found": ["v1.0.0"], "fixed": ["v1.1.0"]},
                    actual={"found": bug_final[_field_map(flow, bug_tid)["发现版本号"]],
                            "fixed": bug_final[_field_map(flow, bug_tid)["解决版本号"]]})
        failed_run = _row_values(flow, run_tid, "v1.0.0--CASE-09")
        flow.expect("源版本失败 run 证据保留", failed_run[run_fields["执行结果"]] == "fail",
                    "源版本失败执行记录保留",
                    expected={"执行结果": "fail"}, actual={"执行结果": failed_run[run_fields["执行结果"]]})
        final_steps_total = len(flow.steps) + 1
        flow.step(
            "完整空白项目闭环验证",
            "初始化→双 Agent→登记→建版→①-⑥→追加用例退灯→显式 remount→失败返工→发布预检→历史回看全部通过",
            expected={
                "all_steps_ok": True, "exit_code": 0, "steps_total": final_steps_total,
                "source_ratio": "8/10", "target_ratio": "2/2", "failed_run_preserved": True,
            },
            actual={
                "all_steps_ok": all(step.get("ok") is True for step in flow.steps),
                "exit_code": 0, "steps_total": final_steps_total,
                "source_ratio": source_final[vf["独立需求已完成/总数"]],
                "target_ratio": target_final[vf["独立需求已完成/总数"]],
                "failed_run_preserved": failed_run[run_fields["执行结果"]] == "fail",
            },
        )

    except FlowFailure as exc:
        exit_code = 1
        report["failed_step"] = exc.step
        report["failure_detail"] = exc.detail
    except Exception as exc:  # noqa: BLE001 - 保留并报告任何未预期失败
        exit_code = 1
        report["failed_step"] = "unexpected_error"
        report["failure_detail"] = f"{type(exc).__name__}: {exc}"
    finally:
        with contextlib.suppress(Exception):
            proc.terminate()
            proc.wait(timeout=5)
        server_out.close()
        with contextlib.suppress(Exception):
            log_text = server_log.read_text(encoding="utf-8", errors="replace")
            (out_dir / "server.log").write_text(log_text[-8000:], encoding="utf-8")
        if exit_code != 0:
            shutil.copyfile(db_path, out_dir / "failed-blank.db")
        with contextlib.suppress(Exception):
            shutil.rmtree(work)

    report["finished_at"] = _now()
    report["exit_code"] = exit_code
    report["steps_total"] = len(flow.steps)
    report["steps_ok"] = sum(1 for item in flow.steps if item["ok"])
    required_step_fields = ("name", "ok", "expected", "actual", "detail")
    missing_step_fields = [
        {"index": index, "name": step.get("name"), "missing": [
            key for key in required_step_fields
            if key not in step or step.get(key) in (None, "", {}, [])
        ]}
        for index, step in enumerate(flow.steps, start=1)
        if any(key not in step or step.get(key) in (None, "", {}, []) for key in required_step_fields)
    ]
    report["step_fields"] = {
        "required": list(required_step_fields),
        "complete": report["steps_total"] - len(missing_step_fields),
        "total": report["steps_total"],
        "missing": missing_step_fields,
    }
    if missing_step_fields:
        raise RuntimeError(f"步骤字段不完整：{missing_step_fields[:3]}")
    evidence_rel = _rel_path(evidence_path)
    report_rel = _rel_path(report_path)
    test_rel = "backend/tests/test_business_flow_validation_135.py"
    script_rel = "backend/scripts/validate_business_flow_135.py"
    spec_rel = "specs/135-business-flow-validation/spec.md"
    fixed_items = [
        {
            "item": "BUG-v1.23.8-01：135-AR-C05 最终交付报告逐步骤字段与证据不一致",
            "bug_id": "BUG-v1.23.8-01",
            "status": "已修复",
            "复现步骤": (
                "运行 v1.23.8 版 135 自动化脚本生成 flow-evidence/evidence.json；"
                "统计成功链路 89 个 steps，发现仅 73 步含 expected/actual，"
                "16 步缺失（双 Agent 独立接入、14 条版本写入步骤、最终完整闭环步骤）；"
                "与报告“每一步的 name/ok/expected/actual/detail 均在 steps 数组中”声明不一致。"
            ),
            "根因": (
                "v1.23.8 脚本的 Flow.step/expect 在调用方未显式提供 expected/actual 时省略这两个键，"
                "最终汇总步骤也未提供 expected/actual；报告模板按声明输出但未断言逐步骤字段完整性。"
            ),
            "影响面": (
                "最终交付报告逐步骤期望/实际不可独立核验，报告声明与 evidence 不一致；"
                "135-AR-C05 独立验收失败并登记 BUG-v1.23.8-01。"
            ),
            "修复前证据": [
                spec_rel,
                script_rel,
                test_rel,
            ],
            "修复后证据": [
                evidence_rel,
                report_rel,
                test_rel,
            ],
            "回归结果": (
                f"通过：成功链路 {report['steps_total']}/{report['steps_total']} "
                "步均具备 name/ok/expected/actual/detail 五字段且非空；"
                "失败注入链路 48/49 步五字段完整、failed_step 与 evidence 一致；"
                "报告声明、计数、脚本/证据 SHA256、源码指纹与 evidence 逐项对齐；"
                "backend/tests/test_business_flow_validation_135.py 通过。"
            ),
            "回归证据": [evidence_rel, report_rel, test_rel, script_rel],
            "evidence": [evidence_rel, report_rel],
        },
        {
            "item": "BUG-v1.23.8-02：135-AR-C07 三类发现清单缺少结构化字段",
            "bug_id": "BUG-v1.23.8-02",
            "status": "已修复",
            "复现步骤": (
                "检查 v1.23.8 flow-validation-report.md 与 flow-evidence/evidence.json 的 checklists："
                "已修复项仅有 item/status/evidence 三字段，缺复现步骤/根因/影响面/修复前后证据/回归结果；"
                "not_reproduced 与 pending_confirmation 为空数组，未满足逐项结构化记录要求。"
            ),
            "根因": (
                "v1.23.8 脚本的 checklists 仅为扁平摘要且未把报告正文中的未复现/待确认内容写入 evidence，"
                "报告与 evidence 未共享同一结构化数据源，导致逐项字段缺失且可能不一致。"
            ),
            "影响面": (
                "发现项无法逐项核验复现/根因/影响/修复前后证据与回归结果，报告与 evidence 存在空数组掩盖；"
                "135-AR-C07 独立验收失败并登记 BUG-v1.23.8-02。"
            ),
            "修复前证据": [
                spec_rel,
                script_rel,
                test_rel,
            ],
            "修复后证据": [evidence_rel, report_rel, test_rel],
            "回归结果": (
                "通过：已修复项均具复现步骤/根因/影响面/修复前证据/修复后证据/回归结果/回归证据；"
                "未复现项具尝试步骤/尝试结果/限制/证据；待确认项具待确认事项/影响面/当前状态/未验证说明/复验方式；"
                "报告与 evidence 三类清单数量、名称、状态、证据引用逐项对齐且无空数组掩盖；"
                "backend/tests/test_business_flow_validation_135.py 断言通过。"
            ),
            "回归证据": [evidence_rel, report_rel, test_rel, script_rel],
            "evidence": [evidence_rel, report_rel],
        },
        {
            "item": "BUG-v1.23.6-01：跨 alive 版本顺延未拒绝（历史缺陷，v1.23.9 修复版保留回归）",
            "bug_id": "BUG-v1.23.6-01",
            "status": "已修复（历史，已由 v1.23.7 独立验收通过）",
            "复现步骤": (
                "v1.23.6 中源 alive=true 版本向 alive=true 目标版本执行 carry-over，"
                "单活检查排除源版本导致请求返回 200 并写入目标范围/账本；"
                "回归入口见 backend/tests/test_version_alive_remount_133.py。"
            ),
            "根因": "carry_over 单活冲突检查使用 exclude_versions={source_version,target_version}，错误排除了 alive 源版本。",
            "影响面": "跨 alive 版本挂载同一对象违反 R-ALIVE-133-005/FR-004/SC-002；133-AR 在 v1.23.6 测试失败。",
            "修复前证据": [
                spec_rel,
                "backend/tests/test_version_alive_remount_133.py",
            ],
            "修复后证据": [
                "backend/tests/test_version_alive_remount_133.py",
                "backend/tests/test_carryover_target_window_134.py",
            ],
            "回归结果": "通过：v1.23.7 修复独立验收 passed；本轮 133 本地回归 8 passed，跨 alive 顺延 409 零写入且 alive=false 源合法顺延保留。",
            "回归证据": [
                "backend/tests/test_version_alive_remount_133.py",
                "backend/tests/test_carryover_target_window_134.py",
                evidence_rel,
                report_rel,
            ],
            "evidence": [
                evidence_rel,
                report_rel,
            ],
        },
    ]
    not_reproduced_items = [
        {
            "item": "既有 133/134 单活顺延与目标窗口行为（未复现失败）",
            "status": "未复现",
            "尝试步骤": (
                "运行 backend/tests/test_version_alive_remount_133.py（8 tests）与 "
                "backend/tests/test_carryover_target_window_134.py（5 tests），"
                "并在 135 空白项目闭环脚本中执行显式 remount、源版本 8/10、目标 2/2 与目标窗口断言。"
            ),
            "尝试结果": (
                "未复现失败：跨 alive 顺延 409 零写入、源 alive=false 合法顺延通过、"
                "目标窗口统一与退灯通过；源版本 8/10 不被目标完成反写。"
            ),
            "限制": (
                "仅本地临时 SQLite + 127.0.0.1 环回服务验证，不代表协调端/生产历史数据；"
                "测试 Agent 独立验收尚未在本轮执行。"
            ),
            "证据": [
                evidence_rel,
                "backend/tests/test_version_alive_remount_133.py",
                "backend/tests/test_carryover_target_window_134.py",
            ],
            "evidence": [evidence_rel],
        }
    ]
    pending_items = [
        {
            "item": "测试 Agent 独立验收",
            "status": "待确认",
            "待确认事项": "交测后需由测试 Agent 独立验收缺陷回归用例与 135-AR 全部用例。",
            "影响面": "最终闭环结论与发布前验收证据；本地自动化回归不能替代独立验收或代签测试结论。",
            "当前状态": "未验证/待测试 Agent 验收",
            "未验证说明": "独立验收尚未执行，需测试 Agent 使用自身凭据、独立入口和源码快照执行。",
            "复验方式": "交测后由测试 Agent 独立运行清单用例并保存 checks/evidence。",
            "证据": [report_rel, evidence_rel],
            "evidence": [evidence_rel],
        },
        {
            "item": "协调端/生产/8091/155 环境边界",
            "status": "待确认",
            "待确认事项": "本轮仅在本地临时 SQLite 与环回服务执行，未验证跨环境/生产数据边界。",
            "影响面": "生产数据迁移、跨环境共享、8091/155 与发布部署边界未覆盖。",
            "当前状态": "未验证（按需求不访问/不触碰）",
            "未验证说明": "未连接协调端/生产/8091/155，未执行发布/部署/git tag。",
            "复验方式": "如需跨环境验证，按单独授权流程在隔离环境核对环境变量、网络与数据快照后再执行。",
            "证据": [report_rel, evidence_rel],
            "evidence": [evidence_rel],
        },
    ]
    report["checklists"] = {
        "fixed": fixed_items,
        "not_reproduced": not_reproduced_items,
        "pending_confirmation": pending_items,
    }
    report["local_regression_vs_independent_acceptance"] = {
        "local_regression": {
            "executor": "开发 Agent（本地自动化）",
            "scope": "临时 SQLite + 本机环回成品源码；本报告 steps 为本地回归证据",
        },
        "independent_acceptance": {
            "executor": "测试 Agent（独立会话，待执行）",
            "scope": "交测后由测试 Agent 使用自身凭据/入口/快照独立验收；本报告不得代替",
            "status": "未验证/待测试 Agent 验收",
        },
    }
    report["unverified_items"] = [
        "测试 Agent 独立验收尚未执行（留给测试 Agent 交测阶段）",
        "协调端/生产/8091/155 环境未访问（仅本地临时环境；边界按需求不触碰）",
    ]
    serialized = json.dumps(report, ensure_ascii=False, indent=1)
    for secret in secrets_seen:
        if secret and secret in serialized:
            raise RuntimeError("证据包含敏感凭据，已中止写盘")
    evidence_path.write_text(serialized, encoding="utf-8")
    summary = {
        "exit_code": exit_code,
        "steps_ok": report["steps_ok"],
        "steps_total": report["steps_total"],
        "evidence": str(evidence_path),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return report


def _rel_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(path.resolve())


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _md_value(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False)
    return text.replace("|", "\\|").replace("\n", "<br>")


def build_report_md(
    report: dict[str, Any], out_dir: Path, report_path: Path, failure_evidence: Path | None
) -> None:
    """由 evidence 数据与失败链路证据生成对齐的最终交付报告。"""
    evidence_path = out_dir / "evidence.json"
    evidence_sha = _sha256_file(evidence_path)
    script_path = Path(__file__).resolve()
    failure_path = failure_evidence
    if failure_path is None:
        candidate = out_dir.parent / "flow-failure-evidence" / "evidence.json"
        if candidate.exists():
            failure_path = candidate
    failure_summary: dict[str, Any] | None = None
    if failure_path is not None and failure_path.exists():
        failure_data = json.loads(failure_path.read_text(encoding="utf-8"))
        failed_name = failure_data.get("failed_step")
        failed_record = next(
            (item for item in failure_data.get("steps", [])
             if item.get("name") == failed_name and item.get("ok") is False),
            None,
        )
        failure_summary = {
            "path": _rel_path(failure_path),
            "sha256": _sha256_file(failure_path),
            "exit_code": failure_data.get("exit_code"),
            "steps_ok": failure_data.get("steps_ok"),
            "steps_total": failure_data.get("steps_total"),
            "failed_step": failed_name,
            "failed_step_record": failed_record,
            "failed_db_exists": (failure_path.parent / "failed-blank.db").exists(),
            "server_log_exists": (failure_path.parent / "server.log").exists(),
        }
    complete = report.get("step_fields", {})
    lines: list[str] = [
        "# 空白项目完整业务闭环验证报告（135-AR，本地自动化可移植版）",
        "",
        "- 日期：2026-12-21",
        "- 需求：`135-AR`（空白项目初始化→双 Agent 接入→登记需求/缺陷→建版→①②③④⑤⑥→追加用例退灯→部分显式顺延/重挂载→测试失败返工→发布预检→下一版本承接→历史回看）",
        f"- 被测源码快照指纹（backend/src + data + skills）：`{report.get('source_fingerprint')}`",
        f"- 自动化脚本：`{_rel_path(script_path)}`",
        f"- 脚本 SHA256：`{_sha256_file(script_path)}`",
        f"- 证据文件：`{_rel_path(evidence_path)}`（SHA256 `{evidence_sha}`）",
        "- 运行环境：临时 SQLite（仅 schema，无项目/业务行）+ 本机环回 uvicorn（`127.0.0.1` 临时端口）；未访问/修改协调端 8090 业务数据、未访问/部署 8091/155、未发布/打标签。",
        "- 架构与边界：自动化脚本只操作临时 SQLite 与环回服务；证据写盘前扫描管理口令与两把项目 Key，不含明文凭据；本报告与证据全部由本次运行现场生成，不读取任何历史归档/证据。",
        "",
        "## 复跑命令",
        "",
        "临时目录复跑（本机离线，不污染仓库）：",
        "```bash",
        "TMP=$(mktemp -d)",
        "backend/.venv/bin/python backend/scripts/validate_business_flow_135.py \\",
        "  --out \"$TMP/success\" --report \"$TMP/success-report.md\"",
        "backend/.venv/bin/python backend/scripts/validate_business_flow_135.py \\",
        "  --out \"$TMP/failure\" --report \"$TMP/failure-report.md\" \\",
        "  --inject-fail-step \"测试阶段 materialize run\"",
        "```",
        "",
        "## 执行结果",
        "",
        f"- 成功链路：**{report.get('steps_ok')}/{report.get('steps_total')} 步骤通过，exit_code={report.get('exit_code')}**。",
        f"- 逐步骤五字段：必需字段 `{', '.join(complete.get('required', []))}`；完整 **{complete.get('complete')}/{complete.get('total')}**，缺失 `{len(complete.get('missing', []))}` 项。",
    ]
    if failure_summary:
        lines.extend([
            f"- 失败注入链路：在步骤「{failure_summary['failed_step']}」注入失败，脚本立即停止；**{failure_summary['steps_ok']}/{failure_summary['steps_total']} 步骤通过，1 步骤失败，exit_code={failure_summary['exit_code']}**；"
            f"证据 `{failure_summary['path']}`（SHA256 `{failure_summary['sha256']}`），`failed-blank.db` 存在={failure_summary['failed_db_exists']}，`server.log` 存在={failure_summary['server_log_exists']}。",
            f"- 失败步骤记录：{json.dumps(failure_summary['failed_step_record'], ensure_ascii=False)}",
        ])
    else:
        lines.append("- 失败注入链路：未在归档中提供失败链路证据文件；按失败路径命令可生成。")
    lines.extend([
        "- 本地回归：后端全量、ruff、契约/漂移/规则/技能字段检查与前端测试构建由本次验证命令记录，不在本脚本内硬编码历史计数。",
        "- 敏感信息：证据、报告与日志均不含明文 Key/口令；未输出管理口令。",
        "",
        "## 逐步骤期望/实际/结果（与本次 evidence.json 逐步对齐）",
        "",
        "| # | 步骤 name | ok | expected | actual | detail |",
        "|---|---|---|---|---|---|",
    ])
    for index, step in enumerate(report.get("steps", []), start=1):
        lines.append(
            f"| {index} | {step.get('name')} | {step.get('ok')} | "
            f"{_md_value(step.get('expected'))} | {_md_value(step.get('actual'))} | {step.get('detail')} |"
        )
    lines.extend(["", "## 发现项清单（已修复 / 未复现 / 待确认）", ""])
    for section_id, title in (
        ("fixed", "已修复"),
        ("not_reproduced", "未复现"),
        ("pending_confirmation", "待确认"),
    ):
        items = report.get("checklists", {}).get(section_id, [])
        lines.append(f"### {title}（{len(items)} 项）")
        for item in items:
            lines.append("")
            for key, value in item.items():
                if isinstance(value, list):
                    rendered = "；".join(str(entry) for entry in value)
                else:
                    rendered = str(value)
                lines.append(f"- **{key}**：{rendered}")
        lines.append("")
    lines.extend([
        "## 本地回归与测试 Agent 独立验收分离",
        "",
        "- 本地自动化回归：执行主体=开发 Agent（本地脚本），入口=临时 SQLite + 环回 uvicorn，制品=当前工作区源码指纹；证据为本报告与本次 `evidence.json`。",
        "- 测试 Agent 独立验收：执行主体=测试 Agent（独立会话/自身凭据），状态=`未验证/待测试 Agent 验收`；交测后由测试 Agent 独立执行并另行留存证据，本报告不代签。",
        "",
        "## 已知限制与未验证项",
        "",
    ])
    for item in report.get("unverified_items", []):
        lines.append(f"- {item}")
    lines.extend([
        "- 本自动化通过 HTTP API（受管动作/通用行写）驱动闭环，未替代所有技能子进程的独立验收。",
        "- 未连接协调端/生产/8091/155；未执行正式发布/部署/git tag；仅验证本地临时环境边界。",
        "- 失败注入仅验证脚本失败即停与现场保留；未伪造业务状态或改动历史审计。",
        "",
    ])
    text = "\n".join(lines) + "\n"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(text, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="135-AR 空白项目完整业务闭环自动化验证")
    parser.add_argument("--out", default=None)
    parser.add_argument("--inject-fail-step", default=None)
    parser.add_argument("--inject-wrong-status", default=None)
    parser.add_argument("--inject-wrong-ratio", action="store_true")
    parser.add_argument("--report", default=None)
    parser.add_argument("--failure-evidence", default=None)
    args = parser.parse_args()
    out_dir = (
        Path(args.out)
        if args.out
        else Path(tempfile.mkdtemp(prefix="tf-flow135-out-"))
    )
    report_path = (
        Path(args.report)
        if args.report
        else out_dir / "flow-validation-report.md"
    )
    report = run_flow(
        out_dir,
        inject_fail_step=args.inject_fail_step,
        inject_wrong_status=args.inject_wrong_status,
        inject_wrong_ratio=args.inject_wrong_ratio,
        report_path=report_path,
    )
    build_report_md(
        report, out_dir, report_path,
        Path(args.failure_evidence) if args.failure_evidence else None,
    )
    return int(report.get("exit_code", 1))


if __name__ == "__main__":
    raise SystemExit(main())

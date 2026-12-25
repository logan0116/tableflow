"""v0.8.3 缺陷显现化：技能端到端基座（L2 层）。

此前的“技能测试”只 import 了两个纯函数，从不执行入口。这里起一个真的 uvicorn
（临时库），再用 subprocess 跑技能脚本，等于按用户真实用法调用。

S1：`tf-dev-plan` 在结构合格的规格上必然崩在 `spec_rel` 未定义。
"""

from __future__ import annotations

import contextlib
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


from tableflow import auth
from tableflow.db import connect_write
from tableflow.seed import write_seed

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND = REPO_ROOT / "backend"
SKILLS = REPO_ROOT / "skills"
SPEC_DIR = "specs/042-implement-full-flow"

STAGES = [
    {"value": "todo", "label": "未开始", "tone": "neutral"},
    {"value": "doing", "label": "进行中", "tone": "info"},
    {"value": "done", "label": "完成", "tone": "success"},
    {"value": "failed", "label": "失败", "tone": "danger"},
]
SPEC_STAGES = [
    {"value": "todo", "label": "未开始", "tone": "neutral"},
    {"value": "doing", "label": "进行中", "tone": "info"},
    {"value": "done", "label": "完成", "tone": "success"},
    {"value": "na", "label": "不适用", "tone": "neutral"},
]
ACCEPT = [
    {"value": "pending", "label": "未验收", "tone": "neutral"},
    {"value": "accepted", "label": "已验收", "tone": "success"},
    {"value": "rejected", "label": "未通过", "tone": "danger"},
    {"value": "dropped", "label": "已放弃", "tone": "neutral"},
]
PUBLISH = [
    {"value": "planned", "label": "计划中", "tone": "info"},
    {"value": "released", "label": "已发布", "tone": "success"},
    {"value": "dropped", "label": "已终止", "tone": "neutral"},
]
REGRESS = [
    {"value": "todo", "label": "未合入", "tone": "neutral"},
    {"value": "doing", "label": "已合入待验", "tone": "info"},
    {"value": "passed", "label": "通过", "tone": "success"},
    {"value": "failed", "label": "不通过", "tone": "danger"},
]
RUN_STATE = [
    {"value": "todo", "label": "未执行", "tone": "neutral"},
    {"value": "done", "label": "已执行", "tone": "success"},
]
RUN_RESULT = [
    {"value": "pass", "label": "通过", "tone": "success"},
    {"value": "fail", "label": "失败", "tone": "danger"},
    {"value": "blocked", "label": "阻塞", "tone": "warning"},
    {"value": "skip", "label": "不执行", "tone": "neutral"},
]
NODE_NAMES = ("版本需求设计", "测试设计", "开发", "开发验收", "测试", "测试验收")
SPEC_STAGE_NAMES = (
    "speckit-constitution状态",
    "speckit-specify状态",
    "speckit-clarify状态",
    "speckit-analyze状态",
    "speckit-checklist状态",
)

VERSION = "v0.8.3"
PROJECT = "p083e2e"
SPEC_ID = "042-AR"


def _field(fid, name, type_, options, order):
    return {"id": fid, "name": name, "type": type_, "options": options, "order": order, "visible": 1}


def skill_board(*, version_status: str = "planned", indep_accept: str = "pending",
                version_indep: list[str] | None = None, version_dep: list[str] | None = None,
                version_runs: list[str] | None = None, versions: list[dict] | None = None,
                deps: list[dict] | None = None, runs: list[dict] | None = None,
                cases: list[dict] | None = None, version_id: str = VERSION,
                spec_dir: str = SPEC_DIR, bugs: list[dict] | None = None,
                version_bugs: list[str] | None = None,
                version_case_list: list[str] | None = None):
    """技能可用的最小看板：表名必须与 board 契约一致（技能按名称解析）。"""
    ver_values = {
        "v-version": version_id,
        "v-status": version_status,
        **{f"v-node-{i}": "todo" for i in range(6)},
        "v-indep": list(version_indep if version_indep is not None else [SPEC_ID]),
        "v-dep": list(version_dep or []),
        "v-runs": list(version_runs or []),
        "v-case-list": list(version_case_list or []),
        "v-bug": list(version_bugs or []),
    }
    return {
        "projects": [
            {
                "id": PROJECT,
                "name": "083 技能 e2e",
                "tables": [
                    {
                        "id": "t-ver",
                        "name": "版本管理",
                        "order": 1,
                        "fields": [
                            _field("v-version", "版本号", "text", None, 1),
                            _field("v-status", "发布状态", "enum", PUBLISH, 2),
                            *[_field(f"v-node-{i}", name, "enum", STAGES, i + 3) for i, name in enumerate(NODE_NAMES)],
                            _field("v-indep", "独立需求管理", "relation", {"table_id": "t-indep"}, 9),
                            _field("v-dep", "依赖需求管理", "relation", {"table_id": "t-dep"}, 10),
                            _field("v-runs", "测试用例", "relation", {"table_id": "t-run"}, 11),
                            _field("v-bug", "关联的已知bug", "relation", {"table_id": "t-bug"}, 12),
                            _field("v-found", "本版发现", "relation", {"table_id": "t-bug"}, 13),
                            _field("v-found-count", "本版发现数", "computed", {"kind": "count", "source": "v-found"}, 16),
                            _field("v-case-list", "用例清单", "relation", {"table_id": "t-case"}, 14),
                            _field("v-test-version", "测试版本号", "text", None, 15),
                        ],
                        "rows": versions or [{"id": version_id, "values": ver_values}],
                    },
                    {
                        "id": "t-indep",
                        "name": "独立规格需求",
                        "order": 2,
                        "fields": [
                            _field("i-id", "编号", "text", None, 1),
                            _field("i-clause", "条款", "text", None, 2),
                            _field("i-dir", "规格目录", "text", None, 3),
                            _field("i-scen", "场景数", "number", None, 4),
                            _field("i-accept", "验收状态", "enum", ACCEPT, 5),
                            _field("i-constitution", "宪法版本", "text", None, 6),
                            *[_field(f"i-stage-{i}", name, "enum", SPEC_STAGES, i + 7)
                              for i, name in enumerate(SPEC_STAGE_NAMES)],
                            _field("i-evidence", "阶段证据", "text", None, 12),
                            _field("i-plan", "speckit-plan状态", "enum", SPEC_STAGES, 13),
                            _field("i-task", "speckit-task状态", "enum", SPEC_STAGES, 14),
                            _field("i-implement", "speckit-implement状态", "enum", SPEC_STAGES, 15),
                        ],
                        "rows": [
                            {
                                "id": SPEC_ID,
                                "values": {
                                    "i-id": SPEC_ID,
                                    "i-clause": "US1-US4",
                                    "i-dir": spec_dir,
                                    "i-scen": 13,
                                    "i-accept": indep_accept,
                                    "i-constitution": "",
                                    "i-evidence": "",
                                    **{f"i-stage-{i}": "todo" for i in range(5)},
                                    "i-plan": "todo", "i-task": "todo", "i-implement": "todo",
                                },
                            }
                        ],
                    },
                    {
                        "id": "t-dep",
                        "name": "依赖变更需求",
                        "order": 3,
                        "fields": [
                            _field("d-id", "编号", "text", None, 1),
                            _field("d-clause", "条款", "text", None, 2),
                            _field("d-specs", "关联的独立规格需求", "relation", {"table_id": "t-indep"}, 3),
                            _field("d-regress", "回归状态", "enum", REGRESS, 4),
                            _field("d-evidence", "证据", "text", None, 5),
                            _field("d-rest", "剩余事项", "text", None, 6),
                        ],
                        "rows": deps or [],
                    },
                    {
                        "id": "t-run",
                        "name": "用例执行情况",
                        "order": 4,
                        "fields": [
                            _field("r-id", "执行编号", "text", None, 1),
                            _field("r-case-no", "用例号", "text", None, 2),
                            _field("r-case", "用例", "relation", {"table_id": "t-case"}, 3),
                            _field("r-state", "执行状态", "enum", RUN_STATE, 4),
                            _field("r-result", "执行结果", "enum", RUN_RESULT, 5),
                            _field("r-waived", "放行标记", "enum", [
                                {"value": "none", "label": "未放行", "tone": "neutral"},
                                {"value": "waived", "label": "已放行", "tone": "warning"},
                            ], 6),
                            _field("r-note", "备注", "text", None, 7),
                            _field("r-evidence", "证据", "text", None, 8),
                        ],
                        "rows": runs or [],
                    },
                    {
                        "id": "t-bug",
                        "name": "缺陷",
                        "order": 6,
                        "fields": [
                            _field("b-id", "编号", "text", None, 1),
                            _field("b-title", "标题", "text", None, 2),
                            _field("b-status", "状态", "enum", [
                                {"value": "open", "label": "待修", "tone": "danger"},
                                {"value": "fixing", "label": "修复中", "tone": "info"},
                                {"value": "verifying", "label": "已修待验", "tone": "info"},
                                {"value": "closed", "label": "已关闭", "tone": "success"},
                            ], 2),
                            _field("b-evidence", "证据", "text", None, 3),
                            _field("b-rest", "剩余事项", "text", None, 4),
                            _field("b-found", "发现版本号", "relation", {"table_id": "t-ver"}, 5),
                            _field("b-severity", "严重度", "enum", [
                                {"value": "blocker", "label": "阻断", "tone": "danger"},
                                {"value": "critical", "label": "严重", "tone": "danger"},
                                {"value": "major", "label": "一般", "tone": "warning"},
                                {"value": "minor", "label": "轻微", "tone": "neutral"},
                            ], 6),
                            _field("b-source", "来源", "enum", [
                                {"value": "test", "label": "测试发现", "tone": "neutral"},
                                {"value": "manual", "label": "手工登记", "tone": "info"},
                            ], 7),
                            _field("b-cases", "关联用例", "relation", {"table_id": "t-case"}, 8),
                            _field("b-specs", "关联规格", "relation", {"table_id": "t-indep"}, 9),
                            _field("b-fixed-ver", "解决版本号", "relation", {"table_id": "t-ver"}, 10),
                            _field("b-unit", "单测结果", "enum", [
                                {"value": "pass", "label": "通过", "tone": "success"},
                                {"value": "fail", "label": "未通过", "tone": "danger"},
                                {"value": "na", "label": "不可测", "tone": "neutral"},
                            ], 11),
                        ],
                        "rows": bugs or [],
                    },
                    {
                        "id": "t-case",
                        "name": "测试用例",
                        "order": 5,
                        "fields": [
                            _field("c-id", "用例号", "text", None, 1),
                            _field("c-spec", "来源独立需求", "relation", {"table_id": "t-indep"}, 2),
                            _field("c-dep", "来源依赖需求", "relation", {"table_id": "t-dep"}, 8),
                            _field("c-bug", "来源bug", "relation", {"table_id": "t-bug"}, 9),
                            _field("c-name", "用例名", "text", None, 3),
                            _field("c-pre", "前置条件", "text", None, 4),
                            _field("c-steps", "操作步骤", "text", None, 5),
                            _field("c-expect", "预期结果", "text", None, 6),
                            _field("c-priority", "优先级", "enum", [
                                {"value": "P0", "label": "P0", "tone": "danger"},
                                {"value": "P1", "label": "P1", "tone": "warning"},
                                {"value": "P2", "label": "P2", "tone": "neutral"},
                            ], 7),
                        ],
                        "rows": cases or [],
                    },
                ],
            }
        ]
    }


def _free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _wait_ready(port: int, timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    url = f"http://127.0.0.1:{port}/api/projects"
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as resp:  # noqa: S310 - 本机回环
                if resp.status == 200:
                    return
        except (urllib.error.URLError, OSError):
            time.sleep(0.1)
    raise RuntimeError(f"服务端 {url} 未在 {timeout}s 内就绪")


_BOARD_KEYS: dict[str, str] = {}


def board_key(base: str) -> str:
    return _BOARD_KEYS[base]


@contextlib.contextmanager
def running_board(data: dict, tmp_path: Path, *, recompute: bool = False):
    """起一个真的 uvicorn（临时库），yield base_url。"""
    db = tmp_path / "e2e.db"
    write_seed(db, data)
    projects = data.get("projects") or []
    project_id = projects[0]["id"] if projects else PROJECT
    conn = connect_write(db)
    try:
        _record, raw = auth.issue_key(
            conn, "agent-tf-role", subject_id="agent-tf-role",
            project_id=project_id, scope=["init", "work", "delivery"],
        )
        conn.commit()
    finally:
        conn.close()
    port = _free_port()
    env = {
        **os.environ,
        "TABLEFLOW_DB": str(db),
        "PYTHONPATH": str(BACKEND / "src"),
        "PYTHONUNBUFFERED": "1",
    }
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "tableflow.app:app",
         "--host", "127.0.0.1", "--port", str(port), "--log-level", "error"],
        cwd=str(BACKEND), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    base = f"http://127.0.0.1:{port}"
    _BOARD_KEYS[base] = raw
    try:
        _wait_ready(port)
        if recompute:
            import urllib.request
            for table_id in ("t-ver", "t-run"):
                req = urllib.request.Request(
                    f"{base}/api/agent/tables/{table_id}/recompute", data=b"{}",
                    method="POST", headers={"X-API-Key": raw, "Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    assert resp.status == 200
        yield base, db
    finally:
        _BOARD_KEYS.pop(base, None)
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:  # pragma: no cover - 清理兜底
            proc.kill()


def run_skill(name: str, args: list[str], *, base: str, timeout: float = 120.0):
    """按用户用法跑技能脚本，返回 (退出码, 报告 dict | None, 原始输出)。"""
    script = SKILLS / name / "scripts" / f"{name.replace('-', '_')}.py"
    env = {
        **os.environ,
        "TF_BASE": base,
        "TF_PROJECT": PROJECT,
        "TF_ORIGIN": "agent",
        "TF_AGENT": "agent-tf-role",
    }
    if not env.get("TF_API_KEY") and base in _BOARD_KEYS:
        env["TF_API_KEY"] = _BOARD_KEYS[base]
    proc = subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True, text=True, env=env, timeout=timeout, cwd=str(REPO_ROOT),
    )
    raw = (proc.stdout or "") + (proc.stderr or "")
    report = None
    start = (proc.stdout or "").find("{")
    if start >= 0:
        try:
            report = json.loads(proc.stdout[start:])
        except json.JSONDecodeError:
            report = None
    return proc.returncode, report, raw


def test_s1_dev_plan_runs_on_real_spec(tmp_path) -> None:
    """用结构合格的 042 规格推进第一个节点，应当成功。"""
    with running_board(skill_board(), tmp_path) as (base, _db):
        code, report, raw = run_skill(
            "tf-dev-plan",
            ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--apply"],
            base=base,
        )
        assert code == 0, f"tf-dev-plan 未完成：\n{raw[-3000:]}"
        assert report and report["result"] == "success"


def _row(db: Path, table_id: str, row_id: str) -> dict:
    import sqlite3

    conn = sqlite3.connect(db)
    try:
        cur = conn.execute(
            "SELECT data FROM row_records WHERE table_id = ? AND id = ?", (table_id, row_id)
        )
        row = cur.fetchone()
    finally:
        conn.close()
    return json.loads(row[0]) if row else {}


def test_s5_apply_with_dry_run_writes_nothing(tmp_path) -> None:
    """`--apply --dry-run` 按契约只能只读：库里的版本范围与验收状态都不得变化。"""
    with running_board(skill_board(), tmp_path) as (base, db):
        before_ver = _row(db, "t-ver", VERSION)
        before_indep = _row(db, "t-indep", SPEC_ID)
        assert before_ver["v-indep"] == [SPEC_ID]
        assert before_indep["i-accept"] == "pending"

        code, report, raw = run_skill(
            "tf-lifecycle",
            ["--version", VERSION, "--action", "drop", "--spec", SPEC_ID,
             "--reason", "083 复现用", "--apply", "--dry-run"],
            base=base,
        )

        after_ver = _row(db, "t-ver", VERSION)
        after_indep = _row(db, "t-indep", SPEC_ID)
        assert after_ver["v-indep"] == [SPEC_ID], f"dry-run 摘掉了版本关联：{after_ver['v-indep']}\n{raw[-1500:]}"
        assert after_indep["i-accept"] == "pending", f"dry-run 改了验收状态：{after_indep['i-accept']}\n{raw[-1500:]}"
        assert code == 0, raw[-1500:]


def test_s4_regression_only_version_requires_work(tmp_path) -> None:
    """055：只收录执行记录、不挂需求或缺陷的版本不能推进需求设计。"""
    run_id = "v0.8.3--042-US1-AS1"
    data = skill_board(
        version_indep=[],
        version_runs=[run_id],
        runs=[{"id": run_id, "values": {"r-id": run_id, "r-case-no": "042-US1-AS1"}}],
        cases=[{"id": "042-US1-AS1", "values": {"c-id": "042-US1-AS1", "c-spec": [SPEC_ID]}}],
    )
    with running_board(data, tmp_path) as (base, _db):
        code, report, raw = run_skill(
            "tf-dev-plan", ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--apply"], base=base,
        )
        assert code != 0
        assert "版本范围未确定" in raw


def test_s4b_dep_only_version_proceeds(tmp_path) -> None:
    """版本只挂依赖需求时，开发节点也应可推进。"""
    dep_id = "DEP-083"
    nodes = {f"v-node-{i}": ("done" if i < 2 else "todo") for i in range(6)}
    version = {"id": VERSION, "values": {
        "v-version": VERSION, "v-status": "planned", **nodes,
        "v-indep": [], "v-dep": [dep_id], "v-runs": [],
    }}
    data = skill_board(
        versions=[version],
        version_dep=[dep_id],
        deps=[{"id": dep_id, "values": {
            "d-id": dep_id, "d-clause": "US1", "d-specs": [SPEC_ID], "d-regress": "todo",
        }}],
    )
    with running_board(data, tmp_path) as (base, _db):
        code, report, raw = run_skill(
            "tf-dev-implement",
            ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--apply",
             "--test-cmd", "true", "--plan-only"],
            base=base,
        )
        assert code == 0, f"只有依赖需求的版本被拒：\n{raw[-2000:]}"


def test_b7_cleanup_works_without_run_in_scope(tmp_path) -> None:
    """同一需求挂在两个版本时，cleanup 应当能真正执行去重。"""
    def ver(vid):
        return {"id": vid, "values": {
            "v-version": vid, "v-status": "planned",
            **{f"v-node-{i}": "todo" for i in range(6)},
            "v-indep": [SPEC_ID], "v-dep": [], "v-runs": [],
        }}

    data = skill_board(versions=[ver("v0.8.3"), ver("v0.8.4")])
    with running_board(data, tmp_path) as (base, db):
        code, report, raw = run_skill(
            "tf-lifecycle",
            ["--version", "v0.8.4", "--action", "cleanup", "--apply"], base=base,
        )
        assert code == 0, f"cleanup 被前置检查挡住：\n{raw[-2000:]}"
        assert _row(db, "t-ver", "v0.8.4")["v-indep"] == [], "重复挂载没有被摘除"


def test_s3_skeleton_plan_is_not_done(tmp_path) -> None:
    """只有骨架的 plan.md 不能算完成的设计。"""
    repo = tmp_path / "repo"
    spec_dir = repo / "specs" / "099-dummy"
    spec_dir.mkdir(parents=True)
    (spec_dir / "spec.md").write_text(
        (REPO_ROOT / "specs/042-implement-full-flow/spec.md").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    nodes = {f"v-node-{i}": ("done" if i < 2 else "todo") for i in range(6)}
    version = {"id": VERSION, "values": {
        "v-version": VERSION, "v-status": "planned", **nodes,
        "v-indep": [SPEC_ID], "v-dep": [], "v-runs": [],
    }}
    data = skill_board(versions=[version], spec_dir="specs/099-dummy")
    with running_board(data, tmp_path) as (base, db):
        _code, _rep, raw = run_skill(
            "tf-dev-implement",
            ["--version", VERSION, "--repo-root", str(repo), "--apply", "--test-cmd", "true"],
            base=base,
        )
        values = _row(db, "t-indep", SPEC_ID)
        assert values["i-plan"] != "done", (
            f"骨架被当成完成的设计（plan={values['i-plan']}）：\n{raw[-1200:]}"
        )


def test_s6_semver_version_derives_cases(tmp_path) -> None:
    """087：测试设计把已有场景用例写入版本用例清单（不再派生case、不建run）。"""
    case_id = "042-US1-AS1"
    data = skill_board(
        cases=[{"id": case_id, "values": {
            "c-id": case_id, "c-name": "已有场景用例", "c-spec": [SPEC_ID],
        }}],
    )
    data["projects"][0]["tables"][0]["rows"][0]["values"]["v-node-0"] = "done"
    with running_board(data, tmp_path) as (base, db):
        code, report, raw = run_skill(
            "tf-test-plan",
            ["--version", VERSION, "--link-case", case_id,
             "--repo-root", str(REPO_ROOT), "--apply"],
            base=base,
        )
        assert code == 0, raw[-1500:]
        row = _row(db, "t-ver", VERSION)
        assert row["v-case-list"] == [case_id]
        assert row["v-node-1"] == "done"
        assert not row.get("v-runs")
        assert report.get("counts", {}).get("new_cases") == 1


def test_s6_non_semver_version_is_rejected(tmp_path) -> None:
    """087：版本用例清单不再受run的semver命名约束；BUG-v1.23.39-01：无显式选例不再阻断②。"""
    version_id = "4.0.0_001"
    nodes = {f"v-node-{i}": ("done" if i < 1 else "todo") for i in range(6)}
    version = {"id": version_id, "values": {
        "v-version": version_id, "v-status": "planned", **nodes,
        "v-indep": [SPEC_ID], "v-dep": [], "v-runs": [], "v-case-list": [],
    }}
    data = skill_board(versions=[version], version_id=version_id)
    with running_board(data, tmp_path) as (base, _db):
        code, _rep, raw = run_skill(
            "tf-test-plan",
            ["--version", version_id, "--repo-root", str(REPO_ROOT), "--apply"],
            base=base,
        )
        assert code == 0, raw[-1500:]
        assert _row(_db, "t-ver", version_id)["v-case-list"] == []


def test_s2_implement_keeps_plan_task_evidence(tmp_path) -> None:
    """一次开发推进里写的三份阶段证据必须同时留存。"""
    # 用临时仓库：真仓库的 042 plan.md 还是骨架，按新口径不能判完成。
    repo = tmp_path / "repo"
    spec_dir = repo / "specs" / "042-implement-full-flow"
    spec_dir.mkdir(parents=True)
    src = REPO_ROOT / "specs" / "042-implement-full-flow"
    for name, clean in (
        ("spec.md", lambda text: text),
        ("plan.md", lambda text: text.replace("（待补）", "见实现")),
        ("tasks.md", lambda text: text.replace("- [ ]", "- [x]")),
    ):
        (spec_dir / name).write_text(clean((src / name).read_text(encoding="utf-8")), encoding="utf-8")

    nodes = {f"v-node-{i}": ("done" if i < 2 else "todo") for i in range(6)}
    version = {"id": VERSION, "values": {
        "v-version": VERSION, "v-status": "planned", **nodes,
        "v-indep": [SPEC_ID], "v-dep": [], "v-runs": [],
    }}
    data = skill_board(versions=[version])
    with running_board(data, tmp_path) as (base, db):
        code, _rep, raw = run_skill(
            "tf-dev-implement",
            ["--version", VERSION, "--repo-root", str(repo), "--apply", "--test-cmd", "true"],
            base=base,
        )
        evidence = (_row(db, "t-indep", SPEC_ID) or {}).get("i-evidence") or ""
        assert code == 0, f"开发推进未完成：\n{raw[-1500:]}"
        for key in ("plan=", "task=", "implement="):
            assert key in evidence, f"阶段证据缺 {key}：当前为 {evidence!r}"


def test_s6_numbered_scenario_prefix_parsed(tmp_path) -> None:
    """087：旧spec派生入口已删除；BUG-v1.23.39-01：需求无显式选例不自动派生也不阻断。"""
    data = skill_board()
    data["projects"][0]["tables"][0]["rows"][0]["values"]["v-node-0"] = "done"
    with running_board(data, tmp_path) as (base, db):
        code, _rep, raw = run_skill(
            "tf-test-plan",
            ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--apply"],
            base=base,
        )
        assert code == 0, raw[-1500:]
        import sqlite3

        conn = sqlite3.connect(db)
        try:
            count = conn.execute(
                "SELECT COUNT(*) FROM row_records WHERE table_id = 't-case'"
            ).fetchone()[0]
        finally:
            conn.close()
        assert count == 0


def _post_drop(base: str, table: str, row: str, body: dict):
    import urllib.error
    import urllib.request

    req = urllib.request.Request(
        f"{base}/api/agent/tables/{table}/rows/{row}/drop",
        data=json.dumps(body, ensure_ascii=False).encode(), method="POST",
    )
    req.add_header("Content-Type", "application/json")
    req.add_header("X-API-Key", board_key(base))
    req.add_header("X-Agent-Id", "agent-test")
    req.add_header("X-Origin", "human-request")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}")


def test_b4_drop_is_atomic_single_request(tmp_path) -> None:
    """放弃是后端一个原子动作：一次请求完成摘关系 + 置 dropped。"""
    with running_board(skill_board(), tmp_path) as (base, db):
        code, payload = _post_drop(base, "t-indep", SPEC_ID,
                                   {"reason": "083 复现用", "at": "2026-11-24T10:00:00+08:00"})
        assert code == 200, payload
        assert _row(db, "t-ver", VERSION)["v-indep"] == []
        assert _row(db, "t-indep", SPEC_ID)["i-accept"] == "dropped"


def test_b4_released_holder_blocks_drop_without_side_effects(tmp_path) -> None:
    """已发布版本仍持有时拒绝，且版本关系与验收状态都不变。"""
    data = skill_board(version_status="released")
    with running_board(data, tmp_path) as (base, db):
        code, payload = _post_drop(base, "t-indep", SPEC_ID,
                                   {"reason": "083 复现用", "at": "2026-11-24T10:00:00+08:00"})
        assert code == 400, payload
        assert "已发布" in payload.get("error", "")
        assert _row(db, "t-ver", VERSION)["v-indep"] == [SPEC_ID], "拒绝后关系被改了"
        assert _row(db, "t-indep", SPEC_ID)["i-accept"] == "pending", "拒绝后状态被改了"


def test_b4_skill_drop_uses_atomic_api(tmp_path) -> None:
    """tf-lifecycle drop 走原子接口：一次成功，版本关系与状态同时变化。"""
    with running_board(skill_board(), tmp_path) as (base, db):
        code, _rep, raw = run_skill(
            "tf-lifecycle",
            ["--version", VERSION, "--action", "drop", "--spec", SPEC_ID,
             "--reason", "083 复现用", "--apply"],
            base=base,
        )
        assert code == 0, f"drop 未完成：\n{raw[-1500:]}"
        assert _row(db, "t-ver", VERSION)["v-indep"] == []
        assert _row(db, "t-indep", SPEC_ID)["i-accept"] == "dropped"


def _rows(db: Path, table_id: str) -> dict[str, dict]:
    import sqlite3

    conn = sqlite3.connect(db)
    try:
        rows = conn.execute(
            "SELECT id, data FROM row_records WHERE table_id = ?", (table_id,)
        ).fetchall()
    finally:
        conn.close()
    return {row[0]: json.loads(row[1]) for row in rows}


def _rejected_board(tmp_path: Path, *, run_result: str = "fail",
                    failed_dep: bool = False):
    run_id = f"{VERSION}--042-US1-AS1"
    nodes = {f"v-node-{i}": ("done" if i < 5 else "todo") for i in range(6)}
    version = {"id": VERSION, "values": {
        "v-version": VERSION, "v-status": "planned", **nodes,
        "v-indep": [SPEC_ID], "v-dep": ["DEP-01"] if failed_dep else [],
        "v-runs": [run_id], "v-bug": [],
    }}
    data = skill_board(
        versions=[version],
        runs=[{"id": run_id, "values": {
            "r-id": run_id, "r-case-no": "042-US1-AS1", "r-case": ["042-US1-AS1"],
            "r-state": "done", "r-result": run_result,
            "r-note": "列表在关键字段为空时没有刷新",
            "r-evidence": ".tmp-shots/083/run1.png",
        }}],
        cases=[{"id": "042-US1-AS1", "values": {
            "c-id": "042-US1-AS1", "c-name": "关键字段为空时列表刷新",
            "c-spec": [SPEC_ID],
        }}],
        deps=([{"id": "DEP-01", "values": {
            "d-id": "DEP-01", "d-clause": "空集合刷新",
            "d-specs": [SPEC_ID], "d-regress": "failed",
            "d-rest": "等待修复后复测",
        }}] if failed_dep else []),
    )
    return data


def test_044_rejection_writes_failed_and_returns_confirmation(tmp_path) -> None:
    """092：验收不通过先写 failed，并返回失败用例bug确认单（未确认不写bug）。"""
    with running_board(_rejected_board(tmp_path), tmp_path) as (base, db):
        code, rep, raw = run_skill(
            "tf-test-check", ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--apply"],
            base=base,
        )
        assert code != 0, f"有失败执行记录却通过了验收：\n{raw[-1200:]}"
        assert _row(db, "t-ver", VERSION)["v-node-5"] == "failed"
        assert _rows(db, "t-bug") == {}, "未确认前不能写bug"
        assert rep and rep.get("bug_confirmation_id"), raw[-1200:]
        confirmation = rep.get("bug_confirmation") or []
        assert len(confirmation) == 1
        assert confirmation[0]["source"] == "test"
        assert confirmation[0]["found_version"] == VERSION
        assert "042-US1-AS1" in confirmation[0]["title"]


def test_044_confirm_registers_one_bug_per_failed_run(tmp_path) -> None:
    """092：用户确认后由tf-register登记；一条失败run对应一条bug。"""
    with running_board(_rejected_board(tmp_path), tmp_path) as (base, db):
        first = run_skill(
            "tf-test-check", ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--apply"],
            base=base,
        )
        assert first[0] != 0
        cid = first[1]["bug_confirmation_id"]
        second = run_skill(
            "tf-test-check",
            ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--apply", "--confirm", cid],
            base=base,
        )
        assert second[0] != 0, "测试验收仍未通过（bug只是登记）"
        assert second[1].get("bugs_registered")
        bugs = _rows(db, "t-bug")
        assert len(bugs) == 1, bugs
        (bug_id, values), = bugs.items()
        assert "042-US1-AS1" in values["b-title"] and "测试未通过" in values["b-title"]
        assert values["b-severity"] == "major"
        assert values["b-source"] == "test"
        assert values["b-cases"] == ["042-US1-AS1"]
        assert values["b-found"] == [VERSION]
        evidence = values["b-evidence"]
        assert "执行结果=fail" in evidence
        assert "备注=列表在关键字段为空时没有刷新" in evidence
        assert "证据=.tmp-shots/083/run1.png" in evidence
        assert _row(db, "t-ver", VERSION)["v-node-5"] == "failed"


def test_044_passing_acceptance_registers_nothing(tmp_path) -> None:
    """判定通过时不建缺陷，也不产生bug确认单。"""
    with running_board(_rejected_board(tmp_path, run_result="pass"), tmp_path) as (base, db):
        code, rep, raw = run_skill(
            "tf-test-check", ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--apply"],
            base=base,
        )
        assert code == 0, raw[-800:]
        assert _rows(db, "t-bug") == {}
        assert not rep.get("bug_confirmation_id")
        assert _row(db, "t-ver", VERSION)["v-node-5"] == "done"


def test_044_severity_can_be_overridden(tmp_path) -> None:
    """bug候选严重度可由参数覆盖，确认后写入tf-register。"""
    with running_board(_rejected_board(tmp_path), tmp_path) as (base, db):
        first = run_skill(
            "tf-test-check",
            ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--apply",
             "--severity", "critical"],
            base=base,
        )
        assert first[0] != 0
        cid = first[1]["bug_confirmation_id"]
        run_skill(
            "tf-test-check",
            ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--apply",
             "--severity", "critical", "--confirm", cid],
            base=base,
        )
        (bug_id, values), = _rows(db, "t-bug").items()
        assert values["b-severity"] == "critical"


def test_044_change_regression_not_bug_and_not_blocking(tmp_path) -> None:
    """092：不再读依赖需求/缺陷旁证，变更回归未通过不自动登记bug、不阻断验收。"""
    with running_board(_rejected_board(tmp_path, run_result="pass", failed_dep=True), tmp_path) as (base, db):
        code, rep, raw = run_skill(
            "tf-test-check", ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--apply"],
            base=base,
        )
        assert code == 0, raw[-1200:]
        assert _rows(db, "t-bug") == {}
        assert not rep.get("bug_confirmation_id")
        assert _row(db, "t-ver", VERSION)["v-node-5"] == "done"


def test_044_three_failures_make_three_bugs(tmp_path) -> None:
    """092：三条完成但未通过的用例各生成一条bug候选，确认后分别登记并复用各自用例。"""
    run_ids = [f"{VERSION}--042-US1-AS{i}" for i in range(1, 4)]
    version = {"id": VERSION, "values": {
        "v-version": VERSION, "v-status": "planned",
        **{f"v-node-{i}": ("done" if i < 5 else "todo") for i in range(6)},
        "v-indep": [SPEC_ID], "v-dep": [], "v-runs": run_ids, "v-bug": [],
    }}
    runs = [
        {"id": run_id, "values": {
            "r-id": run_id, "r-case-no": run_id.split("--", 1)[1],
            "r-case": [run_id.split("--", 1)[1]],
            "r-state": "done", "r-result": "fail", "r-note": "断言失败",
        }}
        for run_id in run_ids
    ]
    cases = [
        {"id": run_id.split("--", 1)[1], "values": {
            "c-id": run_id.split("--", 1)[1], "c-name": f"用例{i}",
            "c-spec": [SPEC_ID],
        }}
        for i, run_id in enumerate(run_ids, 1)
    ]
    with running_board(skill_board(versions=[version], runs=runs, cases=cases), tmp_path) as (base, db):
        first = run_skill(
            "tf-test-check", ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--apply"],
            base=base,
        )
        assert first[0] != 0
        cid = first[1]["bug_confirmation_id"]
        assert len(first[1]["bug_confirmation"]) == 3
        second = run_skill(
            "tf-test-check",
            ["--version", VERSION, "--repo-root", str(REPO_ROOT), "--apply", "--confirm", cid],
            base=base,
        )
        assert second[0] != 0
        bugs = _rows(db, "t-bug")
        assert len(bugs) == 3, bugs
        assert sorted(v["b-cases"][0] for v in bugs.values()) == [
            "042-US1-AS1", "042-US1-AS2", "042-US1-AS3"
        ]
        for values in bugs.values():
            assert values["b-source"] == "test"
            assert values["b-evidence"].count("执行结果=fail") == 1

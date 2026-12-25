"""135-AR：真正空白项目完整业务闭环自动化、失败保留现场与脱敏证据。"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "backend" / "scripts" / "validate_business_flow_135.py"


def _run(out_dir: Path, *extra: str):
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--out", str(out_dir), *extra],
        cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=180,
    )
    evidence_file = out_dir / "evidence.json"
    evidence = json.loads(evidence_file.read_text(encoding="utf-8")) if evidence_file.exists() else None
    return proc, evidence


def test_135_blank_project_closed_loop_and_sanitized_evidence(tmp_path):
    out = tmp_path / "flow-evidence"
    failure_out = tmp_path / "flow-failure-evidence"
    fail_proc, failure_evidence = _run(
        failure_out, "--inject-fail-step", "测试阶段 materialize run"
    )
    assert fail_proc.returncode == 1
    report_path = tmp_path / "flow-validation-report.md"
    proc, evidence = _run(out, "--report", str(report_path))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert evidence is not None
    assert evidence["exit_code"] == 0
    assert evidence["steps_ok"] == evidence["steps_total"] >= 80
    assert all(step["ok"] for step in evidence["steps"])
    assert evidence["source_fingerprint"]
    assert evidence["environment"]["coordination_or_production_touched"] is False
    assert evidence["environment"]["release_or_deploy"] is False
    assert evidence["local_regression_vs_independent_acceptance"]["independent_acceptance"]["status"] == "未验证/待测试 Agent 验收"
    required_fields = {"name", "ok", "expected", "actual", "detail"}
    for step in evidence["steps"] + failure_evidence["steps"]:
        assert required_fields <= set(step), step
        assert step["name"] and step["detail"]
        assert step["expected"] not in (None, "", {}, [])
        assert step["actual"] not in (None, "", {}, [])
        assert isinstance(step["ok"], bool)
    assert evidence["step_fields"]["complete"] == evidence["steps_total"] >= 100
    assert evidence["step_fields"]["missing"] == []
    assert failure_evidence["step_fields"]["complete"] == failure_evidence["steps_total"] == 49
    names = [step["name"] for step in evidence["steps"]]
    assert "空白项目初始化" in names
    assert "六张业务表新建且无预置业务行" in names
    assert "④前追加用例由服务端自动退灯" in names
    assert "源版本原计划保留10项、完成率8/10" in names
    assert "未重挂阶段：源版本逐项开发完成与测试结论停用区分" in names
    assert "只重挂1项阶段：源版本逐项开发完成与测试结论停用区分" in names
    assert "全部重挂阶段：源版本逐项开发完成与测试结论停用区分" in names
    assert "目标完成阶段：源版本逐项开发完成与测试结论停用区分" in names
    assert sum(1 for n in names if n.startswith("回读需求测试状态写入停用 ")) == 10
    assert sum(1 for n in names if n.startswith("返工标记源需求开发状态 ")) == 2
    assert sum(1 for n in names if n.startswith("目标需求测试状态写入停用 ")) == 2
    assert sum(1 for n in names if n.startswith("目标需求返工完成 ")) == 2
    assert sum(1 for n in names if n.endswith("：有效交付范围独立于原计划")) == 4
    assert "目标版本发布预检通过" in names
    assert "完整空白项目闭环验证" in names
    raw = (out / "evidence.json").read_text(encoding="utf-8")
    assert "tfk_" not in raw and "X-API-Key" not in raw
    assert set(evidence["checklists"]) == {"fixed", "not_reproduced", "pending_confirmation"}
    fixed = evidence["checklists"]["fixed"]
    assert len(fixed) >= 3
    for item in fixed:
        for field in ("复现步骤", "根因", "影响面", "修复前证据", "修复后证据", "回归结果", "回归证据"):
            assert item.get(field), (item.get("item"), field)
        for field in ("修复前证据", "修复后证据", "回归证据"):
            for rel in item[field]:
                assert (REPO_ROOT / rel).exists(), rel
    not_rep = evidence["checklists"]["not_reproduced"]
    assert len(not_rep) >= 1
    for item in not_rep:
        for field in ("尝试步骤", "尝试结果", "限制", "证据"):
            assert item.get(field), (item.get("item"), field)
        for rel in item["证据"]:
            assert (REPO_ROOT / rel).exists(), rel
    pending = evidence["checklists"]["pending_confirmation"]
    assert len(pending) >= 2
    for item in pending:
        for field in ("待确认事项", "影响面", "当前状态", "未验证说明", "复验方式", "证据"):
            assert item.get(field), (item.get("item"), field)
    report_text = report_path.read_text(encoding="utf-8")
    assert evidence["step_fields"]["complete"] == evidence["steps_total"] >= 100
    assert "根因" in report_text and "影响面" in report_text and "复现步骤" in report_text
    assert "修复前证据" in report_text and "修复后证据" in report_text and "回归结果" in report_text
    for section in fixed + not_rep + pending:
        assert section["item"] in report_text
    assert report_text.count("| ") >= evidence["steps_total"]
    assert failure_evidence["failed_step"] == "测试阶段 materialize run"


def test_135_injected_failure_stops_and_preserves_scene(tmp_path):
    out = tmp_path / "flow-failure"
    proc, evidence = _run(out, "--inject-fail-step", "测试阶段 materialize run")
    assert proc.returncode == 1
    assert evidence is not None and evidence["exit_code"] == 1
    assert evidence["failed_step"] == "测试阶段 materialize run"
    assert evidence["failure_detail"] == "injected failure"
    assert evidence["steps"][-1]["ok"] is False
    assert evidence["steps"][-1]["name"] == "测试阶段 materialize run"
    failed = evidence["steps"][-1]
    assert failed["expected"] == 200
    assert failed["actual"]["injected_failure"] is True
    assert "注入失败" in failed["actual"]["message"]
    assert failed["detail"]
    assert evidence["steps_ok"] == 48 and evidence["steps_total"] == 49
    required_fields = {"name", "ok", "expected", "actual", "detail"}
    for step in evidence["steps"]:
        assert required_fields <= set(step), step
        assert step["expected"] not in (None, "", {}, [])
        assert step["actual"] not in (None, "", {}, [])
    assert (out / "failed-blank.db").exists()
    assert (out / "server.log").exists()
    assert set(evidence["checklists"]) == {"fixed", "not_reproduced", "pending_confirmation"}
    assert evidence["step_fields"]["complete"] == 49
    raw = (out / "evidence.json").read_text(encoding="utf-8")
    assert "tfk_" not in raw


def test_135_script_detects_wrong_status_and_ratio_errors(tmp_path):
    out_status = tmp_path / "wrong-status"
    proc, evidence = _run(out_status, "--inject-wrong-status", "REQ-09")
    assert proc.returncode == 1
    assert evidence is not None and evidence["exit_code"] == 1
    assert evidence["failed_step"] == "未重挂阶段：源版本逐项开发完成与测试结论停用区分"
    failed = evidence["steps"][-1]
    assert failed["ok"] is False
    assert failed["expected"]["statuses"]["REQ-09"]["dev"] == "pending"
    assert failed["actual"]["statuses"]["REQ-09"]["dev"] == "done"
    out_ratio = tmp_path / "wrong-ratio"
    proc2, evidence2 = _run(out_ratio, "--inject-wrong-ratio")
    assert proc2.returncode == 1
    assert evidence2 is not None and evidence2["exit_code"] == 1
    assert evidence2["failed_step"] == "未重挂阶段：源版本原计划保留10项、完成率8/10"
    failed2 = evidence2["steps"][-1]
    assert failed2["ok"] is False
    assert failed2["actual"]["ratio"] == "9/10"

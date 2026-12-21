"""149-AR：135 自动化可入库、干净源码副本与自足证据回归。"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from test_skill_e2e_083 import REPO_ROOT

SCRIPT_REL = Path("backend/scripts/validate_business_flow_135.py")
SCRIPT = REPO_ROOT / SCRIPT_REL
HISTORY_SCRIPT = REPO_ROOT / "backend/scripts/verify_historical_delivery_evidence.py"


def _make_clean_copy(dest: Path) -> Path:
    """仅复制 Git 已跟踪 + 未忽略未跟踪文件；排除 release/、.git、venv/node_modules。"""
    dest.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard", "-z"],
        cwd=str(REPO_ROOT), capture_output=True, timeout=60,
    )
    rel_paths: list[str] = []
    if proc.returncode == 0 and proc.stdout:
        rel_paths = [p for p in proc.stdout.decode("utf-8").split("\0") if p]
    copied = 0
    for rel in rel_paths:
        if rel.startswith("release/") or rel.startswith(".git/"):
            continue
        src = REPO_ROOT / rel
        if not src.is_file():
            continue
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
        copied += 1
    if copied == 0:
        # 无 git 信息的环境兜底：复制 135 运行所需的最小正式源码集合
        for rel in (
            "backend/src", "backend/scripts", "backend/tests",
            "backend/pyproject.toml", "backend/uv.lock", "data",
            "docs/rules", "skills", "specs/135-business-flow-validation",
            "specs/149-flow-validation-portable",
        ):
            src = REPO_ROOT / rel
            target = dest / rel
            if src.is_dir():
                shutil.copytree(
                    src, target,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".venv"),
                )
            elif src.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, target)
    assert (dest / SCRIPT_REL).is_file()
    return dest


def _run_script(repo: Path, out_dir: Path, *extra: str):
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env.pop("TF_API_KEY", None)
    return subprocess.run(
        [
            sys.executable, str(repo / SCRIPT_REL),
            "--out", str(out_dir), *extra,
        ],
        cwd=str(repo), env=env, capture_output=True, text=True, timeout=180,
    )


def test_149_script_is_tracked_source_location_and_no_release_dependency():
    assert SCRIPT.is_file()
    status = subprocess.run(
        ["git", "check-ignore", "-q", str(SCRIPT_REL)],
        cwd=str(REPO_ROOT), capture_output=True,
    )
    assert status.returncode != 0, "135 验证程序不得位于 .gitignore 忽略目录"
    source = SCRIPT.read_text(encoding="utf-8")
    assert "release/_ops-8090" not in source
    assert "release/_tableflow2" not in source
    assert "parents[2]" in source
    test_source = (REPO_ROOT / "backend/tests/test_business_flow_validation_135.py").read_text(
        encoding="utf-8"
    )
    assert "backend" in test_source and "scripts" in test_source
    assert "release/_ops-8090-tableflow2-v1239/validate_business_flow_135.py" not in test_source


def test_149_clean_copy_runs_success_and_injection_with_self_contained_evidence(tmp_path):
    clean = _make_clean_copy(tmp_path / "clean-source")
    assert not (clean / "release").exists()
    success_out = tmp_path / "clean-success"
    success_report = tmp_path / "clean-success-report.md"
    proc = _run_script(
        clean, success_out, "--report", str(success_report),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    evidence = json.loads((success_out / "evidence.json").read_text(encoding="utf-8"))
    assert evidence["exit_code"] == 0
    assert evidence["steps_ok"] == evidence["steps_total"] >= 100
    assert all(step["ok"] for step in evidence["steps"])
    assert evidence["step_fields"]["complete"] == evidence["steps_total"]
    assert success_report.exists()
    report_text = success_report.read_text(encoding="utf-8")
    for token in ("name", "ok", "expected", "actual", "detail", "根因"):
        assert token in report_text
    for section in ("fixed", "not_reproduced", "pending_confirmation"):
        items = evidence["checklists"][section]
        assert items, section
        for item in items:
            for value in item.values():
                if isinstance(value, list):
                    for ref in value:
                        assert "release/_ops" not in str(ref)
                        assert "release/_tableflow2" not in str(ref)
                        candidate = Path(ref)
                        assert candidate.exists() or (REPO_ROOT / candidate).exists(), ref
    failure_out = tmp_path / "clean-failure"
    failure_report = tmp_path / "clean-failure-report.md"
    fail = _run_script(
        clean, failure_out, "--report", str(failure_report),
        "--inject-fail-step", "测试阶段 materialize run",
    )
    assert fail.returncode == 1, fail.stdout + fail.stderr
    failure = json.loads((failure_out / "evidence.json").read_text(encoding="utf-8"))
    assert failure["exit_code"] == 1
    assert failure["failed_step"] == "测试阶段 materialize run"
    assert failure["steps_ok"] == 48 and failure["steps_total"] == 49
    assert failure_out.joinpath("failed-blank.db").exists()
    assert failure_out.joinpath("server.log").exists()
    failed_step = failure["steps"][-1]
    assert failed_step["name"] == "测试阶段 materialize run"
    for field in ("name", "ok", "expected", "actual", "detail"):
        assert failed_step.get(field) not in (None, "", {}, [])
    assert failure_report.exists()
    for file in list(success_out.glob("*")) + list(failure_out.glob("*")):
        if file.is_file():
            try:
                text = file.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            assert "release/_ops" not in text, file
            assert "release/_tableflow2" not in text, file

    # 干净副本中独立历史核验入口明确跳过，不阻断核心回归
    hist = subprocess.run(
        [sys.executable, str(clean / "backend/scripts/verify_historical_delivery_evidence.py"),
         "--root", str(clean / "release")],
        cwd=str(clean), capture_output=True, text=True, timeout=60,
    )
    assert hist.returncode == 0, hist.stdout + hist.stderr
    payload = json.loads(hist.stdout)
    assert payload["status"] == "skipped" and payload["found"] == 0


def test_149_report_handles_missing_failure_evidence_without_crash(tmp_path):
    scripts = REPO_ROOT / "backend" / "src"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    spec = importlib.util.spec_from_file_location("flow135_149", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    out = tmp_path / "out"
    out.mkdir()
    (out / "evidence.json").write_text(json.dumps({
        "steps": [{"name": "s", "ok": True, "expected": 1, "actual": 1, "detail": "d"}],
        "steps_ok": 1, "steps_total": 1, "exit_code": 0,
        "step_fields": {"required": ["name"], "complete": 1, "total": 1, "missing": []},
        "checklists": {"fixed": [], "not_reproduced": [], "pending_confirmation": []},
        "source_fingerprint": "fp",
    }), encoding="utf-8")
    report_path = tmp_path / "report.md"
    module.build_report_md(
        json.loads((out / "evidence.json").read_text(encoding="utf-8")),
        out, report_path, tmp_path / "missing-failure-evidence.json",
    )
    text = report_path.read_text(encoding="utf-8")
    assert "未在归档中提供失败链路证据文件" in text

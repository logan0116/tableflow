"""083：测试责任未选时，开发验收不进入需要测试责任的一次封版。"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "tf-dev-check" / "scripts"


def _load():
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("tf_dev_check_083", SCRIPTS / "tf_dev_check.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class _Client:
    project = "p083"

    def __init__(self, view, identity=None):
        self.view = view
        self.identity = identity if identity is not None else {"identity_model": False}

    def get(self, path):
        if path.endswith("/identity"):
            return self.identity
        return self.view


class _Args:
    version = "v1.20.4"
    seal = False


def test_dev_check_skips_seal_for_dev_only_managed_version() -> None:
    module = _load()
    view = {
        "initialized": True,
        "managed_pilot": True,
        "versions": {"v1.20.4": {"status": "dev_ready", "test_agent": None}},
    }
    assert module._seal_required(_Client(view), _Args()) is False


def test_dev_check_keeps_seal_when_test_responsibility_exists() -> None:
    module = _load()
    view = {
        "initialized": True,
        "managed_pilot": True,
        "versions": {"v1.20.4": {"status": "effective", "test_agent": "agent-test"}},
    }
    assert module._seal_required(_Client(view), _Args()) is True


def test_dev_check_skips_legacy_managed_seal_for_migrated_identity_project() -> None:
    module = _load()
    # 迁移到 board@8 后旧 project_inits 行只读保留，不得据此自动进入旧受管封版。
    view = {
        "initialized": True,
        "managed_pilot": True,
        "versions": {"v1.20.4": {"status": "incomplete", "test_agent": "agent-test"}},
    }
    identity = {"identity_model": True, "contract": "board@8/protocol@5"}
    assert module._seal_required(_Client(view, identity), _Args()) is False

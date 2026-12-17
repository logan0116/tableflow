"""pytest 测试兼容：旧板级用例仍用 X-Agent-Id 请求头。

生产代码已移除 X-Agent-Id 回退；这里仅在测试中把旧测试头映射为 legacy 调用者，
让不涉及认证的既有业务回归继续验证业务逻辑。认证专项测试文件不使用该兼容。
"""

from __future__ import annotations

import pytest

from tableflow import auth

_AUTH_FILES = {
    "test_auth_enforce_090.py",
    "test_user_management_013.py",
    "test_legacy_interfaces_removed_083.py",
}


@pytest.fixture(autouse=True)
def _legacy_agent_id_test_shim(request, monkeypatch):
    if request.path.name in _AUTH_FILES:
        return
    original = auth.resolve_caller

    def resolve(conn, *, api_key=None, agent_id=None, allow_legacy=False):
        if not (api_key or "").strip() and (agent_id or "").strip():
            return auth.Caller(
                actor=agent_id.strip(), key_id=None, auth_mode="agent-id"
            )
        return original(
            conn, api_key=api_key, agent_id=agent_id, allow_legacy=allow_legacy
        )

    monkeypatch.setattr(auth, "resolve_caller", resolve)

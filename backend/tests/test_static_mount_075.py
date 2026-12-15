"""BUG-104 回归：静态站点挂载必须位于所有 API 路由之后，不能遮蔽 /api/**。"""

import importlib
import os

from fastapi.routing import Mount


def test_api_routes_precede_static_mount(tmp_path, monkeypatch):
    import tableflow.app as app_module

    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("ok", encoding="utf-8")
    monkeypatch.setenv("TABLEFLOW_STATIC_DIR", str(static))
    try:
        app_module = importlib.reload(app_module)
        routes = app_module.app.router.routes
        mounts = [
            index for index, route in enumerate(routes)
            if isinstance(route, Mount) and getattr(route, "path", "") in ("", "/")
        ]
        assert len(mounts) == 1
        api = [
            (index, getattr(route, "path", ""))
            for index, route in enumerate(routes)
            if str(getattr(route, "path", "")).startswith("/api/")
        ]
        assert api
        assert max(index for index, _ in api) < mounts[0]
        paths = {path for _, path in api}
        assert "/api/agent/v3/projects/{project_id}/deliveries/prepare" in paths
        assert "/api/agent/v3/projects/{project_id}/deliveries/{delivery_id}/attempts" in paths
    finally:
        monkeypatch.delenv("TABLEFLOW_STATIC_DIR", raising=False)
        importlib.reload(app_module)

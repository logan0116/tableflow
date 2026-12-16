"""共享异常：写服务的业务校验失败。

单独成模块，避免 `write_service` 与 `calculation` 互相 import 造成循环依赖。
`AuthError` 表示调用者凭据不可用（无效/已吊销的 API key），由接口层映射为 401。
"""

from __future__ import annotations


class WriteError(Exception):
    """业务校验或数据库错误；`unknown=True` 表示提交结果未知。"""

    def __init__(
        self, message: str, *, unknown: bool = False, status: int = 400,
        code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.unknown = unknown
        # 新路径（071）用 403/409 区分越权与修订/操作号冲突；旧路径默认 400。
        self.status = status
        # 受管命令的稳定错误码；旧路径保持 None，不改变既有回执形状。
        self.code = code


class AuthError(Exception):
    """调用者凭据不可用；接口层返回 401，且不写业务数据。"""

"""管理口令保护的 API Key 密文保存。

按 013/045 旧口径服务端只存摘要、明文只显示一次；078 的 Key 管理需要允许管理员
在项目内重复复制同一把 Key。这里把明文用部署侧管理口令派生的密钥做 Encrypt-then-MAC
后落库，鉴权仍然只用 SHA-256 摘要。管理口令变化或密文损坏时无法取回旧 Key，只能重新签发。

只用标准库：scrypt 派生密钥，SHAKE-256 生成流密钥，HMAC-SHA256 校验完整性。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

SALT_LEN = 16
NONCE_LEN = 16
TAG_LEN = 32


class KeyVaultError(ValueError):
    """无法用当前管理口令解出 Key 密文。"""


def _derive(token: str, salt: bytes) -> bytes:
    return hashlib.scrypt(
        token.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32
    )


def seal(token: str, plaintext: str) -> str:
    salt = secrets.token_bytes(SALT_LEN)
    nonce = secrets.token_bytes(NONCE_LEN)
    key = _derive(token, salt)
    data = plaintext.encode("utf-8")
    stream = hashlib.shake_256(key + nonce).digest(len(data))
    cipher = bytes(left ^ right for left, right in zip(data, stream))
    tag = hmac.new(key, nonce + cipher, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(salt + nonce + tag + cipher).decode("ascii")


def unseal(token: str, blob: str) -> str:
    try:
        raw = base64.urlsafe_b64decode(blob.encode("ascii"))
    except (ValueError, TypeError) as exc:
        raise KeyVaultError("API Key 密文损坏") from exc
    if len(raw) < SALT_LEN + NONCE_LEN + TAG_LEN:
        raise KeyVaultError("API Key 密文损坏")
    salt = raw[:SALT_LEN]
    nonce = raw[SALT_LEN:SALT_LEN + NONCE_LEN]
    tag = raw[SALT_LEN + NONCE_LEN:SALT_LEN + NONCE_LEN + TAG_LEN]
    cipher = raw[SALT_LEN + NONCE_LEN + TAG_LEN:]
    key = _derive(token, salt)
    expected = hmac.new(key, nonce + cipher, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise KeyVaultError("API Key 无法用当前管理口令解开；请重新签发")
    stream = hashlib.shake_256(key + nonce).digest(len(cipher))
    return bytes(left ^ right for left, right in zip(cipher, stream)).decode("utf-8")

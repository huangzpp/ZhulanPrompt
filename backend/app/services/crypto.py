"""API Key 静态加密（可选）。

设置 SECRET_KEY 时，Provider 的 API Key 以 Fernet 加密落盘；未设置则明文存储。
只做"静态加密"，密钥本身来自环境变量，不入库。
"""
from __future__ import annotations

import base64
import hashlib

from ..config import settings

_PREFIX = "enc:v1:"


def _fernet():
    if not settings.secret_key:
        return None
    try:
        from cryptography.fernet import Fernet
    except ImportError:  # 未安装 cryptography 时降级为明文，不阻断启动
        return None
    key = base64.urlsafe_b64encode(hashlib.sha256(settings.secret_key.encode("utf-8")).digest())
    return Fernet(key)


def encrypt(plain: str) -> str:
    if not plain:
        return ""
    f = _fernet()
    if f is None:
        return plain
    return _PREFIX + f.encrypt(plain.encode("utf-8")).decode("ascii")


def decrypt(stored: str) -> str:
    if not stored:
        return ""
    if not stored.startswith(_PREFIX):
        return stored
    f = _fernet()
    if f is None:
        return ""
    try:
        return f.decrypt(stored[len(_PREFIX) :].encode("ascii")).decode("utf-8")
    except Exception:  # noqa: BLE001
        return ""


def encryption_enabled() -> bool:
    return _fernet() is not None

"""API Key 静态加密。

优先使用环境变量 SECRET_KEY 派生 Fernet 密钥；未设置时自动在数据目录
生成并持久化 `.secret_key`（权限 0600），避免静默明文落库。
解密时平滑兼容不带 `enc:v1:` 前缀的旧明文 Key，并在下次保存时自动加密。
"""
from __future__ import annotations

import base64
import hashlib
import os
import secrets
from pathlib import Path

from ..config import settings

_PREFIX = "enc:v1:"
_cached_key: tuple[str, str] | None = None
_cached_db_parent: Path | None = None


def reset_cache() -> None:
    """重置密钥缓存（供测试切换配置后使用）。"""
    global _cached_key, _cached_db_parent
    _cached_key = None
    _cached_db_parent = None


def _resolve_secret() -> tuple[str, str]:
    global _cached_key, _cached_db_parent
    if settings.secret_key:
        return settings.secret_key, "env"

    db_parent = settings.db_path.parent
    if _cached_key is not None and _cached_db_parent == db_parent:
        return _cached_key

    key_file = db_parent / ".secret_key"
    try:
        if key_file.exists():
            val = key_file.read_text(encoding="utf-8").strip()
            if val:
                _cached_key = (val, "auto_file")
                _cached_db_parent = db_parent
                return _cached_key
        db_parent.mkdir(parents=True, exist_ok=True)
        val = secrets.token_urlsafe(32)
        key_file.write_text(val, encoding="utf-8")
        try:
            os.chmod(key_file, 0o600)
        except OSError:
            pass
        _cached_key = (val, "auto_file")
        _cached_db_parent = db_parent
        return _cached_key
    except OSError:
        return "", "none"


def _fernet():
    secret, _source = _resolve_secret()
    if not secret:
        return None
    try:
        from cryptography.fernet import Fernet
    except ImportError:  # 未安装 cryptography 时降级为明文，不阻断启动
        return None
    key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode("utf-8")).digest())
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


def encryption_source() -> str:
    """返回当前加密密钥来源：env | auto_file | none。"""
    if _fernet() is None:
        return "none"
    _, source = _resolve_secret()
    return source


def encryption_enabled() -> bool:
    return _fernet() is not None

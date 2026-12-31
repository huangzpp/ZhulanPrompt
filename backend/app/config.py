"""环境变量配置。所有可变项集中在此，代码内不硬编码任何网络地址或密钥。"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass(frozen=True)
class Settings:
    # 服务监听
    host: str = _env("APP_HOST", "0.0.0.0")
    port: int = int(_env("APP_PORT", "8090") or 8090)

    # 数据持久化
    data_dir: Path = Path(_env("DATA_DIR", "./data"))
    db_path: Path = Path(_env("DB_PATH", "")) if _env("DB_PATH") else Path(_env("DATA_DIR", "./data")) / "clarify.db"

    # 可选内网访问口令：留空则局域网免密直连
    access_password: str = _env("ACCESS_PASSWORD", "")

    # 可选：用于 SQLite 内 API Key 静态加密（Fernet 派生）
    secret_key: str = _env("SECRET_KEY", "")

    # 前端静态产物目录（容器内为 /app/static，本地开发可指向 frontend/dist）
    static_dir: Path = Path(_env("STATIC_DIR", ""))

    # 允许的跨域来源（仅本地开发分离部署时需要，逗号分隔）
    cors_origins: str = _env("CORS_ORIGINS", "")

    @property
    def password_required(self) -> bool:
        return bool(self.access_password)


settings = Settings()

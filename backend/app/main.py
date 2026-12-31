"""FastAPI 入口：静态资源同源托管、访问口令、路由注册。"""
from __future__ import annotations

import hmac
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import init_db
from .routers import clarify, profile, providers
from .services import crypto

logger = logging.getLogger("clarify")

_STATIC_CANDIDATES = [
    settings.static_dir if str(settings.static_dir) else None,
    Path("/app/static"),
    Path(__file__).resolve().parents[2] / "frontend" / "dist",
]


def _resolve_static_dir() -> Path | None:
    for candidate in _STATIC_CANDIDATES:
        if candidate and (candidate / "index.html").exists():
            return candidate
    return None


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_db()
    source = crypto.encryption_source()
    source_desc = {
        "env": "环境变量 SECRET_KEY",
        "auto_file": f"数据目录自动密钥文件 ({settings.db_path.parent / '.secret_key'})",
        "none": "未启用（降级明文）",
    }.get(source, source)
    logger.info("静态加密密钥来源：%s", source_desc)
    yield


app = FastAPI(
    title="明意 Clarify-Local",
    description="本地化个人提示词澄清与精修工作台",
    version="0.1.0",
    lifespan=lifespan,
)

if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )


@app.middleware("http")
async def access_password_guard(request: Request, call_next):
    """可选内网访问口令：留空则局域网免密直连。"""
    path = request.url.path
    if not settings.password_required or not path.startswith("/api/"):
        return await call_next(request)
    if path in {"/api/v1/health", "/api/v1/auth/status"}:
        return await call_next(request)
    provided = request.headers.get("X-Access-Password", "") or request.query_params.get("password", "")
    if not hmac.compare_digest(provided, settings.access_password):
        return JSONResponse({"detail": "访问口令不正确"}, status_code=401)
    return await call_next(request)


@app.get("/api/v1/health")
async def health() -> dict[str, Any]:
    return {"ok": True, "service": "clarify-local", "version": app.version}


@app.get("/api/v1/auth/status")
async def auth_status(request: Request) -> dict[str, Any]:
    if not settings.password_required:
        return {"password_required": False, "authenticated": True}
    provided = request.headers.get("X-Access-Password", "")
    return {
        "password_required": True,
        "authenticated": hmac.compare_digest(provided, settings.access_password),
    }


app.include_router(clarify.router)
app.include_router(providers.router)
app.include_router(profile.router)

_static_dir = _resolve_static_dir()
if _static_dir is not None:
    assets = _static_dir / "assets"
    if assets.exists():
        app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        candidate = (_static_dir / full_path).resolve()
        if full_path and candidate.is_file() and str(candidate).startswith(str(_static_dir.resolve())):
            return FileResponse(str(candidate))
        return FileResponse(str(_static_dir / "index.html"))

"""个人专属指令：读取 / 更新（带版本历史与回滚）。

M1 只做「手写维护 + 版本化」，3 问冷启动引导属于 M2。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from ..db import db_session, now_iso, row_to_dict, rows_to_dicts
from ..schemas import ProfileUpdate

router = APIRouter(prefix="/api/v1", tags=["profile"])


def _out(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "version": row["version"],
        "content_md": row["content_md"] or "",
        "is_active": bool(row["is_active"]),
        "created_at": row["created_at"],
    }


@router.get("/profile")
async def get_profile() -> dict[str, Any]:
    async with db_session() as db:
        cur = await db.execute(
            "SELECT * FROM user_profiles WHERE is_active = 1 ORDER BY version DESC LIMIT 1"
        )
        active = row_to_dict(await cur.fetchone())
        cur = await db.execute(
            "SELECT * FROM user_profiles ORDER BY version DESC LIMIT 20"
        )
        versions = rows_to_dicts(await cur.fetchall())
    return {
        "active": _out(active) if active else None,
        "versions": [_out(v) for v in versions],
    }


@router.put("/profile")
async def update_profile(payload: ProfileUpdate) -> dict[str, Any]:
    async with db_session() as db:
        cur = await db.execute("SELECT COALESCE(MAX(version), 0) AS m FROM user_profiles")
        row = await cur.fetchone()
        next_version = int(row["m"]) + 1
        await db.execute("UPDATE user_profiles SET is_active = 0")
        await db.execute(
            "INSERT INTO user_profiles (version, content_md, onboarding_answers_json, is_active, created_at)"
            " VALUES (?,?,?,1,?)",
            (next_version, payload.content_md, "{}", now_iso()),
        )
        cur = await db.execute("SELECT * FROM user_profiles WHERE version = ?", (next_version,))
        created = row_to_dict(await cur.fetchone())
    return _out(created)  # type: ignore[arg-type]


@router.post("/profile/activate/{version}")
async def activate_version(version: int) -> dict[str, Any]:
    async with db_session() as db:
        cur = await db.execute("SELECT * FROM user_profiles WHERE version = ?", (version,))
        row = row_to_dict(await cur.fetchone())
        if not row:
            raise HTTPException(status_code=404, detail="该版本不存在")
        await db.execute("UPDATE user_profiles SET is_active = 0")
        await db.execute("UPDATE user_profiles SET is_active = 1 WHERE version = ?", (version,))
    return _out(row)  # type: ignore[arg-type]

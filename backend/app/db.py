"""SQLite 连接与迁移初始化。

单文件数据库 + WAL，单容器即可完成运行与备份迁移；不引入外部中间件。
"""
from __future__ import annotations

import asyncio
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import aiosqlite

from .config import settings

_SCHEMA = """
-- 1. 模型服务提供商
CREATE TABLE IF NOT EXISTS providers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    protocol TEXT NOT NULL DEFAULT 'openai_compatible',
    base_url TEXT NOT NULL,
    api_key TEXT DEFAULT '',
    extra_headers_json TEXT DEFAULT '{}',
    timeout_sec INTEGER DEFAULT 120,
    is_enabled INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 2. 模型配置表
CREATE TABLE IF NOT EXISTS models (
    id TEXT PRIMARY KEY,
    provider_id TEXT NOT NULL REFERENCES providers(id) ON DELETE CASCADE,
    model_id TEXT NOT NULL,
    display_name TEXT NOT NULL,
    tags_json TEXT DEFAULT '[]',
    default_params_json TEXT DEFAULT '{}',
    is_default INTEGER DEFAULT 0,
    is_enabled INTEGER DEFAULT 1,
    created_at TEXT NOT NULL
);

-- 3. 个人专属指令（带版本历史）
CREATE TABLE IF NOT EXISTS user_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    version INTEGER NOT NULL,
    content_md TEXT NOT NULL,
    onboarding_answers_json TEXT DEFAULT '{}',
    is_active INTEGER DEFAULT 1,
    created_at TEXT NOT NULL
);

-- 4. 需求整理会话
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'clarify',
    depth TEXT NOT NULL DEFAULT 'smart',
    output_mode TEXT NOT NULL DEFAULT 'prompt',
    scene TEXT NOT NULL DEFAULT 'auto',
    -- 以下为对齐参考实现后新增的会话级设置
    output TEXT NOT NULL DEFAULT 'general',      -- general | agent | transfer | stages
    scenario TEXT NOT NULL DEFAULT 'auto',       -- auto | software | science | innovation | office | handoff | life
    voice TEXT NOT NULL DEFAULT 'natural',       -- natural | professional | concise | engineering
    target TEXT NOT NULL DEFAULT 'any',
    language TEXT NOT NULL DEFAULT 'chinese',    -- chinese | english | both
    guidance TEXT DEFAULT '',                    -- 表达偏好
    incognito INTEGER DEFAULT 0,                 -- 无痕：不写历史
    state_json TEXT DEFAULT '{}',                -- 工作台当前状态（用于刷新恢复与导出判断）
    is_starred INTEGER DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 5. 会话轮次与产物记录
CREATE TABLE IF NOT EXISTS session_turns (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    turn_index INTEGER NOT NULL,
    stage TEXT NOT NULL,
    raw_input TEXT NOT NULL,
    reference_material TEXT DEFAULT '',
    previous_ai_output TEXT DEFAULT '',
    locked_spans_json TEXT DEFAULT '{}',
    local_analysis_json TEXT DEFAULT '{}',
    clarifying_questions_json TEXT DEFAULT '[]',
    output_prompt TEXT DEFAULT '',
    change_summary TEXT DEFAULT '',
    provider_id TEXT,
    model_id TEXT,
    usage_json TEXT DEFAULT '{}',
    reasoning_text TEXT DEFAULT '',
    -- 以下为对齐参考实现后新增的轮次级记录
    decisions_json TEXT DEFAULT '{}',
    skipped_json TEXT DEFAULT '[]',
    questions_json TEXT DEFAULT '[]',
    notes_json TEXT DEFAULT '[]',
    intent TEXT DEFAULT '',
    explanation TEXT DEFAULT '',
    settings_json TEXT DEFAULT '{}',
    supplement TEXT DEFAULT '',
    source_model TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

-- 6. 产物版本历史（每个会话保留最近 12 版）
CREATE TABLE IF NOT EXISTS session_versions (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    seq INTEGER NOT NULL,
    body TEXT NOT NULL,
    settings_json TEXT DEFAULT '{}',
    notes_json TEXT DEFAULT '[]',
    intent TEXT DEFAULT '',
    explanation TEXT DEFAULT '',
    source_model TEXT DEFAULT '',
    supplement TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_turns_session ON session_turns(session_id, turn_index);
CREATE INDEX IF NOT EXISTS idx_sessions_updated ON sessions(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_versions_session ON session_versions(session_id, seq);
"""

# 轻量迁移：旧库补列（已存在则忽略）
_MIGRATIONS = [
    "ALTER TABLE sessions ADD COLUMN output TEXT NOT NULL DEFAULT 'general'",
    "ALTER TABLE sessions ADD COLUMN scenario TEXT NOT NULL DEFAULT 'auto'",
    "ALTER TABLE sessions ADD COLUMN voice TEXT NOT NULL DEFAULT 'natural'",
    "ALTER TABLE sessions ADD COLUMN target TEXT NOT NULL DEFAULT 'any'",
    "ALTER TABLE sessions ADD COLUMN language TEXT NOT NULL DEFAULT 'chinese'",
    "ALTER TABLE sessions ADD COLUMN guidance TEXT DEFAULT ''",
    "ALTER TABLE sessions ADD COLUMN incognito INTEGER DEFAULT 0",
    "ALTER TABLE sessions ADD COLUMN state_json TEXT DEFAULT '{}'",
    "ALTER TABLE session_turns ADD COLUMN reasoning_text TEXT DEFAULT ''",
    "ALTER TABLE session_turns ADD COLUMN decisions_json TEXT DEFAULT '{}'",
    "ALTER TABLE session_turns ADD COLUMN skipped_json TEXT DEFAULT '[]'",
    "ALTER TABLE session_turns ADD COLUMN questions_json TEXT DEFAULT '[]'",
    "ALTER TABLE session_turns ADD COLUMN notes_json TEXT DEFAULT '[]'",
    "ALTER TABLE session_turns ADD COLUMN intent TEXT DEFAULT ''",
    "ALTER TABLE session_turns ADD COLUMN explanation TEXT DEFAULT ''",
    "ALTER TABLE session_turns ADD COLUMN settings_json TEXT DEFAULT '{}'",
    "ALTER TABLE session_turns ADD COLUMN supplement TEXT DEFAULT ''",
    "ALTER TABLE session_turns ADD COLUMN source_model TEXT DEFAULT ''",
]

MAX_VERSIONS = 12

_db_lock = asyncio.Lock()


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex


async def get_db() -> aiosqlite.Connection:
    """获取一个已设置好 PRAGMA 的连接（调用方负责 close）。"""
    db = await aiosqlite.connect(str(settings.db_path))
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA journal_mode=WAL;")
    await db.execute("PRAGMA synchronous=NORMAL;")
    await db.execute("PRAGMA foreign_keys=ON;")
    await db.execute("PRAGMA busy_timeout=5000;")
    return db


@asynccontextmanager
async def db_session():
    db = await get_db()
    try:
        yield db
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    finally:
        await db.close()


async def init_db() -> None:
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    async with _db_lock:
        async with db_session() as db:
            await db.executescript(_SCHEMA)
            # 轻量迁移：旧库补列（已存在则忽略）
            for statement in _MIGRATIONS:
                try:
                    await db.execute(statement)
                except Exception:  # noqa: BLE001
                    pass
            # 首次启动写入一条空的专属指令占位，避免前端空指针
            cur = await db.execute("SELECT COUNT(*) AS c FROM user_profiles")
            row = await cur.fetchone()
            if row and row["c"] == 0:
                await db.execute(
                    "INSERT INTO user_profiles (version, content_md, onboarding_answers_json, is_active, created_at)"
                    " VALUES (?, ?, ?, 1, ?)",
                    (1, "", "{}", now_iso()),
                )


def row_to_dict(row: aiosqlite.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def rows_to_dicts(rows: Iterable[aiosqlite.Row]) -> list[dict[str, Any]]:
    return [dict(r) for r in rows]

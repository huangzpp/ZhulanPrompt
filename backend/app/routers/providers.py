"""Provider 与模型管理：CRUD、连通性测试、拉取上游模型列表。"""
from __future__ import annotations

import json
import time
from typing import Any

from fastapi import APIRouter, HTTPException

from ..db import db_session, new_id, now_iso, row_to_dict, rows_to_dicts
from ..schemas import ModelCreate, ModelUpdate, ProviderCreate, ProviderUpdate
from ..services import crypto, llm_client

router = APIRouter(prefix="/api/v1", tags=["providers"])


# ---------------------------------------------------------------- helpers


def _json_load(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return fallback


def provider_out(row: dict[str, Any]) -> dict[str, Any]:
    key = crypto.decrypt(row.get("api_key") or "")
    return {
        "id": row["id"],
        "name": row["name"],
        "protocol": row["protocol"],
        "base_url": row["base_url"],
        "api_key_masked": llm_client.mask_key(key),
        "has_api_key": bool(key),
        "extra_headers": _json_load(row.get("extra_headers_json"), {}),
        "timeout_sec": row.get("timeout_sec") or 120,
        "is_enabled": bool(row.get("is_enabled", 1)),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def provider_internal(row: dict[str, Any]) -> dict[str, Any]:
    """仅后端内部使用（含明文 Key），绝不经响应返回。"""
    return {
        "id": row["id"],
        "name": row["name"],
        "protocol": row["protocol"],
        "base_url": row["base_url"],
        "api_key": crypto.decrypt(row.get("api_key") or ""),
        "extra_headers": _json_load(row.get("extra_headers_json"), {}),
        "timeout_sec": row.get("timeout_sec") or 120,
        "is_enabled": bool(row.get("is_enabled", 1)),
    }


def model_out(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "provider_id": row["provider_id"],
        "model_id": row["model_id"],
        "display_name": row["display_name"] or row["model_id"],
        "tags": _json_load(row.get("tags_json"), []),
        "default_params": _json_load(row.get("default_params_json"), {}),
        "is_default": bool(row.get("is_default", 0)),
        "is_enabled": bool(row.get("is_enabled", 1)),
        "created_at": row["created_at"],
    }


async def _get_provider_or_404(db, provider_id: str) -> dict[str, Any]:
    cur = await db.execute("SELECT * FROM providers WHERE id = ?", (provider_id,))
    row = row_to_dict(await cur.fetchone())
    if not row:
        raise HTTPException(status_code=404, detail="Provider 不存在")
    return row


async def _get_model_or_404(db, model_record_id: str) -> dict[str, Any]:
    cur = await db.execute("SELECT * FROM models WHERE id = ?", (model_record_id,))
    row = row_to_dict(await cur.fetchone())
    if not row:
        raise HTTPException(status_code=404, detail="模型记录不存在")
    return row


async def load_model_with_provider(model_record_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """返回 (model_row, provider_internal)。供精修链路使用。"""
    async with db_session() as db:
        model_row = await _get_model_or_404(db, model_record_id)
        provider_row = await _get_provider_or_404(db, model_row["provider_id"])
    return model_row, provider_internal(provider_row)


# ---------------------------------------------------------------- Provider CRUD


@router.get("/providers")
async def list_providers() -> dict[str, Any]:
    async with db_session() as db:
        cur = await db.execute("SELECT * FROM providers ORDER BY created_at ASC")
        rows = rows_to_dicts(await cur.fetchall())
    return {
        "items": [provider_out(r) for r in rows],
        "encryption_enabled": crypto.encryption_enabled(),
        "encryption_source": crypto.encryption_source(),
    }


@router.post("/providers", status_code=201)
async def create_provider(payload: ProviderCreate) -> dict[str, Any]:
    pid = new_id()
    ts = now_iso()
    async with db_session() as db:
        await db.execute(
            "INSERT INTO providers (id, name, protocol, base_url, api_key, extra_headers_json,"
            " timeout_sec, is_enabled, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                pid,
                payload.name.strip(),
                payload.protocol,
                payload.base_url.strip(),
                crypto.encrypt(payload.api_key.strip()),
                json.dumps(payload.extra_headers or {}, ensure_ascii=False),
                payload.timeout_sec,
                1 if payload.is_enabled else 0,
                ts,
                ts,
            ),
        )
        cur = await db.execute("SELECT * FROM providers WHERE id = ?", (pid,))
        row = row_to_dict(await cur.fetchone())
    return provider_out(row)  # type: ignore[arg-type]


@router.put("/providers/{provider_id}")
async def update_provider(provider_id: str, payload: ProviderUpdate) -> dict[str, Any]:
    async with db_session() as db:
        existing = await _get_provider_or_404(db, provider_id)
        fields: list[str] = []
        values: list[Any] = []
        if payload.name is not None:
            fields.append("name = ?")
            values.append(payload.name.strip())
        if payload.protocol is not None:
            fields.append("protocol = ?")
            values.append(payload.protocol)
        if payload.base_url is not None:
            fields.append("base_url = ?")
            values.append(payload.base_url.strip())
        if payload.api_key is not None:
            # 空字符串表示清空；前端不传该字段则保持原 Key
            fields.append("api_key = ?")
            values.append(crypto.encrypt(payload.api_key.strip()))
        if payload.extra_headers is not None:
            fields.append("extra_headers_json = ?")
            values.append(json.dumps(payload.extra_headers, ensure_ascii=False))
        if payload.timeout_sec is not None:
            fields.append("timeout_sec = ?")
            values.append(payload.timeout_sec)
        if payload.is_enabled is not None:
            fields.append("is_enabled = ?")
            values.append(1 if payload.is_enabled else 0)
        if fields:
            fields.append("updated_at = ?")
            values.append(now_iso())
            values.append(provider_id)
            await db.execute(f"UPDATE providers SET {', '.join(fields)} WHERE id = ?", values)
        cur = await db.execute("SELECT * FROM providers WHERE id = ?", (provider_id,))
        row = row_to_dict(await cur.fetchone())
    _ = existing
    return provider_out(row)  # type: ignore[arg-type]


@router.delete("/providers/{provider_id}")
async def delete_provider(provider_id: str) -> dict[str, Any]:
    async with db_session() as db:
        await _get_provider_or_404(db, provider_id)
        await db.execute("DELETE FROM providers WHERE id = ?", (provider_id,))
    return {"ok": True}


@router.post("/providers/{provider_id}/test")
async def test_provider(provider_id: str) -> dict[str, Any]:
    async with db_session() as db:
        row = await _get_provider_or_404(db, provider_id)
    result = await llm_client.test_connection(provider_internal(row))
    return {
        "ok": result.ok,
        "status": result.status,
        "latency_ms": result.latency_ms,
        "model_count": result.model_count,
        "error": result.error,
        "hint": result.hint,
    }


@router.post("/providers/{provider_id}/fetch-models")
async def fetch_provider_models(provider_id: str) -> dict[str, Any]:
    async with db_session() as db:
        row = await _get_provider_or_404(db, provider_id)
    try:
        models = await llm_client.fetch_models(provider_internal(row))
    except llm_client.LLMError as exc:
        raise HTTPException(status_code=502, detail=exc.to_dict()) from exc
    return {"items": models}


# ---------------------------------------------------------------- 模型 CRUD


@router.get("/models")
async def list_models(provider_id: str | None = None) -> dict[str, Any]:
    async with db_session() as db:
        if provider_id:
            cur = await db.execute(
                "SELECT * FROM models WHERE provider_id = ? ORDER BY is_default DESC, created_at ASC",
                (provider_id,),
            )
        else:
            cur = await db.execute("SELECT * FROM models ORDER BY is_default DESC, created_at ASC")
        rows = rows_to_dicts(await cur.fetchall())
        cur = await db.execute("SELECT * FROM providers")
        providers = {r["id"]: r for r in rows_to_dicts(await cur.fetchall())}
    items = []
    for r in rows:
        item = model_out(r)
        p = providers.get(r["provider_id"])
        item["provider_name"] = p["name"] if p else "(已删除)"
        item["provider_enabled"] = bool(p["is_enabled"]) if p else False
        items.append(item)
    return {"items": items}


@router.post("/models", status_code=201)
async def create_model(payload: ModelCreate) -> dict[str, Any]:
    mid = new_id()
    ts = now_iso()
    async with db_session() as db:
        await _get_provider_or_404(db, payload.provider_id)
        if payload.is_default:
            await db.execute("UPDATE models SET is_default = 0")
        await db.execute(
            "INSERT INTO models (id, provider_id, model_id, display_name, tags_json,"
            " default_params_json, is_default, is_enabled, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                mid,
                payload.provider_id,
                payload.model_id.strip(),
                (payload.display_name or payload.model_id).strip(),
                json.dumps(payload.tags, ensure_ascii=False),
                json.dumps(payload.default_params, ensure_ascii=False),
                1 if payload.is_default else 0,
                1 if payload.is_enabled else 0,
                ts,
            ),
        )
        cur = await db.execute("SELECT * FROM models WHERE id = ?", (mid,))
        row = row_to_dict(await cur.fetchone())
    return model_out(row)  # type: ignore[arg-type]


@router.put("/models/{model_record_id}")
async def update_model(model_record_id: str, payload: ModelUpdate) -> dict[str, Any]:
    async with db_session() as db:
        await _get_model_or_404(db, model_record_id)
        fields: list[str] = []
        values: list[Any] = []
        if payload.model_id is not None:
            fields.append("model_id = ?")
            values.append(payload.model_id.strip())
        if payload.display_name is not None:
            fields.append("display_name = ?")
            values.append(payload.display_name.strip())
        if payload.tags is not None:
            fields.append("tags_json = ?")
            values.append(json.dumps(payload.tags, ensure_ascii=False))
        if payload.default_params is not None:
            fields.append("default_params_json = ?")
            values.append(json.dumps(payload.default_params, ensure_ascii=False))
        if payload.is_default is not None:
            if payload.is_default:
                await db.execute("UPDATE models SET is_default = 0")
            fields.append("is_default = ?")
            values.append(1 if payload.is_default else 0)
        if payload.is_enabled is not None:
            fields.append("is_enabled = ?")
            values.append(1 if payload.is_enabled else 0)
        if fields:
            values.append(model_record_id)
            await db.execute(f"UPDATE models SET {', '.join(fields)} WHERE id = ?", values)
        cur = await db.execute("SELECT * FROM models WHERE id = ?", (model_record_id,))
        row = row_to_dict(await cur.fetchone())
    return model_out(row)  # type: ignore[arg-type]


@router.delete("/models/{model_record_id}")
async def delete_model(model_record_id: str) -> dict[str, Any]:
    async with db_session() as db:
        await _get_model_or_404(db, model_record_id)
        await db.execute("DELETE FROM models WHERE id = ?", (model_record_id,))
    return {"ok": True}


@router.post("/models/{model_record_id}/test")
async def test_model(model_record_id: str) -> dict[str, Any]:
    """发一条最小请求，验证该模型 ID 在该 Provider 下真的可调用。"""
    model_row, provider = await load_model_with_provider(model_record_id)
    # 思考型模型会先消耗 reasoning 额度，max_tokens 给太小会拿不到正文
    params = {"max_tokens": 64, "temperature": 0}
    started = time.perf_counter()
    try:
        text = ""
        reasoning = ""
        stats = None
        async for kind, delta, st in llm_client.stream_chat(
            provider=provider,
            model_id=model_row["model_id"],
            system="You are a connectivity probe. Reply with the single word: pong",
            user="ping",
            params=params,
        ):
            if kind == "content":
                text += delta
            elif kind == "reasoning":
                reasoning += delta
            if st is not None:
                stats = st
        latency = round((time.perf_counter() - started) * 1000, 1)
        sample = text.strip()[:120] or reasoning.strip()[:120]
        return {
            "ok": True,
            "latency_ms": stats.latency_ms if stats else latency,
            "ttft_ms": (stats.ttft_ms or stats.first_token_ms) if stats else latency,
            "sample": sample or "（模型只返回了思考过程，未产生正文）",
            "reasoning_chars": len(reasoning),
        }
    except llm_client.LLMError as exc:
        return {
            "ok": False,
            "latency_ms": round((time.perf_counter() - started) * 1000, 1),
            "error": exc.message,
            "hint": exc.hint,
        }

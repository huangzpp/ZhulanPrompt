"""需求整理与精修：本机离线解析、SSE 模型精修、会话与轮次记录。"""
from __future__ import annotations

import html
import json
from typing import Any, AsyncIterator

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from ..db import db_session, new_id, now_iso, row_to_dict, rows_to_dicts
from ..schemas import (
    LocalParseRequest,
    LocalParseResult,
    RefineRequest,
    SessionCreate,
    SessionUpdate,
)
from ..services import llm_client, local_parser, lock_shield, prompt_builder
from .providers import load_model_with_provider

router = APIRouter(prefix="/api/v1", tags=["clarify"])

SSE_HEADERS = {
    "Content-Type": "text/event-stream; charset=utf-8",
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    # 防止局域网前置 Nginx/Caddy 缓冲流式输出导致前端卡死
    "X-Accel-Buffering": "no",
}


def _sse(event: str, data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=False, default=_json_default)
    return f"event: {event}\ndata: {payload}\n\n"


def _json_default(obj: Any) -> Any:
    """Pydantic 模型等非原生类型的安全序列化。"""
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    return str(obj)


def _json_load(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return fallback


def _clean_aux(text: str, lock_map: lock_shield.LockMap) -> str:
    """辅助字段（追问/缺项/改动说明）也要还原锁词，并解开模型常见的 HTML 转义。

    模型偶尔会把 `<<LOCKED_01>>` 写成 `&lt;&lt;LOCKED_01&gt;&gt;`，必须先解开再还原，
    否则乱码会直接露给用户。
    """
    return lock_shield.restore(html.unescape(text), lock_map).text


def _turn_out(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "session_id": row["session_id"],
        "turn_index": row["turn_index"],
        "stage": row["stage"],
        "raw_input": row["raw_input"],
        "reference_material": row.get("reference_material") or "",
        "previous_ai_output": row.get("previous_ai_output") or "",
        "locked_spans": _json_load(row.get("locked_spans_json"), {}),
        "local_analysis": _json_load(row.get("local_analysis_json"), {}),
        "clarifying_questions": _json_load(row.get("clarifying_questions_json"), []),
        "output_prompt": row.get("output_prompt") or "",
        "change_summary": row.get("change_summary") or "",
        "reasoning_text": row.get("reasoning_text") or "",
        "provider_id": row.get("provider_id"),
        "model_id": row.get("model_id"),
        "usage": _json_load(row.get("usage_json"), {}),
        "created_at": row["created_at"],
    }


def _session_out(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "mode": row["mode"],
        "depth": row["depth"],
        "output_mode": row["output_mode"],
        "scene": row["scene"],
        "is_starred": bool(row.get("is_starred", 0)),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


async def _active_profile() -> str:
    async with db_session() as db:
        cur = await db.execute(
            "SELECT content_md FROM user_profiles WHERE is_active = 1 ORDER BY version DESC LIMIT 1"
        )
        row = await cur.fetchone()
    return (row["content_md"] if row else "") or ""


async def _session_or_404(db, session_id: str) -> dict[str, Any]:
    cur = await db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,))
    row = row_to_dict(await cur.fetchone())
    if not row:
        raise HTTPException(status_code=404, detail="会话不存在")
    return row


async def _next_turn_index(db, session_id: str) -> int:
    cur = await db.execute(
        "SELECT COALESCE(MAX(turn_index), 0) AS m FROM session_turns WHERE session_id = ?",
        (session_id,),
    )
    row = await cur.fetchone()
    return int(row["m"]) + 1


def _auto_title(raw_input: str) -> str:
    text = " ".join(raw_input.strip().split())
    return text[:28] + ("…" if len(text) > 28 else "")


# ---------------------------------------------------------------- 本机整理（不联网）


@router.post("/local-parse")
async def local_parse(payload: LocalParseRequest) -> LocalParseResult:
    result = local_parser.parse(payload.raw_input, payload.reference_material, payload.mode)

    if payload.session_id:
        async with db_session() as db:
            session = await _session_or_404(db, payload.session_id)
            idx = await _next_turn_index(db, payload.session_id)
            await db.execute(
                "INSERT INTO session_turns (id, session_id, turn_index, stage, raw_input,"
                " reference_material, locked_spans_json, local_analysis_json, created_at)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    new_id(),
                    payload.session_id,
                    idx,
                    "local_parse",
                    payload.raw_input,
                    payload.reference_material,
                    json.dumps({s.placeholder: s.original for s in result.locked_spans}, ensure_ascii=False),
                    result.model_dump_json(),
                    now_iso(),
                ),
            )
            title = session["title"]
            if title in {"未命名需求", ""}:
                title = _auto_title(payload.raw_input)
            await db.execute(
                "UPDATE sessions SET title = ?, mode = ?, updated_at = ? WHERE id = ?",
                (title, payload.mode, now_iso(), payload.session_id),
            )

    return result


# ---------------------------------------------------------------- 模型精修（SSE）


@router.post("/sessions/{session_id}/refine")
async def refine(session_id: str, payload: RefineRequest) -> StreamingResponse:
    async with db_session() as db:
        await _session_or_404(db, session_id)
    model_row, provider = await load_model_with_provider(payload.model_record_id)
    if not provider["is_enabled"]:
        raise HTTPException(status_code=400, detail="该 Provider 已被停用")
    if not model_row["is_enabled"]:
        raise HTTPException(status_code=400, detail="该模型已被停用")

    masked_input, lock_map = lock_shield.mask(payload.raw_input)
    precheck = lock_shield.verify_masked_input(masked_input, lock_map)
    profile = await _active_profile()

    system = prompt_builder.build_system_prompt(
        mode=payload.mode,
        depth=payload.depth,
        output_mode=payload.output_mode,
        scene=payload.scene,
        user_profile=profile,
    )
    user_message = prompt_builder.build_user_message(
        masked_input=masked_input,
        reference_material=payload.reference_material,
        previous_ai_output=payload.previous_ai_output,
        user_correction=payload.user_correction,
        answers=payload.answers,
        mode=payload.mode,
    )

    params: dict[str, Any] = _json_load(model_row.get("default_params_json"), {})
    params.update(payload.override_params or {})
    params.setdefault("temperature", 0.3)

    meta = {
        "locked_count": lock_map.count,
        "locked_placeholders": lock_map.placeholders(),
        "model_record_id": model_row["id"],
        "model_id": model_row["model_id"],
        "model_display_name": model_row["display_name"] or model_row["model_id"],
        "provider_name": provider["name"],
        "estimated_tokens": prompt_builder.estimate_tokens(system + user_message),
        "precheck_problems": precheck,
    }

    async def event_stream() -> AsyncIterator[str]:
        yield _sse("meta", meta)
        raw = ""
        reasoning = ""
        stats: llm_client.StreamStats | None = None
        try:
            async for kind, delta, st in llm_client.stream_chat(
                provider=provider,
                model_id=model_row["model_id"],
                system=system,
                user=user_message,
                params=params,
            ):
                if kind == "reasoning" and delta:
                    reasoning += delta
                    yield _sse("reasoning", {"text": delta})
                elif kind == "content" and delta:
                    raw += delta
                    yield _sse("delta", {"text": delta})
                if st is not None:
                    stats = st
        except llm_client.LLMError as exc:
            yield _sse("error", exc.to_dict())
            return

        parsed = prompt_builder.parse_output(raw)
        restored = lock_shield.restore(parsed["draft_prompt"], lock_map)
        if not restored.passed:
            # 模型可能把占位符写成了 HTML 转义形式，先解开再试一次还原
            retry = lock_shield.restore(html.unescape(parsed["draft_prompt"]), lock_map)
            if retry.passed:
                retry.warnings.append("模型把占位符写成了 HTML 转义形式，已解开后按原句还原")
                restored = retry

        questions = [
            q.model_copy(
                update={
                    "question": _clean_aux(q.question, lock_map),
                    "options": [
                        o.model_copy(
                            update={
                                "label": _clean_aux(o.label, lock_map),
                                "value": _clean_aux(o.value, lock_map),
                                "reason": _clean_aux(o.reason, lock_map) if o.reason else "",
                            }
                        )
                        for o in q.options
                    ],
                }
            )
            for q in parsed["questions"]
        ]

        usage: dict[str, Any] = {
            "prompt_tokens": stats.prompt_tokens if stats else None,
            "completion_tokens": stats.completion_tokens if stats else None,
            "latency_ms": stats.latency_ms if stats else None,
            "ttft_ms": stats.ttft_ms if stats else None,
            "first_token_ms": stats.first_token_ms if stats else None,
            "reasoning_chars": len(reasoning),
        }
        if parsed["parse_degraded"]:
            restored.warnings.append("模型未按约定的 XML 区块输出，已整体作为正文返回，请人工检查格式。")

        result = {
            "questions": questions,
            "draft_prompt": restored.text,
            "missing_materials": [_clean_aux(m, lock_map) for m in parsed["missing_materials"]],
            "change_notes": [_clean_aux(c, lock_map) for c in parsed["change_notes"]],
            "lock_check_passed": restored.passed,
            "lock_warnings": restored.warnings,
            "usage": usage,
            "reasoning": reasoning,
            "parse_degraded": parsed["parse_degraded"],
        }

        # 落库
        try:
            async with db_session() as db:
                idx = await _next_turn_index(db, session_id)
                await db.execute(
                    "INSERT INTO session_turns (id, session_id, turn_index, stage, raw_input,"
                    " reference_material, previous_ai_output, locked_spans_json, local_analysis_json,"
                    " clarifying_questions_json, output_prompt, change_summary, provider_id, model_id,"
                    " usage_json, reasoning_text, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        new_id(),
                        session_id,
                        idx,
                        "llm_refine",
                        payload.raw_input,
                        payload.reference_material,
                        payload.previous_ai_output,
                        json.dumps(lock_map.spans, ensure_ascii=False),
                        json.dumps(
                            {"answers": payload.answers, "user_correction": payload.user_correction},
                            ensure_ascii=False,
                        ),
                        json.dumps([q.model_dump() for q in questions], ensure_ascii=False),
                        restored.text,
                        "\n".join(parsed["change_notes"]),
                        provider["id"],
                        model_row["id"],
                        json.dumps(usage, ensure_ascii=False),
                        reasoning,
                        now_iso(),
                    ),
                )
                cur = await db.execute("SELECT title FROM sessions WHERE id = ?", (session_id,))
                row = await cur.fetchone()
                title = row["title"] if row else ""
                if title in {"未命名需求", ""}:
                    title = _auto_title(payload.raw_input)
                await db.execute(
                    "UPDATE sessions SET title = ?, mode = ?, depth = ?, output_mode = ?, scene = ?,"
                    " updated_at = ? WHERE id = ?",
                    (
                        title,
                        payload.mode,
                        payload.depth,
                        payload.output_mode,
                        payload.scene,
                        now_iso(),
                        session_id,
                    ),
                )
        except Exception as exc:  # noqa: BLE001
            yield _sse("error", {"message": "结果落库失败", "hint": str(exc), "status": None})
            return

        yield _sse("result", result)

    return StreamingResponse(event_stream(), headers=SSE_HEADERS, media_type="text/event-stream")


# ---------------------------------------------------------------- 会话管理


@router.get("/sessions")
async def list_sessions(q: str | None = None, starred: bool = False) -> dict[str, Any]:
    async with db_session() as db:
        sql = "SELECT * FROM sessions"
        args: list[Any] = []
        where: list[str] = []
        if starred:
            where.append("is_starred = 1")
        if q and q.strip():
            kw = f"%{q.strip()}%"
            where.append(
                "id IN (SELECT session_id FROM session_turns WHERE raw_input LIKE ?"
                " OR output_prompt LIKE ? OR reference_material LIKE ?)"
                " OR title LIKE ?"
            )
            args += [kw, kw, kw, kw]
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY is_starred DESC, updated_at DESC"
        cur = await db.execute(sql, args)
        rows = rows_to_dicts(await cur.fetchall())

        # 附带每个会话的最后一轮产物摘要，便于侧边栏预览
        for row in rows:
            cur = await db.execute(
                "SELECT output_prompt, raw_input FROM session_turns WHERE session_id = ?"
                " ORDER BY turn_index DESC LIMIT 1",
                (row["id"],),
            )
            last = await cur.fetchone()
            row["preview"] = ""
            if last:
                row["preview"] = (last["output_prompt"] or last["raw_input"] or "")[:80]
    return {"items": [_session_out(r) | {"preview": r.get("preview", "")} for r in rows]}


@router.post("/sessions", status_code=201)
async def create_session(payload: SessionCreate) -> dict[str, Any]:
    sid = new_id()
    ts = now_iso()
    async with db_session() as db:
        await db.execute(
            "INSERT INTO sessions (id, title, mode, depth, output_mode, scene, is_starred,"
            " created_at, updated_at) VALUES (?,?,?,?,?,?,0,?,?)",
            (sid, payload.title or "未命名需求", payload.mode, payload.depth, payload.output_mode, payload.scene, ts, ts),
        )
        cur = await db.execute("SELECT * FROM sessions WHERE id = ?", (sid,))
        row = row_to_dict(await cur.fetchone())
    return _session_out(row)  # type: ignore[arg-type]


@router.get("/sessions/{session_id}")
async def get_session(session_id: str) -> dict[str, Any]:
    async with db_session() as db:
        session = await _session_or_404(db, session_id)
        cur = await db.execute(
            "SELECT * FROM session_turns WHERE session_id = ? ORDER BY turn_index ASC",
            (session_id,),
        )
        turns = rows_to_dicts(await cur.fetchall())
    return _session_out(session) | {"turns": [_turn_out(t) for t in turns]}


@router.patch("/sessions/{session_id}")
async def update_session(session_id: str, payload: SessionUpdate) -> dict[str, Any]:
    async with db_session() as db:
        await _session_or_404(db, session_id)
        fields: list[str] = []
        values: list[Any] = []
        if payload.title is not None:
            fields.append("title = ?")
            values.append(payload.title.strip() or "未命名需求")
        for key in ("mode", "depth", "output_mode", "scene"):
            value = getattr(payload, key)
            if value is not None:
                fields.append(f"{key} = ?")
                values.append(value)
        if payload.is_starred is not None:
            fields.append("is_starred = ?")
            values.append(1 if payload.is_starred else 0)
        if fields:
            fields.append("updated_at = ?")
            values.append(now_iso())
            values.append(session_id)
            await db.execute(f"UPDATE sessions SET {', '.join(fields)} WHERE id = ?", values)
        cur = await db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,))
        row = row_to_dict(await cur.fetchone())
    return _session_out(row)  # type: ignore[arg-type]


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str) -> dict[str, Any]:
    async with db_session() as db:
        await _session_or_404(db, session_id)
        await db.execute("DELETE FROM session_turns WHERE session_id = ?", (session_id,))
        await db.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
    return {"ok": True}

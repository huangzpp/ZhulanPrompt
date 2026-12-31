"""工作台：本机整理（追问 → 成稿）、发送预览、模型精修（校验链）、版本历史与导出。

对齐参考实现（逐岚·明意）的流程：
写原话 → 本机追问 → 本机成稿 →（可选）发送预览 → 模型精修 → 后置校验 → 产物与版本
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import time
from typing import Any, AsyncIterator

from fastapi import APIRouter, HTTPException, Query, Request as FastAPIRequest
from fastapi.responses import PlainTextResponse, StreamingResponse

from ..db import MAX_VERSIONS, db_session, new_id, now_iso, row_to_dict, rows_to_dicts
from ..schemas import (
    AdviceOut,
    ClarifyApiRequest,
    LocalParseRequest,
    LocalParseResult,
    ManualSaveRequest,
    PlanResult,
    PreviewRequest,
    PreviewResult,
    QuestionOut,
    RefineStateRequest,
    SessionCreate,
    SessionUpdate,
    WorkbenchState,
)
from ..services import (
    composer,
    export,
    integrity,
    llm_client,
    local_parser,
    lock_shield,
    measures,
    modelwriter,
    privacy,
    reviewguide,
    rules,
    submission,
)
from ..services.advice import Advice, Question
from ..services.ctx import Request
from .providers import load_model_with_provider

router = APIRouter(prefix="/api/v1", tags=["clarify"])

SSE_HEADERS = {
    "Content-Type": "text/event-stream; charset=utf-8",
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    # 防止局域网前置 Nginx/Caddy 缓冲流式输出导致前端卡死
    "X-Accel-Buffering": "no",
}

MULTI_QUESTION_IDS = {"reference", "priority", "check", "challenge", "speed", "audience"}


# ---------------------------------------------------------------- 基础工具


def _json_default(obj: Any) -> Any:
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    return str(obj)


def _sse(event: str, data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=False, default=_json_default)
    return f"event: {event}\ndata: {payload}\n\n"


def _json_load(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return fallback


def _clean_aux(text: str, lock_map: lock_shield.LockMap) -> str:
    """辅助字段也要还原锁词，并解开模型常见的 HTML 转义。"""
    return lock_shield.restore(html.unescape(text), lock_map).text


_LOCK_MARK = re.compile(r"\[\[(.+?)\]\]", re.DOTALL)


def _strip_lock_marks(text: str) -> str:
    return _LOCK_MARK.sub(r"\1", text)


def _question_out(q: Question, r: Request) -> QuestionOut:
    recommended = rules.recommendation(q)
    return QuestionOut(
        id=q.id,
        text=q.text,
        options=list(q.options),
        reason=q.reason,
        prerequisite=q.prerequisite,
        multi=q.id in MULTI_QUESTION_IDS,
        recommended=recommended is not None,
        recommended_option=recommended,
        answered=r.decisions.get(q.id),
        skipped=q.id in r.skipped,
    )


def _advice_out(advice: Advice, r: Request | None = None) -> AdviceOut:
    base = r if r is not None else Request()
    return AdviceOut(
        body=advice.body,
        explanation=advice.explanation,
        interpretation=advice.interpretation,
        notes=list(advice.notes),
        model=advice.model,
        usage=advice.usage or {},
        questions=[_question_out(q, base) for q in advice.questions],
    )


def _session_out(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "mode": row.get("mode", "clarify"),
        "depth": row.get("depth", "smart"),
        "output": row.get("output", "general"),
        "scenario": row.get("scenario", "auto"),
        "voice": row.get("voice", "natural"),
        "target": row.get("target", "any"),
        "language": row.get("language", "chinese"),
        "guidance": row.get("guidance") or "",
        "incognito": bool(row.get("incognito", 0)),
        "state": _json_load(row.get("state_json"), {}),
        "is_starred": bool(row.get("is_starred", 0)),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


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
        "decisions": _json_load(row.get("decisions_json"), {}),
        "skipped": _json_load(row.get("skipped_json"), []),
        "questions": _json_load(row.get("questions_json"), []),
        "notes": _json_load(row.get("notes_json"), []),
        "intent": row.get("intent") or "",
        "explanation": row.get("explanation") or "",
        "settings": _json_load(row.get("settings_json"), {}),
        "supplement": row.get("supplement") or "",
        "source_model": row.get("source_model") or "",
        "provider_id": row.get("provider_id"),
        "model_id": row.get("model_id"),
        "usage": _json_load(row.get("usage_json"), {}),
        "created_at": row["created_at"],
    }


def _version_out(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "seq": row["seq"],
        "body": row["body"],
        "settings": _json_load(row.get("settings_json"), {}),
        "notes": _json_load(row.get("notes_json"), []),
        "intent": row.get("intent") or "",
        "explanation": row.get("explanation") or "",
        "source_model": row.get("source_model") or "",
        "supplement": row.get("supplement") or "",
        "created_at": row["created_at"],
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


# ---------------------------------------------------------------- 状态 → Request


def build_request(state: WorkbenchState) -> tuple[Request, str, lock_shield.LockMap]:
    masked_input, lock_map = lock_shield.mask(state.input)
    r = Request(
        input=state.input,
        kind=state.kind,
        facts=state.facts,
        previous=state.previous,
        correction=state.correction,
        depth=state.depth,
        output=state.output,
        scenario=state.scenario,
        voice=state.voice,
        target=state.target,
        language=state.language,
        decisions=dict(state.decisions),
        skipped=set(state.skipped),
        guidance=state.guidance,
        locked_spans=list(lock_map.spans.values()),
    )
    return r, masked_input, lock_map


def _privacy_state(r: Request) -> tuple[privacy.Privacy, bool]:
    return privacy.assess(r.content), privacy.unfinished_private_field(r.content)


def _settings_snapshot(r: Request, source_model: str | None = None) -> dict[str, Any]:
    return {
        "kind": r.kind,
        "depth": r.depth,
        "output": r.output,
        "scenario": r.scenario,
        "voice": r.voice,
        "target": r.target,
        "language": r.language,
        "guidance": r.guidance,
        "decisions": dict(r.decisions),
        "skipped": sorted(r.skipped),
        "locked_spans": list(r.locked_spans),
        "source_model": source_model or "",
    }


async def _save_state(db, session_id: str, state: WorkbenchState, title_hint: str = "") -> None:
    """把工作台状态与设置写回会话（不产生历史轮次）。"""
    await db.execute(
        "UPDATE sessions SET mode = ?, depth = ?, output = ?, scenario = ?, voice = ?, target = ?,"
        " language = ?, guidance = ?, state_json = ?, updated_at = ? WHERE id = ?",
        (
            "rectify" if state.kind == "repair" else "clarify",
            state.depth,
            state.output,
            state.scenario,
            state.voice,
            state.target,
            state.language,
            state.guidance,
            json.dumps(state.model_dump(), ensure_ascii=False),
            now_iso(),
            session_id,
        ),
    )
    if title_hint:
        cur = await db.execute("SELECT title FROM sessions WHERE id = ?", (session_id,))
        row = await cur.fetchone()
        if row and row["title"] in {"未命名需求", ""}:
            await db.execute(
                "UPDATE sessions SET title = ? WHERE id = ?", (_auto_title(title_hint), session_id)
            )


async def _publish(
    db,
    session_id: str,
    r: Request,
    advice: Advice,
    *,
    stage: str,
    lock_map: lock_shield.LockMap | None = None,
    provider_id: str | None = None,
    model_id: str | None = None,
    usage: dict[str, Any] | None = None,
    reasoning: str = "",
    supplement: str = "",
) -> int:
    """写入一轮产物并追加版本历史；返回版本序号。"""
    idx = await _next_turn_index(db, session_id)
    settings = _settings_snapshot(r, advice.model)
    await db.execute(
        "INSERT INTO session_turns (id, session_id, turn_index, stage, raw_input, reference_material,"
        " previous_ai_output, locked_spans_json, local_analysis_json, clarifying_questions_json,"
        " output_prompt, change_summary, provider_id, model_id, usage_json, reasoning_text,"
        " decisions_json, skipped_json, questions_json, notes_json, intent, explanation,"
        " settings_json, supplement, source_model, created_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            new_id(),
            session_id,
            idx,
            stage,
            r.input,
            r.facts,
            r.previous,
            json.dumps(lock_map.spans if lock_map else {}, ensure_ascii=False),
            json.dumps({"correction": r.correction}, ensure_ascii=False),
            json.dumps([q.to_dict() for q in advice.questions], ensure_ascii=False),
            advice.body,
            advice.explanation,
            provider_id,
            model_id,
            json.dumps(usage or {}, ensure_ascii=False),
            reasoning,
            json.dumps(r.decisions, ensure_ascii=False),
            json.dumps(sorted(r.skipped), ensure_ascii=False),
            json.dumps([q.to_dict() for q in advice.questions], ensure_ascii=False),
            json.dumps(advice.notes, ensure_ascii=False),
            advice.interpretation,
            advice.explanation,
            json.dumps(settings, ensure_ascii=False),
            supplement,
            advice.model or "",
            now_iso(),
        ),
    )

    cur = await db.execute(
        "SELECT COALESCE(MAX(seq), 0) AS m FROM session_versions WHERE session_id = ?", (session_id,)
    )
    row = await cur.fetchone()
    seq = int(row["m"]) + 1

    # 同一份正文不重复入版本（反复点「本机整理」不应刷屏）
    cur = await db.execute(
        "SELECT seq, body FROM session_versions WHERE session_id = ? ORDER BY seq DESC LIMIT 1",
        (session_id,),
    )
    last = await cur.fetchone()
    if last and (last["body"] or "") == advice.body:
        return int(last["seq"])

    await db.execute(
        "INSERT INTO session_versions (id, session_id, seq, body, settings_json, notes_json, intent,"
        " explanation, source_model, supplement, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            new_id(),
            session_id,
            seq,
            advice.body,
            json.dumps(settings, ensure_ascii=False),
            json.dumps(advice.notes, ensure_ascii=False),
            advice.interpretation,
            advice.explanation,
            advice.model or "",
            supplement,
            now_iso(),
        ),
    )
    await db.execute(
        "DELETE FROM session_versions WHERE session_id = ? AND seq <= ?",
        (session_id, seq - MAX_VERSIONS),
    )

    cur = await db.execute("SELECT title FROM sessions WHERE id = ?", (session_id,))
    row = await cur.fetchone()
    title = row["title"] if row else ""
    if title in {"未命名需求", ""}:
        title = _auto_title(r.input)
    await db.execute(
        "UPDATE sessions SET title = ?, mode = ?, depth = ?, output = ?, scenario = ?, voice = ?,"
        " target = ?, language = ?, guidance = ?, updated_at = ? WHERE id = ?",
        (
            title,
            "rectify" if r.kind == "repair" else "clarify",
            r.depth,
            r.output,
            r.scenario,
            r.voice,
            r.target,
            r.language,
            r.guidance,
            now_iso(),
            session_id,
        ),
    )
    return seq


def _will_save(session_row: dict[str, Any], level: privacy.Privacy, incomplete: bool, text: str = "") -> bool:
    if bool(session_row.get("incognito", 0)):
        return False
    if incomplete:
        return False
    if level is privacy.Privacy.NORMAL:
        return True
    if level is privacy.Privacy.INTERNAL_DATA and text and privacy.is_private_ip_only(text):
        return True
    return False


# ---------------------------------------------------------------- 本机扫描（旧接口，保留）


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


# ---------------------------------------------------------------- 本机整理（追问 → 成稿）


def _plan_payload(r: Request, session_row: dict[str, Any]) -> PlanResult:
    started = time.perf_counter()
    level, incomplete = _privacy_state(r)
    issue = r.issue
    questions = rules.questions(r)
    outstanding = [q.id for q in rules.pending(r, questions)]

    draft: Advice | None = None
    if issue is None and level is not privacy.Privacy.CREDENTIAL:
        draft = composer.compose(r, questions=questions)

    analysis = local_parser.parse(r.input, r.facts, "clarify")

    ip_only = privacy.is_private_ip_only(r.content) if level is privacy.Privacy.INTERNAL_DATA else False

    return PlanResult(
        privacy=level.value,
        privacy_message=level.message,
        incomplete_private_input=incomplete,
        issue=issue,
        can_send=issue is None and (level is privacy.Privacy.NORMAL or ip_only) and not incomplete,
        will_save=_will_save(session_row, level, incomplete, r.content),
        scenario=r.active_scenario,
        literal=integrity.literal_task(r),
        questions=[_question_out(q, r) for q in questions],
        outstanding=outstanding,
        draft=_advice_out(draft, r) if draft else None,
        review_prompts=reviewguide.prompts(r),
        locked_spans=analysis.locked_spans,
        constraints=analysis.constraints,
        numerics=analysis.numerics,
        missing=analysis.missing,
        elapsed_ms=round((time.perf_counter() - started) * 1000, 2),
    )


class PrivacyCheckRequest(WorkbenchState):
    model_record_id: str | None = None


@router.post("/privacy-check")
async def privacy_check(payload: PrivacyCheckRequest) -> dict[str, Any]:
    """输入时的实时隐私评估：不写历史、不外发，只回传级别与提示。"""
    r, _masked, _lock_map = build_request(payload)
    level, incomplete = _privacy_state(r)
    hit_reasons = privacy.reasons(r.content)
    ip_only = privacy.is_private_ip_only(r.content) if level is privacy.Privacy.INTERNAL_DATA else False
    is_local = False
    if payload.model_record_id:
        try:
            _model_row, provider = await load_model_with_provider(payload.model_record_id)
            is_local = llm_client.is_local_or_private_endpoint(provider["base_url"])
        except HTTPException:
            is_local = False
    can_override = level is privacy.Privacy.INTERNAL_DATA and not incomplete
    if level is privacy.Privacy.INTERNAL_DATA and ip_only and is_local and not incomplete:
        message = "含内网 IP，当前目标为局域网/本地模型，可直接精修。"
        can_send = r.issue is None
    else:
        message = level.message or ("可能含未写完的联系方式或凭据，当前内容仅在内存保留。" if incomplete else "")
        can_send = privacy.can_share(r.content, allow_private_ip=is_local) and r.issue is None
    return {
        "privacy": level.value,
        "message": message,
        "incomplete": incomplete,
        "can_send": can_send,
        "private_ip_only": ip_only,
        "is_local_provider": is_local,
        "can_override_internal": can_override,
        "privacy_reasons": hit_reasons,
        "issue": r.issue,
    }


@router.put("/sessions/{session_id}/draft")
async def save_draft(session_id: str, state: WorkbenchState) -> dict[str, Any]:
    """草稿自动保存：只更新工作台状态，不产生轮次与版本。

    隐私闸门与正式保存一致：无痕、敏感内容、未写完的私密字段都不落库；
    仅命中内网 IP 的需求允许保存在本机局域网 SQLite。
    """
    async with db_session() as db:
        session = await _session_or_404(db, session_id)
        if bool(session.get("incognito", 0)):
            return {"saved": False, "reason": "无痕模式不写历史"}
        r, _masked, _lock_map = build_request(state)
        level, incomplete = _privacy_state(r)
        if not _will_save(session, level, incomplete, r.content):
            return {"saved": False, "reason": level.message or "可能含未写完的联系方式或凭据，暂不保存"}
        await _save_state(db, session_id, state, title_hint=state.input)
    return {"saved": True, "reason": ""}


@router.post("/sessions/{session_id}/plan")
async def plan(session_id: str, state: WorkbenchState, publish: bool = Query(True)) -> PlanResult:
    async with db_session() as db:
        session = await _session_or_404(db, session_id)
        r, _masked, lock_map = build_request(state)
        result = _plan_payload(r, session)
        # 追问已清空时，本机成稿直接进入版本历史（与参考实现的 finishLocal 一致）
        # publish=false 用于载入会话时恢复追问与扫描结果，不产生新版本
        if publish and result.draft is not None and not result.outstanding and result.will_save:
            draft = composer.compose(r, questions=rules.questions(r))
            result.version_seq = await _publish(
                db, session_id, r, draft, stage="local", lock_map=lock_map
            )
        await _save_state(db, session_id, state, title_hint=state.input)
    return result


class AnswerRequest(WorkbenchState):
    question: dict[str, Any]
    value: str | None = None


@router.post("/sessions/{session_id}/answer")
async def answer(session_id: str, payload: AnswerRequest) -> PlanResult:
    """记录一个选择（value 为空表示跳过），并做权限冲突校验。"""
    async with db_session() as db:
        session = await _session_or_404(db, session_id)
        r, _masked, lock_map = build_request(payload)
        q = Question(
            id=str(payload.question.get("id", "")),
            text=str(payload.question.get("text", "")),
            options=[str(o) for o in (payload.question.get("options") or [])],
            reason=str(payload.question.get("reason", "")),
            prerequisite=payload.question.get("prerequisite"),
        )
        if q.id.startswith("ai.") and payload.value and integrity.conflicting_choice(q.text, payload.value, r):
            raise HTTPException(status_code=409, detail="这项选择和本轮限制冲突。请先修改原话或换一个选项。")
        local_questions = rules.questions(r)
        all_questions = local_questions + ([q] if q.id.startswith("ai.") else [])
        rules.answer(q, payload.value, r, all_questions)
        updated = payload.model_copy(
            update={"decisions": dict(r.decisions), "skipped": sorted(r.skipped)}
        )
        result = _plan_payload(r, session)
        if result.draft is not None and not result.outstanding and result.will_save:
            draft = composer.compose(r, questions=rules.questions(r))
            result.version_seq = await _publish(
                db, session_id, r, draft, stage="local", lock_map=lock_map
            )
        await _save_state(db, session_id, updated, title_hint=updated.input)
    return result


@router.post("/sessions/{session_id}/use-original")
async def use_original(session_id: str, state: WorkbenchState) -> dict[str, Any]:
    """沿用原话：只保留原话、材料和已确认选择，不改写。"""
    async with db_session() as db:
        session = await _session_or_404(db, session_id)
        r, _masked, lock_map = build_request(state)
        if r.issue:
            raise HTTPException(status_code=400, detail=r.issue)
        level, incomplete = _privacy_state(r)
        if level is privacy.Privacy.CREDENTIAL:
            raise HTTPException(status_code=400, detail=level.message)
        advice = reviewguide.original(r, questions=rules.questions(r))
        seq: int | None = None
        if _will_save(session, level, incomplete, r.content):
            seq = await _publish(db, session_id, r, advice, stage="use_original", lock_map=lock_map)
        await _save_state(db, session_id, state, title_hint=state.input)
    return {"advice": _advice_out(advice, r), "version_seq": seq, "saved": seq is not None}


@router.post("/sessions/{session_id}/manual-save")
async def manual_save(session_id: str, payload: ManualSaveRequest) -> dict[str, Any]:
    """手动微调产物正文后保存为新版本，并执行锁词完整性校验提醒。"""
    body = (payload.body or "").strip()
    if not body:
        raise HTTPException(status_code=400, detail="产物正文不能为空")
    async with db_session() as db:
        session = await _session_or_404(db, session_id)
        r, _masked, lock_map = build_request(payload)
        notes: list[str] = []
        lock_passed = True
        lock_warnings: list[str] = []
        if lock_map.count > 0:
            report = lock_shield.restore(body, lock_map)
            lock_passed = report.passed
            lock_warnings = report.warnings
            if not report.passed:
                notes.append("手动编辑后有锁定的原句未完整保留，请核对。")
        advice = Advice(
            body,
            explanation="已保存你的手动微调版本。",
            interpretation=r.correction.strip() if r.kind == "repair" else r.input,
            notes=notes,
        )
        level, incomplete = _privacy_state(r)
        seq: int | None = None
        if _will_save(session, level, incomplete, r.content):
            seq = await _publish(db, session_id, r, advice, stage="manual_edit", lock_map=lock_map)
        await _save_state(db, session_id, payload, title_hint=payload.input)
    return {
        "advice": _advice_out(advice, r),
        "version_seq": seq,
        "saved": seq is not None,
        "lock_check_passed": lock_passed,
        "lock_warnings": lock_warnings,
    }


# ---------------------------------------------------------------- 发送预览


def _preview_token(
    sub: submission.Submission,
    *,
    model_record_id: str = "",
    allow_internal: bool = False,
) -> str:
    raw = json.dumps(
        {
            "message": sub.message or "",
            "omitted": sub.omitted,
            "custom": [q.id for q in sub.custom],
            "model_record_id": model_record_id,
            "allow_internal": allow_internal,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _custom_questions(items: list[Any]) -> list[Question]:
    """把前端回传的模型追问还原成 Question（答案要带着问题文本一起发给模型）。"""
    result: list[Question] = []
    for item in items or []:
        data = item.model_dump() if hasattr(item, "model_dump") else dict(item)
        qid = str(data.get("id") or "")
        text = str(data.get("text") or "")
        if not qid.startswith("ai.") or not text:
            continue
        result.append(
            Question(
                qid,
                text,
                [str(o) for o in (data.get("options") or [])],
                str(data.get("reason") or ""),
                data.get("prerequisite"),
            )
        )
    return result


def _build_submission(
    r: Request,
    include_material: bool,
    include_preference: bool,
    include_decisions: bool,
    custom: list[Question] | None = None,
) -> submission.Submission:
    return submission.Submission.build(
        r,
        rules.questions(r) + list(custom or []),
        material=include_material,
        preference=include_preference,
        decisions=include_decisions,
    )


@router.post("/sessions/{session_id}/preview")
async def preview(session_id: str, payload: PreviewRequest) -> PreviewResult:
    async with db_session() as db:
        await _session_or_404(db, session_id)
        r, masked_input, lock_map = build_request(payload)
        level, incomplete = _privacy_state(r)
        hit_reasons = privacy.reasons(r.content)
        ip_only = privacy.is_private_ip_only(r.content) if level is privacy.Privacy.INTERNAL_DATA else False
        can_override = level is privacy.Privacy.INTERNAL_DATA and not incomplete
        issue = r.issue

        model_name = ""
        provider_name = ""
        is_local = False
        if payload.model_record_id:
            try:
                model_row, provider = await load_model_with_provider(payload.model_record_id)
                model_name = model_row["display_name"] or model_row["model_id"]
                provider_name = provider["name"]
                is_local = llm_client.is_local_or_private_endpoint(provider["base_url"])
            except HTTPException:
                pass

        sub = _build_submission(
            r,
            payload.include_material,
            payload.include_preference,
            payload.include_decisions,
            _custom_questions(payload.custom_questions),
        )
        allow_private_ip = is_local
        allow_internal = bool(payload.allow_internal)
        message: str | None = None
        if issue is None and privacy.can_share(
            r.content,
            allow_private_ip=allow_private_ip,
            allow_internal=allow_internal,
        ):
            try:
                message = modelwriter.prepare(
                    sub.request,
                    sub.custom,
                    masked_input=masked_input,
                    allow_private_ip=allow_private_ip,
                    allow_internal=allow_internal,
                ).user
            except modelwriter.ModelError as exc:
                issue = exc.problem.message

        estimated = 0
        if message and payload.model_record_id:
            estimated = (len(modelwriter.instructions(sub.request)) + len(message)) // 3

        privacy_msg = ""
        if level is privacy.Privacy.INTERNAL_DATA and ip_only and is_local and not incomplete:
            privacy_msg = "含内网 IP，当前目标为局域网/本地模型，可直接发送。"
        elif level is privacy.Privacy.INTERNAL_DATA and allow_internal and not incomplete:
            privacy_msg = "你已确认放行包含内部/敏感提示的内容。"
        else:
            privacy_msg = level.message or (
                "可能含未写完的联系方式或凭据，已暂停外发。" if incomplete else ""
            )

        result = PreviewResult(
            can_send=message is not None,
            privacy=level.value,
            privacy_message=privacy_msg,
            private_ip_only=ip_only,
            is_local_provider=is_local,
            can_override_internal=can_override,
            privacy_reasons=hit_reasons,
            issue=issue,
            sections=sub.sections,
            payload=message or "",
            omitted=sub.omitted,
            token=_preview_token(
                sub,
                model_record_id=payload.model_record_id or "",
                allow_internal=allow_internal,
            )
            if message
            else "",
            model_display_name=model_name,
            provider_name=provider_name,
            estimated_tokens=estimated,
            locked_count=lock_map.count,
        )
        await _save_state(db, session_id, payload, title_hint=payload.input)
    return result


# ---------------------------------------------------------------- 模型精修（SSE）


def _restore_body_with_fallback(body: str, raw_input: str, lock_map: lock_shield.LockMap) -> tuple[lock_shield.RestoreReport, str]:
    """还原占位符锁词：先原样还原，失败时再尝试 html.unescape，避免误改正文实体字符。"""
    if body == raw_input:
        return lock_shield.RestoreReport(text=body, passed=True, warnings=[]), _strip_lock_marks(body)
    direct = lock_shield.restore(body, lock_map)
    if direct.passed or lock_map.count == 0:
        return direct, direct.text
    unescaped = lock_shield.restore(html.unescape(body), lock_map)
    if unescaped.passed:
        return unescaped, unescaped.text
    return direct, direct.text


@router.post("/sessions/{session_id}/refine")
async def refine(
    session_id: str,
    payload: RefineStateRequest,
    http_request: FastAPIRequest,
) -> StreamingResponse:
    async with db_session() as db:
        session = await _session_or_404(db, session_id)
        incognito = bool(session.get("incognito", 0))

    r, masked_input, lock_map = build_request(payload)
    level, incomplete = _privacy_state(r)
    if r.issue:
        raise HTTPException(status_code=400, detail=r.issue)

    model_row, provider = await load_model_with_provider(payload.model_record_id)
    if not provider["is_enabled"] or not model_row["is_enabled"]:
        raise HTTPException(status_code=400, detail="该模型或 Provider 已被停用")

    is_local = llm_client.is_local_or_private_endpoint(provider["base_url"])
    allow_private_ip = is_local
    allow_internal = bool(payload.allow_internal)
    ip_only = privacy.is_private_ip_only(r.content) if level is privacy.Privacy.INTERNAL_DATA else False

    if not privacy.can_share(
        r.content,
        allow_private_ip=allow_private_ip,
        allow_internal=allow_internal,
    ):
        raise HTTPException(
            status_code=400, detail=level.message or "可能含未写完的联系方式或凭据，已暂停外发。"
        )

    sub = _build_submission(
        r,
        payload.include_material,
        payload.include_preference,
        payload.include_decisions,
        _custom_questions(payload.custom_questions),
    )
    expected_token = _preview_token(
        sub,
        model_record_id=payload.model_record_id,
        allow_internal=allow_internal,
    )
    if payload.preview_token != expected_token:
        raise HTTPException(status_code=409, detail="需求、模型或选择已变化。请重新核对后再发送。")

    try:
        prepared = modelwriter.prepare(
            sub.request,
            sub.custom,
            masked_input=masked_input,
            allow_private_ip=allow_private_ip,
            allow_internal=allow_internal,
        )
    except modelwriter.ModelError as exc:
        raise HTTPException(status_code=400, detail=exc.problem.message) from exc

    profile = await _active_profile()
    system = prepared.system
    if profile.strip():
        system += (
            "\n\n<user_preferences>\n以下是用户的长期偏好（长期生效）：\n\n"
            + profile.strip()
            + "\n\n本轮用户的显式要求优先级高于以上长期偏好。\n</user_preferences>"
        )

    params: dict[str, Any] = _json_load(model_row.get("default_params_json"), {})
    params.update(payload.override_params or {})
    params.setdefault("temperature", 0.3)
    # 思考型模型的推理过程也占额度，给足空间避免正文被截断
    params.setdefault("max_tokens", 8192)

    meta = {
        "locked_count": lock_map.count,
        "locked_placeholders": lock_map.placeholders(),
        "model_record_id": model_row["id"],
        "model_id": model_row["model_id"],
        "model_display_name": model_row["display_name"] or model_row["model_id"],
        "provider_name": provider["name"],
        "estimated_tokens": (len(system) + len(prepared.user)) // 3,
        "omitted": sub.omitted,
    }

    async def event_stream() -> AsyncIterator[str]:
        yield _sse("meta", meta)
        raw = ""
        reasoning = ""
        stats: llm_client.StreamStats | None = None
        disconnected = False
        try:
            async for kind, delta, st in llm_client.stream_chat(
                provider=provider,
                model_id=model_row["model_id"],
                system=system,
                user=prepared.user,
                params=params,
            ):
                if await http_request.is_disconnected():
                    disconnected = True
                    break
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

        if disconnected:
            return

        usage: dict[str, Any] = {
            "prompt_tokens": stats.prompt_tokens if stats else None,
            "completion_tokens": stats.completion_tokens if stats else None,
            "latency_ms": stats.latency_ms if stats else None,
            "ttft_ms": stats.ttft_ms if stats else None,
            "first_token_ms": stats.first_token_ms if stats else None,
            "reasoning_chars": len(reasoning),
        }

        try:
            advice = modelwriter.decode(
                raw,
                r,
                model=model_row["model_id"],
                lock_check=(
                    (lambda body: lock_shield.restore(body, lock_map).passed
                     or lock_shield.restore(html.unescape(body), lock_map).passed)
                    if lock_map.count > 0
                    else None
                ),
            )
        except modelwriter.ModelError as exc:
            yield _sse(
                "error",
                {"message": exc.problem.message, "code": exc.problem.value, "hint": "", "status": None},
            )
            return

        restored, body = _restore_body_with_fallback(advice.body, r.input, lock_map)
        notes = [_clean_aux(n, lock_map) for n in advice.notes]
        if allow_internal and level is privacy.Privacy.INTERNAL_DATA and not (is_local and ip_only):
            notes.insert(0, "本次由用户确认放行了含内部/敏感提示的内容。")
        questions = [
            Question(
                q.id,
                _clean_aux(q.text, lock_map),
                [_clean_aux(o, lock_map) for o in q.options],
                _clean_aux(q.reason, lock_map) if q.reason else "",
                q.prerequisite,
            )
            for q in advice.questions
        ]

        missing = measures.missing_measures(r.input, body)
        if missing and r.kind == "compose" and r.language == "chinese":
            notes.insert(0, "请核对精修稿中未原样出现的数字或单位 · " + "、".join(missing[:5]))

        advice = Advice(
            body,
            explanation=_clean_aux(advice.explanation, lock_map) if advice.explanation else "",
            interpretation=_clean_aux(advice.interpretation, lock_map) if advice.interpretation else "",
            notes=notes,
            model=advice.model,
            usage=usage,
            questions=questions,
        )

        try:
            advice = sub.reviewed(advice)
        except modelwriter.ModelError as exc:
            yield _sse(
                "error",
                {"message": exc.problem.message, "code": exc.problem.value, "hint": "", "status": None},
            )
            return

        seq: int | None = None
        if not incognito:
            try:
                async with db_session() as db:
                    seq = await _publish(
                        db,
                        session_id,
                        r,
                        advice,
                        stage="llm_refine",
                        lock_map=lock_map,
                        provider_id=provider["id"],
                        model_id=model_row["id"],
                        usage=usage,
                        reasoning=reasoning,
                    )
                    await _save_state(db, session_id, payload, title_hint=payload.input)
            except Exception as exc:  # noqa: BLE001
                yield _sse("error", {"message": "结果落库失败", "hint": str(exc), "status": None})
                return

        yield _sse(
            "result",
            {
                "advice": _advice_out(advice, r),
                "lock_check_passed": restored.passed,
                "lock_warnings": restored.warnings,
                "measures_missing": missing,
                "usage": usage,
                "version_seq": seq,
                "saved": seq is not None,
                "omitted": sub.omitted,
            },
        )

    return StreamingResponse(event_stream(), headers=SSE_HEADERS, media_type="text/event-stream")


# ---------------------------------------------------------------- 版本历史与导出


@router.get("/sessions/{session_id}/versions")
async def list_versions(session_id: str) -> dict[str, Any]:
    async with db_session() as db:
        await _session_or_404(db, session_id)
        cur = await db.execute(
            "SELECT * FROM session_versions WHERE session_id = ? ORDER BY seq DESC", (session_id,)
        )
        rows = rows_to_dicts(await cur.fetchall())
    return {"items": [_version_out(r) for r in rows]}


@router.post("/sessions/{session_id}/versions/{seq}/restore")
async def restore_version(session_id: str, seq: int) -> dict[str, Any]:
    async with db_session() as db:
        session = await _session_or_404(db, session_id)
        cur = await db.execute(
            "SELECT * FROM session_versions WHERE session_id = ? AND seq = ?", (session_id, seq)
        )
        row = row_to_dict(await cur.fetchone())
        if not row:
            raise HTTPException(status_code=404, detail="该版本不存在")

        settings = _json_load(row.get("settings_json"), {})
        state_data = _json_load(session.get("state_json"), {})
        state = WorkbenchState(**{k: v for k, v in state_data.items() if k in WorkbenchState.model_fields})
        # 恢复当时的设置与选择；版本不携带不同的原文
        for key in ("depth", "output", "scenario", "voice", "target", "language", "guidance"):
            if key in settings:
                setattr(state, key, settings[key])
        state.decisions = dict(settings.get("decisions") or {})
        state.skipped = list(settings.get("skipped") or [])

        r, _masked, lock_map = build_request(state)
        advice = Advice(
            row["body"],
            explanation="已恢复所选版本。请对照原话核对选择和操作范围。",
            interpretation=row.get("intent") or r.input,
            notes=[],
            model=row.get("source_model") or None,
        )
        level, incomplete = _privacy_state(r)
        new_seq: int | None = None
        if _will_save(session, level, incomplete, r.content):
            new_seq = await _publish(db, session_id, r, advice, stage="restore", lock_map=lock_map)
        await _save_state(db, session_id, state)
    return {
        "advice": _advice_out(advice, r),
        "version_seq": new_seq,
        "state": state.model_dump(),
        "saved": new_seq is not None,
    }


@router.get("/sessions/{session_id}/export")
async def export_session(
    session_id: str,
    format: str = Query("md", pattern="^(md|handoff|stages)$"),
    include_input: bool = False,
) -> Any:
    async with db_session() as db:
        session = await _session_or_404(db, session_id)
        cur = await db.execute(
            "SELECT * FROM session_turns WHERE session_id = ? AND output_prompt != ''"
            " ORDER BY turn_index DESC LIMIT 1",
            (session_id,),
        )
        turn = row_to_dict(await cur.fetchone())
        state_data = _json_load(session.get("state_json"), {})
        state = WorkbenchState(**{k: v for k, v in state_data.items() if k in WorkbenchState.model_fields})

    r, _masked, _lock_map = build_request(state)
    advice: Advice | None = None
    pending = True
    if turn:
        pending = (turn.get("raw_input") or "") != r.input
        advice = Advice(
            turn.get("output_prompt") or "",
            explanation=turn.get("explanation") or "",
            interpretation=turn.get("intent") or "",
            notes=_json_load(turn.get("notes_json"), []),
            model=turn.get("source_model") or None,
            questions=[
                Question(
                    q.get("id", ""),
                    q.get("text", ""),
                    list(q.get("options") or []),
                    q.get("reason", ""),
                    q.get("prerequisite"),
                )
                for q in _json_load(turn.get("questions_json"), [])
            ],
        )

    if format == "stages":
        parts = export.stages(advice.body if advice else "")
        return {"parts": parts, "complete": bool(parts)}

    if format == "handoff":
        text = export.handoff(r, advice, pending_revision=pending, include_input=include_input)
        return PlainTextResponse(text, media_type="text/markdown; charset=utf-8")

    return PlainTextResponse(
        advice.body if advice else r.input, media_type="text/markdown; charset=utf-8"
    )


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
            # 草稿态会话只有 state_json，没有轮次记录，搜索必须一并覆盖，且需括号防止与 starred 的 AND 错配
            where.append(
                "(id IN (SELECT session_id FROM session_turns WHERE raw_input LIKE ?"
                " OR output_prompt LIKE ? OR reference_material LIKE ?)"
                " OR title LIKE ? OR state_json LIKE ?)"
            )
            args += [kw, kw, kw, kw, kw]
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY is_starred DESC, updated_at DESC"
        cur = await db.execute(sql, args)
        rows = rows_to_dicts(await cur.fetchall())

        for row in rows:
            cur = await db.execute(
                "SELECT output_prompt, raw_input FROM session_turns WHERE session_id = ?"
                " ORDER BY turn_index DESC LIMIT 1",
                (row["id"],),
            )
            last = await cur.fetchone()
            cur = await db.execute(
                "SELECT COUNT(*) AS c FROM session_turns WHERE session_id = ?", (row["id"],)
            )
            turn_count = int((await cur.fetchone())["c"])
            cur = await db.execute(
                "SELECT COUNT(*) AS c FROM session_versions WHERE session_id = ?", (row["id"],)
            )
            version_count = int((await cur.fetchone())["c"])

            state = _json_load(row.get("state_json"), {})
            # 预览优先级：最近一轮产物 → 最近一轮原话 → 当前草稿原话
            preview = ""
            if last:
                preview = last["output_prompt"] or last["raw_input"] or ""
            if not preview.strip():
                preview = state.get("input") or ""
            row["preview"] = " ".join(preview.split())[:120]
            row["turn_count"] = turn_count
            row["version_count"] = version_count
            row["has_draft"] = bool((state.get("input") or "").strip())
    return {
        "items": [
            _session_out(r)
            | {
                "preview": r.get("preview", ""),
                "turn_count": r.get("turn_count", 0),
                "version_count": r.get("version_count", 0),
                "has_draft": r.get("has_draft", False),
            }
            for r in rows
        ]
    }


@router.post("/sessions", status_code=201)
async def create_session(payload: SessionCreate) -> dict[str, Any]:
    sid = new_id()
    ts = now_iso()
    state = WorkbenchState(
        depth=payload.depth,
        output=payload.output,
        scenario=payload.scenario,
        voice=payload.voice,
        target=payload.target,
        language=payload.language,
        guidance=payload.guidance,
        kind="repair" if payload.mode == "rectify" else "compose",
    )
    async with db_session() as db:
        await db.execute(
            "INSERT INTO sessions (id, title, mode, depth, output_mode, scene, output, scenario, voice,"
            " target, language, guidance, incognito, state_json, is_starred, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?,?)",
            (
                sid,
                payload.title or "未命名需求",
                payload.mode,
                payload.depth,
                "prompt",
                "auto",
                payload.output,
                payload.scenario,
                payload.voice,
                payload.target,
                payload.language,
                payload.guidance,
                1 if payload.incognito else 0,
                json.dumps(state.model_dump(), ensure_ascii=False),
                ts,
                ts,
            ),
        )
        cur = await db.execute("SELECT * FROM sessions WHERE id = ?", (sid,))
        row = row_to_dict(await cur.fetchone())
    return _session_out(row)  # type: ignore[arg-type]


@router.get("/sessions/{session_id}")
async def get_session(session_id: str) -> dict[str, Any]:
    async with db_session() as db:
        session = await _session_or_404(db, session_id)
        cur = await db.execute(
            "SELECT * FROM session_turns WHERE session_id = ? ORDER BY turn_index ASC", (session_id,)
        )
        turns = rows_to_dicts(await cur.fetchall())
        cur = await db.execute(
            "SELECT * FROM session_versions WHERE session_id = ? ORDER BY seq DESC", (session_id,)
        )
        versions = rows_to_dicts(await cur.fetchall())
    return _session_out(session) | {
        "turns": [_turn_out(t) for t in turns],
        "versions": [_version_out(v) for v in versions],
    }


@router.patch("/sessions/{session_id}")
async def update_session(session_id: str, payload: SessionUpdate) -> dict[str, Any]:
    async with db_session() as db:
        await _session_or_404(db, session_id)
        fields: list[str] = []
        values: list[Any] = []
        if payload.title is not None:
            fields.append("title = ?")
            values.append(payload.title.strip() or "未命名需求")
        for key in ("mode", "depth", "output", "scenario", "voice", "target", "language", "guidance"):
            value = getattr(payload, key)
            if value is not None:
                fields.append(f"{key} = ?")
                values.append(value)
        if payload.incognito is not None:
            fields.append("incognito = ?")
            values.append(1 if payload.incognito else 0)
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
        await db.execute("DELETE FROM session_versions WHERE session_id = ?", (session_id,))
        await db.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
    return {"ok": True}


# ---------------------------------------------------------------- 整库备份与导入


@router.get("/backup/export")
async def export_backup() -> dict[str, Any]:
    """导出整库 JSON 备份。出于安全考虑，Providers 剥离 api_key，不导出任何真实密钥。"""
    async with db_session() as db:
        cur = await db.execute("SELECT * FROM user_profiles ORDER BY version ASC")
        profiles = rows_to_dicts(await cur.fetchall())
        cur = await db.execute("SELECT * FROM sessions ORDER BY created_at ASC")
        sessions = rows_to_dicts(await cur.fetchall())
        cur = await db.execute("SELECT * FROM session_turns ORDER BY created_at ASC")
        turns = rows_to_dicts(await cur.fetchall())
        cur = await db.execute("SELECT * FROM session_versions ORDER BY created_at ASC")
        versions = rows_to_dicts(await cur.fetchall())
        cur = await db.execute("SELECT * FROM providers ORDER BY created_at ASC")
        provider_rows = rows_to_dicts(await cur.fetchall())
        cur = await db.execute("SELECT * FROM models ORDER BY created_at ASC")
        models = rows_to_dicts(await cur.fetchall())

    safe_providers = []
    for p in provider_rows:
        item = dict(p)
        item.pop("api_key", None)
        safe_providers.append(item)

    return {
        "schema_version": 1,
        "exported_at": now_iso(),
        "user_profiles": profiles,
        "sessions": sessions,
        "session_turns": turns,
        "session_versions": versions,
        "providers": safe_providers,
        "models": models,
    }


@router.post("/backup/import")
async def import_backup(payload: dict[str, Any]) -> dict[str, Any]:
    """增量合并导入整库 JSON 备份：不覆盖已有会话与现有 Provider 密钥。"""
    if not isinstance(payload, dict) or payload.get("schema_version") not in (1, None):
        raise HTTPException(status_code=400, detail="备份文件格式或版本不支持")

    counts = {
        "providers": 0,
        "models": 0,
        "user_profiles": 0,
        "sessions": 0,
        "session_turns": 0,
        "session_versions": 0,
    }

    async with db_session() as db:
        for p in payload.get("providers") or []:
            if not isinstance(p, dict) or not p.get("id") or not p.get("name") or not p.get("base_url"):
                continue
            cur = await db.execute(
                "INSERT OR IGNORE INTO providers (id, name, protocol, base_url, api_key,"
                " extra_headers_json, timeout_sec, is_enabled, created_at, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    p["id"],
                    p["name"],
                    p.get("protocol") or "openai_compatible",
                    p["base_url"],
                    "",
                    p.get("extra_headers_json") or "{}",
                    int(p.get("timeout_sec") or 120),
                    int(p.get("is_enabled", 1)),
                    p.get("created_at") or now_iso(),
                    p.get("updated_at") or now_iso(),
                ),
            )
            counts["providers"] += cur.rowcount or 0

        for m in payload.get("models") or []:
            if not isinstance(m, dict) or not m.get("id") or not m.get("provider_id") or not m.get("model_id"):
                continue
            cur = await db.execute("SELECT 1 FROM providers WHERE id = ?", (m["provider_id"],))
            if not await cur.fetchone():
                continue
            cur = await db.execute(
                "INSERT OR IGNORE INTO models (id, provider_id, model_id, display_name, tags_json,"
                " default_params_json, is_default, is_enabled, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    m["id"],
                    m["provider_id"],
                    m["model_id"],
                    m.get("display_name") or m["model_id"],
                    m.get("tags_json") or "[]",
                    m.get("default_params_json") or "{}",
                    0,
                    int(m.get("is_enabled", 1)),
                    m.get("created_at") or now_iso(),
                ),
            )
            counts["models"] += cur.rowcount or 0

        for prof in payload.get("user_profiles") or []:
            if not isinstance(prof, dict) or prof.get("version") is None:
                continue
            cur = await db.execute("SELECT 1 FROM user_profiles WHERE version = ?", (int(prof["version"]),))
            if await cur.fetchone():
                continue
            cur = await db.execute(
                "INSERT INTO user_profiles (version, content_md, onboarding_answers_json, is_active, created_at)"
                " VALUES (?,?,?,0,?)",
                (
                    int(prof["version"]),
                    prof.get("content_md") or "",
                    prof.get("onboarding_answers_json") or "{}",
                    prof.get("created_at") or now_iso(),
                ),
            )
            counts["user_profiles"] += cur.rowcount or 0

        for s in payload.get("sessions") or []:
            if not isinstance(s, dict) or not s.get("id"):
                continue
            cur = await db.execute(
                "INSERT OR IGNORE INTO sessions (id, title, mode, depth, output_mode, scene, output,"
                " scenario, voice, target, language, guidance, incognito, state_json, is_starred,"
                " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    s["id"],
                    s.get("title") or "未命名需求",
                    s.get("mode") or "clarify",
                    s.get("depth") or "smart",
                    s.get("output_mode") or "prompt",
                    s.get("scene") or "auto",
                    s.get("output") or "general",
                    s.get("scenario") or "auto",
                    s.get("voice") or "natural",
                    s.get("target") or "any",
                    s.get("language") or "chinese",
                    s.get("guidance") or "",
                    int(s.get("incognito", 0)),
                    s.get("state_json") or "{}",
                    int(s.get("is_starred", 0)),
                    s.get("created_at") or now_iso(),
                    s.get("updated_at") or now_iso(),
                ),
            )
            counts["sessions"] += cur.rowcount or 0

        for t in payload.get("session_turns") or []:
            if not isinstance(t, dict) or not t.get("id") or not t.get("session_id"):
                continue
            cur = await db.execute("SELECT 1 FROM sessions WHERE id = ?", (t["session_id"],))
            if not await cur.fetchone():
                continue
            cur = await db.execute(
                "INSERT OR IGNORE INTO session_turns (id, session_id, turn_index, stage, raw_input,"
                " reference_material, previous_ai_output, locked_spans_json, local_analysis_json,"
                " clarifying_questions_json, output_prompt, change_summary, provider_id, model_id,"
                " usage_json, reasoning_text, decisions_json, skipped_json, questions_json, notes_json,"
                " intent, explanation, settings_json, supplement, source_model, created_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    t["id"],
                    t["session_id"],
                    int(t.get("turn_index") or 1),
                    t.get("stage") or "local",
                    t.get("raw_input") or "",
                    t.get("reference_material") or "",
                    t.get("previous_ai_output") or "",
                    t.get("locked_spans_json") or "{}",
                    t.get("local_analysis_json") or "{}",
                    t.get("clarifying_questions_json") or "[]",
                    t.get("output_prompt") or "",
                    t.get("change_summary") or "",
                    t.get("provider_id"),
                    t.get("model_id"),
                    t.get("usage_json") or "{}",
                    t.get("reasoning_text") or "",
                    t.get("decisions_json") or "{}",
                    t.get("skipped_json") or "[]",
                    t.get("questions_json") or "[]",
                    t.get("notes_json") or "[]",
                    t.get("intent") or "",
                    t.get("explanation") or "",
                    t.get("settings_json") or "{}",
                    t.get("supplement") or "",
                    t.get("source_model") or "",
                    t.get("created_at") or now_iso(),
                ),
            )
            counts["session_turns"] += cur.rowcount or 0

        for v in payload.get("session_versions") or []:
            if not isinstance(v, dict) or not v.get("id") or not v.get("session_id"):
                continue
            cur = await db.execute("SELECT 1 FROM sessions WHERE id = ?", (v["session_id"],))
            if not await cur.fetchone():
                continue
            cur = await db.execute(
                "INSERT OR IGNORE INTO session_versions (id, session_id, seq, body, settings_json,"
                " notes_json, intent, explanation, source_model, supplement, created_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    v["id"],
                    v["session_id"],
                    int(v.get("seq") or 1),
                    v.get("body") or "",
                    v.get("settings_json") or "{}",
                    v.get("notes_json") or "[]",
                    v.get("intent") or "",
                    v.get("explanation") or "",
                    v.get("source_model") or "",
                    v.get("supplement") or "",
                    v.get("created_at") or now_iso(),
                ),
            )
            counts["session_versions"] += cur.rowcount or 0

    return {"ok": True, "imported": counts}


# ---------------------------------------------------------------- 对外开放标准化接口


async def _pick_model_record(model_record_id: str | None) -> tuple[dict[str, Any], dict[str, Any]]:
    if model_record_id:
        return await load_model_with_provider(model_record_id)
    async with db_session() as db:
        cur = await db.execute(
            "SELECT m.id FROM models m JOIN providers p ON m.provider_id = p.id"
            " WHERE m.is_enabled = 1 AND p.is_enabled = 1"
            " ORDER BY m.is_default DESC, m.created_at ASC LIMIT 1"
        )
        row = await cur.fetchone()
    if not row:
        raise HTTPException(status_code=400, detail="没有可用的模型，请先在设置中配置 Provider 与模型")
    return await load_model_with_provider(row["id"])


@router.post("/clarify")
async def clarify_api(payload: ClarifyApiRequest, http_request: FastAPIRequest) -> Any:
    """对外标准化接口（供 Agent/脚本调用）：支持 local 与 refine（同步 JSON 或 SSE）。"""
    r, masked_input, lock_map = build_request(payload)
    if payload.mode == "local":
        return _plan_payload(r, {"incognito": 1})

    if r.issue:
        raise HTTPException(status_code=400, detail=r.issue)
    model_row, provider = await _pick_model_record(payload.model_record_id)
    if not provider["is_enabled"] or not model_row["is_enabled"]:
        raise HTTPException(status_code=400, detail="该模型或 Provider 已被停用")

    level, _incomplete = _privacy_state(r)
    is_local = llm_client.is_local_or_private_endpoint(provider["base_url"])
    allow_private_ip = is_local
    allow_internal = bool(payload.allow_internal)
    ip_only = privacy.is_private_ip_only(r.content) if level is privacy.Privacy.INTERNAL_DATA else False

    if not privacy.can_share(r.content, allow_private_ip=allow_private_ip, allow_internal=allow_internal):
        raise HTTPException(
            status_code=400, detail=level.message or "可能含未写完的联系方式或凭据，已暂停外发。"
        )

    sub = _build_submission(r, True, True, True)
    try:
        prepared = modelwriter.prepare(
            sub.request,
            sub.custom,
            masked_input=masked_input,
            allow_private_ip=allow_private_ip,
            allow_internal=allow_internal,
        )
    except modelwriter.ModelError as exc:
        raise HTTPException(status_code=400, detail=exc.problem.message) from exc

    profile = await _active_profile()
    system = prepared.system
    if profile.strip():
        system += (
            "\n\n<user_preferences>\n以下是用户的长期偏好（长期生效）：\n\n"
            + profile.strip()
            + "\n\n本轮用户的显式要求优先级高于以上长期偏好。\n</user_preferences>"
        )

    params: dict[str, Any] = _json_load(model_row.get("default_params_json"), {})
    params.update(payload.override_params or {})
    params.setdefault("temperature", 0.3)
    params.setdefault("max_tokens", 8192)

    def _finalize(raw: str, reasoning: str, stats: llm_client.StreamStats | None) -> dict[str, Any]:
        usage = {
            "prompt_tokens": stats.prompt_tokens if stats else None,
            "completion_tokens": stats.completion_tokens if stats else None,
            "latency_ms": stats.latency_ms if stats else None,
            "ttft_ms": stats.ttft_ms if stats else None,
            "first_token_ms": stats.first_token_ms if stats else None,
            "reasoning_chars": len(reasoning),
        }
        advice = modelwriter.decode(
            raw,
            r,
            model=model_row["model_id"],
            lock_check=(
                (lambda body: lock_shield.restore(body, lock_map).passed
                 or lock_shield.restore(html.unescape(body), lock_map).passed)
                if lock_map.count > 0
                else None
            ),
        )
        restored, body = _restore_body_with_fallback(advice.body, r.input, lock_map)
        notes = [_clean_aux(n, lock_map) for n in advice.notes]
        if allow_internal and level is privacy.Privacy.INTERNAL_DATA and not (is_local and ip_only):
            notes.insert(0, "本次由用户确认放行了含内部/敏感提示的内容。")
        missing = measures.missing_measures(r.input, body)
        if missing and r.kind == "compose" and r.language == "chinese":
            notes.insert(0, "请核对精修稿中未原样出现的数字或单位 · " + "、".join(missing[:5]))
        advice = Advice(
            body,
            explanation=_clean_aux(advice.explanation, lock_map) if advice.explanation else "",
            interpretation=_clean_aux(advice.interpretation, lock_map) if advice.interpretation else "",
            notes=notes,
            model=advice.model,
            usage=usage,
            questions=[
                Question(
                    q.id,
                    _clean_aux(q.text, lock_map),
                    [_clean_aux(o, lock_map) for o in q.options],
                    _clean_aux(q.reason, lock_map) if q.reason else "",
                    q.prerequisite,
                )
                for q in advice.questions
            ],
        )
        advice = sub.reviewed(advice)
        return {
            "advice": _advice_out(advice, r).model_dump(),
            "lock_check_passed": restored.passed,
            "lock_warnings": restored.warnings,
            "measures_missing": missing,
            "usage": usage,
            "model_id": model_row["model_id"],
            "provider_name": provider["name"],
        }

    if not payload.stream:
        raw = ""
        reasoning = ""
        stats: llm_client.StreamStats | None = None
        try:
            async for kind, delta, st in llm_client.stream_chat(
                provider=provider,
                model_id=model_row["model_id"],
                system=system,
                user=prepared.user,
                params=params,
            ):
                if kind == "reasoning" and delta:
                    reasoning += delta
                elif kind == "content" and delta:
                    raw += delta
                if st is not None:
                    stats = st
        except llm_client.LLMError as exc:
            raise HTTPException(status_code=502, detail=exc.to_dict()) from exc
        try:
            return _finalize(raw, reasoning, stats)
        except modelwriter.ModelError as exc:
            raise HTTPException(status_code=422, detail=exc.problem.message) from exc

    async def stream_events() -> AsyncIterator[str]:
        raw = ""
        reasoning = ""
        stats: llm_client.StreamStats | None = None
        disconnected = False
        try:
            async for kind, delta, st in llm_client.stream_chat(
                provider=provider,
                model_id=model_row["model_id"],
                system=system,
                user=prepared.user,
                params=params,
            ):
                if await http_request.is_disconnected():
                    disconnected = True
                    break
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
        if disconnected:
            return
        try:
            yield _sse("result", _finalize(raw, reasoning, stats))
        except modelwriter.ModelError as exc:
            yield _sse(
                "error",
                {"message": exc.problem.message, "code": exc.problem.value, "hint": "", "status": None},
            )

    return StreamingResponse(stream_events(), headers=SSE_HEADERS, media_type="text/event-stream")

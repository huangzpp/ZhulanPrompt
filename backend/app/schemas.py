"""Pydantic 请求/响应模型。"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Mode = Literal["clarify", "rectify"]
Depth = Literal["fast", "smart", "deep", "grill"]
OutputMode = Literal["prompt", "confirm", "handoff"]
Scene = Literal["auto", "code", "compare", "report", "general"]
Protocol = Literal["openai_compatible", "anthropic_compatible", "gemini"]

# 对齐参考实现后的新枚举
Output = Literal["general", "agent", "transfer", "stages"]
Scenario = Literal["auto", "software", "science", "innovation", "office", "handoff", "life"]
Voice = Literal["natural", "professional", "concise", "engineering"]
Language = Literal["chinese", "english", "both"]
Kind = Literal["compose", "repair"]


class WorkbenchState(BaseModel):
    """工作台当前状态：本机整理、预览与精修共用同一份输入。"""

    input: str = ""
    facts: str = ""
    previous: str = ""
    correction: str = ""
    kind: Kind = "compose"
    depth: Depth = "smart"
    output: Output = "general"
    scenario: Scenario = "auto"
    voice: Voice = "natural"
    target: str = "any"
    language: Language = "chinese"
    guidance: str = ""
    decisions: dict[str, str] = {}
    skipped: list[str] = []


class QuestionOut(BaseModel):
    id: str
    text: str
    options: list[str] = []
    reason: str = ""
    prerequisite: str | None = None
    multi: bool = False
    recommended: bool = False
    recommended_option: str | None = None
    answered: str | None = None
    skipped: bool = False


class AdviceOut(BaseModel):
    body: str = ""
    explanation: str = ""
    interpretation: str = ""
    notes: list[str] = []
    model: str | None = None
    usage: dict[str, Any] = {}
    questions: list[QuestionOut] = []


class PlanResult(BaseModel):
    privacy: str = "normal"
    privacy_message: str = ""
    incomplete_private_input: bool = False
    issue: str | None = None
    can_send: bool = False
    will_save: bool = True
    scenario: str = "auto"
    literal: bool = False
    questions: list[QuestionOut] = []
    outstanding: list[str] = []
    draft: AdviceOut | None = None
    version_seq: int | None = None
    review_prompts: list[str] = []
    locked_spans: list[LockedSpan] = []
    constraints: list[ConstraintItem] = []
    numerics: list[NumericItem] = []
    missing: list[MissingItem] = []
    elapsed_ms: float = 0.0


class CustomQuestion(BaseModel):
    """模型提出的追问（ai.*）：随预览/精修一起回传，保证答案带着问题文本。"""

    id: str
    text: str
    options: list[str] = []
    reason: str = ""
    prerequisite: str | None = None


class PreviewRequest(WorkbenchState):
    model_record_id: str | None = None
    include_material: bool = True
    include_preference: bool = True
    include_decisions: bool = True
    allow_internal: bool = False
    custom_questions: list[CustomQuestion] = []


class PreviewResult(BaseModel):
    can_send: bool
    privacy: str
    privacy_message: str = ""
    private_ip_only: bool = False
    is_local_provider: bool = False
    can_override_internal: bool = False
    privacy_reasons: list[str] = []
    issue: str | None = None
    sections: list[dict[str, str]] = []
    payload: str = ""
    omitted: list[str] = []
    token: str = ""
    model_display_name: str = ""
    provider_name: str = ""
    estimated_tokens: int = 0
    locked_count: int = 0


class RefineStateRequest(WorkbenchState):
    model_record_id: str
    include_material: bool = True
    include_preference: bool = True
    include_decisions: bool = True
    allow_internal: bool = False
    preview_token: str = ""
    override_params: dict[str, Any] = {}
    custom_questions: list[CustomQuestion] = []


class ManualSaveRequest(WorkbenchState):
    body: str


class ClarifyApiRequest(WorkbenchState):
    mode: Literal["local", "refine"] = "local"
    model_record_id: str | None = None
    allow_internal: bool = False
    stream: bool = False
    override_params: dict[str, Any] = {}


# ---------- 本机整理 ----------
class LocalParseRequest(BaseModel):
    raw_input: str = Field(..., min_length=1)
    reference_material: str = ""
    mode: Mode = "clarify"
    session_id: str | None = None


class ConstraintItem(BaseModel):
    word: str
    kind: Literal["scope", "negation", "sequence", "temporal", "mandatory"]
    context: str


class NumericItem(BaseModel):
    raw: str
    value: str
    unit: str
    context: str
    note: str = ""


class LockedSpan(BaseModel):
    placeholder: str
    original: str


class MissingItem(BaseModel):
    key: Literal["deliverable", "audience", "stop_boundary"]
    label: str
    hint: str


class LocalParseResult(BaseModel):
    constraints: list[ConstraintItem] = []
    numerics: list[NumericItem] = []
    locked_spans: list[LockedSpan] = []
    missing: list[MissingItem] = []
    masked_input: str = ""
    draft_skeleton: str = ""
    elapsed_ms: float = 0.0
    offline: bool = True


# ---------- 精修 ----------
class RefineRequest(BaseModel):
    model_record_id: str
    raw_input: str = Field(..., min_length=1)
    reference_material: str = ""
    previous_ai_output: str = ""
    user_correction: str = ""
    answers: list[str] = []
    mode: Mode = "clarify"
    depth: Depth = "smart"
    output_mode: OutputMode = "prompt"
    scene: Scene = "auto"
    override_params: dict[str, Any] = {}


class QuestionOption(BaseModel):
    label: str
    value: str
    recommended: bool = False
    reason: str = ""


class ClarifyingQuestion(BaseModel):
    id: str = ""
    question: str
    options: list[QuestionOption] = []
    multi: bool = False
    allow_free_text: bool = True


class RefineResult(BaseModel):
    questions: list[ClarifyingQuestion] = []
    draft_prompt: str = ""
    missing_materials: list[str] = []
    change_notes: list[str] = []
    lock_check_passed: bool = True
    lock_warnings: list[str] = []
    usage: dict[str, Any] = {}


# ---------- Provider ----------
class ProviderCreate(BaseModel):
    name: str = Field(..., min_length=1)
    protocol: Protocol = "openai_compatible"
    base_url: str = Field(..., min_length=1)
    api_key: str = ""
    extra_headers: dict[str, str] = {}
    timeout_sec: int = Field(default=120, ge=1, le=1800)
    is_enabled: bool = True


class ProviderUpdate(BaseModel):
    name: str | None = None
    protocol: Protocol | None = None
    base_url: str | None = None
    api_key: str | None = None
    extra_headers: dict[str, str] | None = None
    timeout_sec: int | None = Field(default=None, ge=1, le=1800)
    is_enabled: bool | None = None


# ---------- 模型 ----------
class ModelCreate(BaseModel):
    provider_id: str
    model_id: str = Field(..., min_length=1)
    display_name: str = ""
    tags: list[str] = []
    default_params: dict[str, Any] = {}
    is_default: bool = False
    is_enabled: bool = True


class ModelUpdate(BaseModel):
    model_id: str | None = None
    display_name: str | None = None
    tags: list[str] | None = None
    default_params: dict[str, Any] | None = None
    is_default: bool | None = None
    is_enabled: bool | None = None


# ---------- 会话 ----------
class SessionCreate(BaseModel):
    title: str = "未命名需求"
    mode: Mode = "clarify"
    depth: Depth = "smart"
    output: Output = "general"
    scenario: Scenario = "auto"
    voice: Voice = "natural"
    target: str = "any"
    language: Language = "chinese"
    guidance: str = ""
    incognito: bool = False


class SessionUpdate(BaseModel):
    title: str | None = None
    mode: Mode | None = None
    depth: Depth | None = None
    output: Output | None = None
    scenario: Scenario | None = None
    voice: Voice | None = None
    target: str | None = None
    language: Language | None = None
    guidance: str | None = None
    incognito: bool | None = None
    is_starred: bool | None = None


# ---------- 专属指令 ----------
class ProfileUpdate(BaseModel):
    content_md: str


class ProfileGenerateRequest(BaseModel):
    common_tasks: str = ""
    pain_points: str = ""
    style: str = ""
    preferred_mode: Literal["A", "B", "C"] = "A"

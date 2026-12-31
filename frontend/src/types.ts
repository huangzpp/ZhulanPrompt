export type Mode = 'clarify' | 'rectify'
export type Depth = 'fast' | 'smart' | 'deep'
export type OutputMode = 'prompt' | 'confirm' | 'handoff'
export type Scene = 'auto' | 'code' | 'compare' | 'report' | 'general'
export type Protocol = 'openai_compatible' | 'anthropic_compatible'

export interface ConstraintItem {
  word: string
  kind: 'scope' | 'negation' | 'sequence' | 'temporal' | 'mandatory'
  context: string
}

export interface NumericItem {
  raw: string
  value: string
  unit: string
  context: string
  note: string
}

export interface LockedSpan {
  placeholder: string
  original: string
}

export interface MissingItem {
  key: 'deliverable' | 'audience' | 'stop_boundary'
  label: string
  hint: string
}

export interface LocalParseResult {
  constraints: ConstraintItem[]
  numerics: NumericItem[]
  locked_spans: LockedSpan[]
  missing: MissingItem[]
  masked_input: string
  draft_skeleton: string
  elapsed_ms: number
  offline: boolean
}

export interface QuestionOption {
  label: string
  value: string
  recommended: boolean
  reason: string
}

export interface ClarifyingQuestion {
  id: string
  question: string
  options: QuestionOption[]
  multi: boolean
  allow_free_text: boolean
}

export interface RefineResult {
  questions: ClarifyingQuestion[]
  draft_prompt: string
  missing_materials: string[]
  change_notes: string[]
  lock_check_passed: boolean
  lock_warnings: string[]
  usage: {
    prompt_tokens?: number | null
    completion_tokens?: number | null
    latency_ms?: number | null
    ttft_ms?: number | null
    first_token_ms?: number | null
    reasoning_chars?: number
  }
  reasoning?: string
  parse_degraded?: boolean
}

export interface RefineMeta {
  locked_count: number
  locked_placeholders: string[]
  model_record_id: string
  model_id: string
  model_display_name: string
  provider_name: string
  estimated_tokens: number
  precheck_problems: string[]
}

export interface Provider {
  id: string
  name: string
  protocol: Protocol
  base_url: string
  api_key_masked: string
  has_api_key: boolean
  extra_headers: Record<string, string>
  timeout_sec: number
  is_enabled: boolean
  created_at: string
  updated_at: string
}

export interface ModelRecord {
  id: string
  provider_id: string
  provider_name?: string
  provider_enabled?: boolean
  model_id: string
  display_name: string
  tags: string[]
  default_params: Record<string, unknown>
  is_default: boolean
  is_enabled: boolean
  created_at: string
}

export interface Session {
  id: string
  title: string
  mode: Mode
  depth: Depth
  output_mode: OutputMode
  scene: Scene
  is_starred: boolean
  created_at: string
  updated_at: string
  preview?: string
}

export interface SessionTurn {
  id: string
  session_id: string
  turn_index: number
  stage: string
  raw_input: string
  reference_material: string
  previous_ai_output: string
  locked_spans: Record<string, string>
  local_analysis: Record<string, unknown>
  clarifying_questions: ClarifyingQuestion[]
  output_prompt: string
  change_summary: string
  reasoning_text?: string
  provider_id: string | null
  model_id: string | null
  usage: Record<string, unknown>
  created_at: string
}

export interface SessionDetail extends Session {
  turns: SessionTurn[]
}

export interface ProfileVersion {
  id: number
  version: number
  content_md: string
  is_active: boolean
  created_at: string
}

export interface ProfileResponse {
  active: ProfileVersion | null
  versions: ProfileVersion[]
}

export interface TestResult {
  ok: boolean
  status?: number | null
  latency_ms?: number
  model_count?: number | null
  error?: string
  hint?: string
  ttft_ms?: number
  sample?: string
  reasoning_chars?: number
}

export interface RefinePayload {
  model_record_id: string
  raw_input: string
  reference_material?: string
  previous_ai_output?: string
  user_correction?: string
  answers?: string[]
  mode: Mode
  depth: Depth
  output_mode: OutputMode
  scene: Scene
  override_params?: Record<string, unknown>
}

export type Kind = 'compose' | 'repair'
export type Depth = 'fast' | 'smart' | 'deep' | 'grill'
export type Output = 'general' | 'agent' | 'transfer' | 'stages'
export type Scenario = 'auto' | 'software' | 'science' | 'innovation' | 'office' | 'handoff' | 'life'
export type Voice = 'natural' | 'professional' | 'concise' | 'engineering'
export type Language = 'chinese' | 'english' | 'both'
export type Protocol = 'openai_compatible' | 'anthropic_compatible' | 'gemini'

export interface WorkbenchState {
  input: string
  facts: string
  previous: string
  correction: string
  kind: Kind
  depth: Depth
  output: Output
  scenario: Scenario
  voice: Voice
  target: string
  language: Language
  guidance: string
  decisions: Record<string, string>
  skipped: string[]
}

export interface QuestionOut {
  id: string
  text: string
  options: string[]
  reason: string
  prerequisite: string | null
  multi: boolean
  recommended: boolean
  recommended_option: string | null
  answered: string | null
  skipped: boolean
}

export interface AdviceOut {
  body: string
  explanation: string
  interpretation: string
  notes: string[]
  model: string | null
  usage: Record<string, number | null>
  questions: QuestionOut[]
}

export interface LockedSpan {
  placeholder: string
  original: string
}

export interface ConstraintItem {
  word: string
  kind: string
  context: string
}

export interface NumericItem {
  raw: string
  value: string
  unit: string
  context: string
  note: string
}

export interface MissingItem {
  key: string
  label: string
  hint: string
}

export interface PlanResult {
  privacy: string
  privacy_message: string
  incomplete_private_input: boolean
  issue: string | null
  can_send: boolean
  will_save: boolean
  scenario: string
  literal: boolean
  questions: QuestionOut[]
  outstanding: string[]
  draft: AdviceOut | null
  version_seq: number | null
  review_prompts: string[]
  locked_spans: LockedSpan[]
  constraints: ConstraintItem[]
  numerics: NumericItem[]
  missing: MissingItem[]
  elapsed_ms: number
}

export interface PrivacyCheck {
  privacy: string
  message: string
  incomplete: boolean
  can_send: boolean
  private_ip_only?: boolean
  is_local_provider?: boolean
  can_override_internal?: boolean
  privacy_reasons?: string[]
  issue: string | null
}

export interface PreviewResult {
  can_send: boolean
  privacy: string
  privacy_message: string
  private_ip_only?: boolean
  is_local_provider?: boolean
  can_override_internal?: boolean
  privacy_reasons?: string[]
  issue: string | null
  sections: { label: string; text: string }[]
  payload: string
  omitted: string[]
  token: string
  model_display_name: string
  provider_name: string
  estimated_tokens: number
  locked_count: number
}

export interface RefineResult {
  advice: AdviceOut
  lock_check_passed: boolean
  lock_warnings: string[]
  measures_missing: string[]
  usage: Record<string, number | null>
  version_seq: number | null
  saved: boolean
  omitted: string[]
}

export interface RefineMeta {
  locked_count: number
  locked_placeholders: string[]
  model_record_id: string
  model_id: string
  model_display_name: string
  provider_name: string
  estimated_tokens: number
  omitted: string[]
}

export interface VersionOut {
  id: string
  seq: number
  body: string
  settings: Record<string, unknown>
  notes: string[]
  intent: string
  explanation: string
  source_model: string
  supplement: string
  created_at: string
}

export interface SessionTurn {
  id: string
  turn_index: number
  stage: string
  raw_input: string
  reference_material: string
  previous_ai_output: string
  output_prompt: string
  reasoning_text: string
  decisions: Record<string, string>
  skipped: string[]
  questions: QuestionOut[]
  notes: string[]
  intent: string
  explanation: string
  source_model: string
  usage: Record<string, number | null>
  created_at: string
}

export interface Session {
  id: string
  title: string
  mode: string
  depth: Depth
  output: Output
  scenario: Scenario
  voice: Voice
  target: string
  language: Language
  guidance: string
  incognito: boolean
  state: Partial<WorkbenchState>
  is_starred: boolean
  created_at: string
  updated_at: string
  preview?: string
  turn_count?: number
  version_count?: number
  has_draft?: boolean
}

export interface SessionDetail extends Session {
  turns: SessionTurn[]
  versions: VersionOut[]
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

export interface BackupImportResult {
  ok: boolean
  imported: Record<string, number>
}

export interface ManualSaveResult {
  advice: AdviceOut
  version_seq: number | null
  saved: boolean
  lock_check_passed: boolean
  lock_warnings: string[]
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

export const DEFAULT_STATE: WorkbenchState = {
  input: '',
  facts: '',
  previous: '',
  correction: '',
  kind: 'compose',
  depth: 'smart',
  output: 'general',
  scenario: 'auto',
  voice: 'natural',
  target: 'any',
  language: 'chinese',
  guidance: '',
  decisions: {},
  skipped: [],
}

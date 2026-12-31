import type {
  AdviceOut,
  BackupImportResult,
  ManualSaveResult,
  ModelRecord,
  PlanResult,
  PreviewResult,
  PrivacyCheck,
  ProfileResponse,
  ProfileVersion,
  Provider,
  QuestionOut,
  RefineMeta,
  RefineResult,
  Session,
  SessionDetail,
  TestResult,
  VersionOut,
  WorkbenchState,
} from '../types'

const PASSWORD_KEY = 'clarify.access_password'

export function getPassword(): string {
  return localStorage.getItem(PASSWORD_KEY) || ''
}

export function setPassword(value: string): void {
  if (value) localStorage.setItem(PASSWORD_KEY, value)
  else localStorage.removeItem(PASSWORD_KEY)
}

function authHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const headers: Record<string, string> = { ...extra }
  const pwd = getPassword()
  if (pwd) headers['X-Access-Password'] = pwd
  return headers
}

export class ApiError extends Error {
  status: number
  hint: string
  constructor(message: string, status: number, hint = '') {
    super(message)
    this.status = status
    this.hint = hint
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const resp = await fetch(path, {
    ...init,
    headers: authHeaders({
      ...(init.body ? { 'Content-Type': 'application/json' } : {}),
      ...(init.headers as Record<string, string> | undefined),
    }),
  })
  const text = await resp.text()
  let data: unknown = null
  if (text) {
    try {
      data = JSON.parse(text)
    } catch {
      data = text
    }
  }
  if (!resp.ok) {
    const detail = (data as { detail?: unknown } | null)?.detail
    if (typeof detail === 'string') throw new ApiError(detail, resp.status)
    if (detail && typeof detail === 'object') {
      const d = detail as { message?: string; hint?: string }
      throw new ApiError(d.message || `请求失败（HTTP ${resp.status}）`, resp.status, d.hint || '')
    }
    throw new ApiError(`请求失败（HTTP ${resp.status}）`, resp.status)
  }
  return data as T
}

const json = (body: unknown): RequestInit => ({ body: JSON.stringify(body) })

export const api = {
  authStatus: () =>
    request<{ password_required: boolean; authenticated: boolean }>('/api/v1/auth/status'),

  // ---- 隐私与本机整理
  privacyCheck: (state: WorkbenchState, modelRecordId?: string | null) =>
    request<PrivacyCheck>('/api/v1/privacy-check', {
      method: 'POST',
      ...json({ ...state, model_record_id: modelRecordId || null }),
    }),
  plan: (sessionId: string, state: WorkbenchState, publish = true) =>
    request<PlanResult>(`/api/v1/sessions/${sessionId}/plan?publish=${publish}`, {
      method: 'POST',
      ...json(state),
    }),
  answer: (sessionId: string, state: WorkbenchState, question: QuestionOut, value: string | null) =>
    request<PlanResult>(`/api/v1/sessions/${sessionId}/answer`, {
      method: 'POST',
      ...json({ ...state, question, value }),
    }),
  useOriginal: (sessionId: string, state: WorkbenchState) =>
    request<{ advice: AdviceOut; version_seq: number | null; saved: boolean }>(
      `/api/v1/sessions/${sessionId}/use-original`,
      { method: 'POST', ...json(state) },
    ),
  saveDraft: (sessionId: string, state: WorkbenchState) =>
    request<{ saved: boolean; reason: string }>(`/api/v1/sessions/${sessionId}/draft`, {
      method: 'PUT',
      ...json(state),
    }),

  manualSave: (sessionId: string, state: WorkbenchState, body: string) =>
    request<ManualSaveResult>(`/api/v1/sessions/${sessionId}/manual-save`, {
      method: 'POST',
      ...json({ ...state, body }),
    }),

  // ---- 预览
  preview: (
    sessionId: string,
    state: WorkbenchState,
    modelRecordId: string | null,
    include: { material: boolean; preference: boolean; decisions: boolean },
    customQuestions: QuestionOut[] = [],
    allowInternal = false,
  ) =>
    request<PreviewResult>(`/api/v1/sessions/${sessionId}/preview`, {
      method: 'POST',
      ...json({
        ...state,
        model_record_id: modelRecordId,
        include_material: include.material,
        include_preference: include.preference,
        include_decisions: include.decisions,
        allow_internal: allowInternal,
        custom_questions: customQuestions,
      }),
    }),

  // ---- 会话
  listSessions: (q = '', starred = false) =>
    request<{ items: Session[] }>(
      `/api/v1/sessions?q=${encodeURIComponent(q)}&starred=${starred ? 'true' : 'false'}`,
    ),
  createSession: (payload: Partial<Session> = {}) =>
    request<Session>('/api/v1/sessions', { method: 'POST', ...json(payload) }),
  getSession: (id: string) => request<SessionDetail>(`/api/v1/sessions/${id}`),
  updateSession: (id: string, payload: Partial<Session>) =>
    request<Session>(`/api/v1/sessions/${id}`, { method: 'PATCH', ...json(payload) }),
  deleteSession: (id: string) =>
    request<{ ok: boolean }>(`/api/v1/sessions/${id}`, { method: 'DELETE' }),

  // ---- 版本与导出
  listVersions: (sessionId: string) =>
    request<{ items: VersionOut[] }>(`/api/v1/sessions/${sessionId}/versions`),
  restoreVersion: (sessionId: string, seq: number) =>
    request<{ advice: AdviceOut; version_seq: number | null; state: WorkbenchState; saved: boolean }>(
      `/api/v1/sessions/${sessionId}/versions/${seq}/restore`,
      { method: 'POST' },
    ),
  exportSession: async (
    sessionId: string,
    format: 'md' | 'handoff' | 'stages',
    includeInput = false,
  ): Promise<string | { parts: string[]; complete: boolean }> => {
    const resp = await fetch(
      `/api/v1/sessions/${sessionId}/export?format=${format}&include_input=${includeInput}`,
      { headers: authHeaders() },
    )
    if (!resp.ok) throw new ApiError(`导出失败（HTTP ${resp.status}）`, resp.status)
    if (format === 'stages') return (await resp.json()) as { parts: string[]; complete: boolean }
    return await resp.text()
  },

  // ---- Provider
  listProviders: () =>
    request<{ items: Provider[]; encryption_enabled: boolean; encryption_source?: string }>(
      '/api/v1/providers',
    ),
  createProvider: (payload: Record<string, unknown>) =>
    request<Provider>('/api/v1/providers', { method: 'POST', ...json(payload) }),
  updateProvider: (id: string, payload: Record<string, unknown>) =>
    request<Provider>(`/api/v1/providers/${id}`, { method: 'PUT', ...json(payload) }),
  deleteProvider: (id: string) =>
    request<{ ok: boolean }>(`/api/v1/providers/${id}`, { method: 'DELETE' }),
  testProvider: (id: string) =>
    request<TestResult>(`/api/v1/providers/${id}/test`, { method: 'POST' }),
  fetchModels: (id: string) =>
    request<{ items: { model_id: string; owned_by: string }[] }>(
      `/api/v1/providers/${id}/fetch-models`,
      { method: 'POST' },
    ),

  // ---- 模型
  listModels: () => request<{ items: ModelRecord[] }>('/api/v1/models'),
  createModel: (payload: Record<string, unknown>) =>
    request<ModelRecord>('/api/v1/models', { method: 'POST', ...json(payload) }),
  updateModel: (id: string, payload: Record<string, unknown>) =>
    request<ModelRecord>(`/api/v1/models/${id}`, { method: 'PUT', ...json(payload) }),
  deleteModel: (id: string) =>
    request<{ ok: boolean }>(`/api/v1/models/${id}`, { method: 'DELETE' }),
  testModel: (id: string) => request<TestResult>(`/api/v1/models/${id}/test`, { method: 'POST' }),

  // ---- 专属指令
  getProfile: () => request<ProfileResponse>('/api/v1/profile'),
  updateProfile: (content_md: string) =>
    request<ProfileVersion>('/api/v1/profile', { method: 'PUT', ...json({ content_md }) }),
  activateProfile: (version: number) =>
    request<ProfileVersion>(`/api/v1/profile/activate/${version}`, { method: 'POST' }),

  // ---- 整库备份与导入
  exportBackup: () => request<Record<string, unknown>>('/api/v1/backup/export'),
  importBackup: (payload: Record<string, unknown>) =>
    request<BackupImportResult>('/api/v1/backup/import', { method: 'POST', ...json(payload) }),
}

// ---------------------------------------------------------------- SSE 精修

export type RefineEvent =
  | { type: 'meta'; data: RefineMeta }
  | { type: 'delta'; data: { text: string } }
  | { type: 'reasoning'; data: { text: string } }
  | { type: 'result'; data: RefineResult }
  | { type: 'error'; data: { message: string; hint?: string; code?: string; status?: number | null } }

export interface RefinePayload extends WorkbenchState {
  model_record_id: string
  include_material: boolean
  include_preference: boolean
  include_decisions: boolean
  allow_internal?: boolean
  preview_token: string
  custom_questions?: QuestionOut[]
  override_params?: Record<string, unknown>
}

export async function refineStream(
  sessionId: string,
  payload: RefinePayload,
  onEvent: (ev: RefineEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const resp = await fetch(`/api/v1/sessions/${sessionId}/refine`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json', Accept: 'text/event-stream' }),
    body: JSON.stringify(payload),
    signal,
  })

  if (!resp.ok) {
    const text = await resp.text()
    let message = `精修请求失败（HTTP ${resp.status}）`
    let hint = ''
    try {
      const detail = JSON.parse(text)?.detail
      if (typeof detail === 'string') message = detail
      else if (detail) {
        message = detail.message || message
        hint = detail.hint || ''
      }
    } catch {
      /* 保留默认信息 */
    }
    throw new ApiError(message, resp.status, hint)
  }

  if (!resp.body) throw new ApiError('浏览器不支持流式响应', 0)

  const reader = resp.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  const dispatch = (rawEvent: string) => {
    const lines = rawEvent.split('\n')
    let eventName = 'message'
    const dataLines: string[] = []
    for (const line of lines) {
      if (line.startsWith('event:')) eventName = line.slice(6).trim()
      else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim())
    }
    if (!dataLines.length) return
    const raw = dataLines.join('\n')
    let parsed: unknown
    try {
      parsed = JSON.parse(raw)
    } catch {
      parsed = { text: raw }
    }
    if (eventName === 'meta') onEvent({ type: 'meta', data: parsed as RefineMeta })
    else if (eventName === 'delta') onEvent({ type: 'delta', data: parsed as { text: string } })
    else if (eventName === 'reasoning')
      onEvent({ type: 'reasoning', data: parsed as { text: string } })
    else if (eventName === 'result') onEvent({ type: 'result', data: parsed as RefineResult })
    else if (eventName === 'error')
      onEvent({
        type: 'error',
        data: parsed as { message: string; hint?: string; code?: string; status?: number | null },
      })
  }

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let idx = buffer.indexOf('\n\n')
    while (idx !== -1) {
      const rawEvent = buffer.slice(0, idx)
      buffer = buffer.slice(idx + 2)
      if (rawEvent.trim()) dispatch(rawEvent)
      idx = buffer.indexOf('\n\n')
    }
  }
  if (buffer.trim()) dispatch(buffer)
}

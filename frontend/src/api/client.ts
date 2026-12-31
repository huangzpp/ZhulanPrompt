import type {
  LocalParseResult,
  Mode,
  ModelRecord,
  ProfileResponse,
  ProfileVersion,
  Provider,
  RefineMeta,
  RefinePayload,
  RefineResult,
  Session,
  SessionDetail,
  TestResult,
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
    if (typeof detail === 'string') {
      throw new ApiError(detail, resp.status)
    }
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

  // ---- 本机整理
  localParse: (payload: {
    raw_input: string
    reference_material?: string
    mode: Mode
    session_id?: string | null
  }) => request<LocalParseResult>('/api/v1/local-parse', { method: 'POST', ...json(payload) }),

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

  // ---- Provider
  listProviders: () =>
    request<{ items: Provider[]; encryption_enabled: boolean }>('/api/v1/providers'),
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
}

// ---------------------------------------------------------------- SSE 精修

export type RefineEvent =
  | { type: 'meta'; data: RefineMeta }
  | { type: 'delta'; data: { text: string } }
  | { type: 'reasoning'; data: { text: string } }
  | { type: 'result'; data: RefineResult }
  | { type: 'error'; data: { message: string; hint?: string; status?: number | null } }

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
        data: parsed as { message: string; hint?: string; status?: number | null },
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

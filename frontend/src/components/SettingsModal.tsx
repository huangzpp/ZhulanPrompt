import { useEffect, useRef, useState } from 'react'
import {
  Plus,
  RefreshCw,
  Trash2,
  Plug,
  CheckCircle2,
  XCircle,
  Loader2,
  X,
  Server,
  Cpu,
  Pencil,
  Download,
  Upload,
} from 'lucide-react'
import { api, ApiError } from '../api/client'
import { useAppStore, useToastStore } from '../stores/useAppStore'
import type { ModelRecord, Provider, Protocol } from '../types'

const TAG_OPTIONS = [
  { value: 'fast', label: '日常极速' },
  { value: 'reasoning', label: '深度推理' },
  { value: 'long_ctx', label: '长文本' },
]

function ProviderSection() {
  const providers = useAppStore((s) => s.providers)
  const refreshProviders = useAppStore((s) => s.refreshProviders)
  const refreshModels = useAppStore((s) => s.refreshModels)
  const push = useToastStore((s) => s.push)

  const [adding, setAdding] = useState(false)
  const [name, setName] = useState('')
  const [baseUrl, setBaseUrl] = useState('')
  const [protocol, setProtocol] = useState<Protocol>('openai_compatible')
  const [apiKey, setApiKey] = useState('')
  const [timeoutSec, setTimeoutSec] = useState(120)
  const [headersText, setHeadersText] = useState('')
  const [busyId, setBusyId] = useState<string | null>(null)
  const [testInfo, setTestInfo] = useState<Record<string, string>>({})
  const [editingId, setEditingId] = useState<string | null>(null)
  const [editForm, setEditForm] = useState<{
    name: string
    protocol: Protocol
    base_url: string
    api_key: string
    timeout_sec: number
    extra_headers: string
  }>({
    name: '',
    protocol: 'openai_compatible',
    base_url: '',
    api_key: '',
    timeout_sec: 120,
    extra_headers: '',
  })

  const startEdit = (p: Provider) => {
    setEditingId(p.id)
    setEditForm({
      name: p.name,
      protocol: p.protocol,
      base_url: p.base_url,
      api_key: '',
      timeout_sec: p.timeout_sec,
      extra_headers: Object.keys(p.extra_headers || {}).length
        ? JSON.stringify(p.extra_headers, null, 2)
        : '',
    })
  }

  const saveEdit = async () => {
    if (!editingId) return
    if (!editForm.name.trim() || !editForm.base_url.trim()) {
      push('名称和 Base URL 必填', 'info')
      return
    }
    let extraHeaders: Record<string, string> = {}
    if (editForm.extra_headers.trim()) {
      try {
        extraHeaders = JSON.parse(editForm.extra_headers)
      } catch {
        push('自定义请求头不是合法 JSON', 'error')
        return
      }
    }
    const payload: Record<string, unknown> = {
      name: editForm.name,
      protocol: editForm.protocol,
      base_url: editForm.base_url,
      timeout_sec: editForm.timeout_sec,
      extra_headers: extraHeaders,
    }
    if (editForm.api_key.trim()) payload.api_key = editForm.api_key.trim()
    try {
      await api.updateProvider(editingId, payload)
      setEditingId(null)
      await Promise.all([refreshProviders(), refreshModels()])
      push('Provider 已更新', 'success')
    } catch (err) {
      push(err instanceof ApiError ? err.message : '更新失败', 'error')
    }
  }

  const create = async () => {
    if (!name.trim() || !baseUrl.trim()) {
      push('名称和 Base URL 必填', 'info')
      return
    }
    let extraHeaders: Record<string, string> = {}
    if (headersText.trim()) {
      try {
        extraHeaders = JSON.parse(headersText)
      } catch {
        push('自定义请求头不是合法 JSON', 'error')
        return
      }
    }
    try {
      await api.createProvider({
        name,
        protocol,
        base_url: baseUrl,
        api_key: apiKey,
        extra_headers: extraHeaders,
        timeout_sec: timeoutSec,
        is_enabled: true,
      })
      setAdding(false)
      setName('')
      setBaseUrl('')
      setApiKey('')
      setHeadersText('')
      await refreshProviders()
      push('Provider 已添加', 'success')
    } catch (err) {
      push(err instanceof ApiError ? err.message : '添加失败', 'error')
    }
  }

  const test = async (p: Provider) => {
    setBusyId(p.id)
    try {
      const r = await api.testProvider(p.id)
      setTestInfo((prev) => ({
        ...prev,
        [p.id]: r.ok
          ? `连通正常 · ${r.latency_ms} ms${r.model_count != null ? ` · 上游 ${r.model_count} 个模型` : ''}`
          : `失败：${r.error}${r.hint ? ' — ' + r.hint : ''}`,
      }))
    } finally {
      setBusyId(null)
    }
  }

  const fetchUpstream = async (p: Provider) => {
    setBusyId(p.id)
    try {
      const { items } = await api.fetchModels(p.id)
      let added = 0
      const existing = new Set(
        (await api.listModels()).items.filter((m) => m.provider_id === p.id).map((m) => m.model_id),
      )
      for (const item of items) {
        if (existing.has(item.model_id)) continue
        await api.createModel({
          provider_id: p.id,
          model_id: item.model_id,
          display_name: item.model_id,
          tags: [],
          default_params: {},
          is_default: false,
          is_enabled: true,
        })
        added += 1
      }
      await refreshModels()
      push(`拉取到 ${items.length} 个模型，新增 ${added} 个`, 'success')
    } catch (err) {
      push(err instanceof ApiError ? `${err.message}${err.hint ? '：' + err.hint : ''}` : '拉取失败', 'error')
    } finally {
      setBusyId(null)
    }
  }

  const remove = async (p: Provider) => {
    if (!window.confirm(`删除 Provider「${p.name}」及其下所有模型？`)) return
    await api.deleteProvider(p.id)
    await Promise.all([refreshProviders(), refreshModels()])
    push('已删除', 'info')
  }

  const toggle = async (p: Provider) => {
    await api.updateProvider(p.id, { is_enabled: !p.is_enabled })
    await Promise.all([refreshProviders(), refreshModels()])
  }

  return (
    <div>
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-2 text-[14px] font-medium">
          <Server size={15} />
          模型服务（Provider）
        </div>
        <button className="btn btn-primary" onClick={() => setAdding((v) => !v)}>
          <Plus size={14} />
          添加
        </button>
      </div>

      {adding && (
        <div className="mb-4 rounded-lg p-3" style={{ background: 'var(--bg-elevated)' }}>
          <div className="grid gap-3 md:grid-cols-2">
            <div>
              <div className="label">名称</div>
              <input className="input" placeholder="例如：内网 New-API" value={name} onChange={(e) => setName(e.target.value)} />
            </div>
            <div>
              <div className="label">协议</div>
              <select
                className="select"
                value={protocol}
                onChange={(e) => {
                  const next = e.target.value as Protocol
                  setProtocol(next)
                  if (next === 'gemini' && !baseUrl.trim()) {
                    setBaseUrl('https://generativelanguage.googleapis.com')
                  }
                }}
              >
                <option value="openai_compatible">openai_compatible（/v1/chat/completions）</option>
                <option value="anthropic_compatible">anthropic_compatible（/v1/messages）</option>
                <option value="gemini">gemini（Google Generative Language API）</option>
              </select>
            </div>
            <div className="md:col-span-2">
              <div className="label">
                Base URL（{protocol === 'gemini' ? '不带 /v1beta 会自动补全' : '不带 /v1 会自动补全'}）
              </div>
              <input
                className="input"
                placeholder={
                  protocol === 'gemini'
                    ? 'https://generativelanguage.googleapis.com'
                    : '例如：http://192.168.2.252:3000/v1'
                }
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
              />
            </div>
            <div>
              <div className="label">
                API Key（{protocol === 'gemini' ? 'Gemini 必填，Google AI Studio 获取' : '本地无鉴权服务可留空'}）
              </div>
              <input
                className="input"
                type="password"
                placeholder={protocol === 'gemini' ? 'AIza...' : 'sk-...'}
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
              />
            </div>
            <div>
              <div className="label">超时（秒）</div>
              <input
                className="input"
                type="number"
                min={1}
                max={1800}
                value={timeoutSec}
                onChange={(e) => setTimeoutSec(Number(e.target.value) || 120)}
              />
            </div>
            <div className="md:col-span-2">
              <div className="label">自定义请求头（JSON，可留空）</div>
              <input
                className="input font-mono text-[12px]"
                placeholder='{"X-Gateway-Token": "abc"}'
                value={headersText}
                onChange={(e) => setHeadersText(e.target.value)}
              />
            </div>
          </div>
          <div className="mt-3 flex justify-end gap-2">
            <button className="btn" onClick={() => setAdding(false)}>
              取消
            </button>
            <button className="btn btn-primary" onClick={() => void create()}>
              保存
            </button>
          </div>
        </div>
      )}

      {providers.length === 0 ? (
        <div className="rounded-lg p-4 text-[13px]" style={{ background: 'var(--bg-elevated)', color: 'var(--text-faint)' }}>
          还没有 Provider。填一个内网 OpenAI 兼容网关地址即可开始。
        </div>
      ) : (
        <div className="space-y-2">
          {providers.map((p) => (
            <div key={p.id} className="rounded-lg p-3" style={{ background: 'var(--bg-elevated)' }}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-[13.5px] font-medium">{p.name}</span>
                    <span className="badge">{p.protocol}</span>
                    {!p.is_enabled && <span className="badge">已停用</span>}
                  </div>
                  <div className="text-[12px]" style={{ color: 'var(--text-faint)' }}>
                    {p.base_url} · Key {p.api_key_masked || '（无）'} · 超时 {p.timeout_sec}s
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <button className="btn" onClick={() => void test(p)} disabled={busyId === p.id}>
                    {busyId === p.id ? <Loader2 size={13} className="animate-spin" /> : <Plug size={13} />}
                    测试连通
                  </button>
                  <button className="btn" onClick={() => void fetchUpstream(p)} disabled={busyId === p.id}>
                    <RefreshCw size={13} />
                    拉取模型
                  </button>
                  <button
                    className="btn"
                    onClick={() => (editingId === p.id ? setEditingId(null) : startEdit(p))}
                  >
                    <Pencil size={13} />
                    {editingId === p.id ? '收起' : '编辑'}
                  </button>
                  <button className="btn" onClick={() => void toggle(p)}>
                    {p.is_enabled ? '停用' : '启用'}
                  </button>
                  <button className="btn btn-danger" onClick={() => void remove(p)}>
                    <Trash2 size={13} />
                  </button>
                </div>
              </div>
              {editingId === p.id && (
                <div className="mt-3 rounded-lg p-3" style={{ background: 'var(--bg-card)' }}>
                  <div className="grid gap-3 md:grid-cols-2">
                    <div>
                      <div className="label">名称</div>
                      <input
                        className="input"
                        value={editForm.name}
                        onChange={(e) => setEditForm((f) => ({ ...f, name: e.target.value }))}
                      />
                    </div>
                    <div>
                      <div className="label">协议</div>
                      <select
                        className="select"
                        value={editForm.protocol}
                        onChange={(e) =>
                          setEditForm((f) => ({ ...f, protocol: e.target.value as Protocol }))
                        }
                      >
                        <option value="openai_compatible">openai_compatible（/v1/chat/completions）</option>
                        <option value="anthropic_compatible">anthropic_compatible（/v1/messages）</option>
                        <option value="gemini">gemini（Google Generative Language API）</option>
                      </select>
                    </div>
                    <div className="md:col-span-2">
                      <div className="label">Base URL</div>
                      <input
                        className="input"
                        value={editForm.base_url}
                        onChange={(e) => setEditForm((f) => ({ ...f, base_url: e.target.value }))}
                      />
                    </div>
                    <div>
                      <div className="label">重置 API Key（留空保持不变）</div>
                      <input
                        className="input"
                        type="password"
                        placeholder={p.has_api_key ? `当前：${p.api_key_masked}` : '输入新 Key'}
                        value={editForm.api_key}
                        onChange={(e) => setEditForm((f) => ({ ...f, api_key: e.target.value }))}
                      />
                    </div>
                    <div>
                      <div className="label">超时（秒）</div>
                      <input
                        className="input"
                        type="number"
                        min={1}
                        max={1800}
                        value={editForm.timeout_sec}
                        onChange={(e) =>
                          setEditForm((f) => ({ ...f, timeout_sec: Number(e.target.value) || 120 }))
                        }
                      />
                    </div>
                    <div className="md:col-span-2">
                      <div className="label">自定义请求头（JSON，可留空）</div>
                      <input
                        className="input font-mono text-[12px]"
                        value={editForm.extra_headers}
                        onChange={(e) =>
                          setEditForm((f) => ({ ...f, extra_headers: e.target.value }))
                        }
                      />
                    </div>
                  </div>
                  <div className="mt-3 flex justify-end gap-2">
                    <button className="btn" onClick={() => setEditingId(null)}>
                      取消
                    </button>
                    <button className="btn btn-primary" onClick={() => void saveEdit()}>
                      保存修改
                    </button>
                  </div>
                </div>
              )}
              {testInfo[p.id] && (
                <div
                  className="mt-2 flex items-center gap-1.5 text-[12.5px]"
                  style={{ color: testInfo[p.id].startsWith('连通正常') ? 'var(--accent)' : 'var(--danger)' }}
                >
                  {testInfo[p.id].startsWith('连通正常') ? <CheckCircle2 size={13} /> : <XCircle size={13} />}
                  {testInfo[p.id]}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function ModelSection() {
  const models = useAppStore((s) => s.models)
  const providers = useAppStore((s) => s.providers)
  const refreshModels = useAppStore((s) => s.refreshModels)
  const push = useToastStore((s) => s.push)

  const [providerId, setProviderId] = useState('')
  const [modelId, setModelId] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [tags, setTags] = useState<string[]>([])
  const [temperature, setTemperature] = useState('0.3')
  const [maxTokens, setMaxTokens] = useState('4096')
  const [isDefault, setIsDefault] = useState(false)
  const [busyId, setBusyId] = useState<string | null>(null)
  const [testInfo, setTestInfo] = useState<Record<string, string>>({})
  const [editingModelId, setEditingModelId] = useState<string | null>(null)
  const [editModelForm, setEditModelForm] = useState<{
    model_id: string
    display_name: string
    tags: string[]
    temperature: string
    max_tokens: string
    extra_params: string
  }>({
    model_id: '',
    display_name: '',
    tags: [],
    temperature: '',
    max_tokens: '',
    extra_params: '',
  })

  const startEditModel = (m: ModelRecord) => {
    const dp = { ...(m.default_params || {}) }
    const temp = dp.temperature != null ? String(dp.temperature) : ''
    const maxTok = dp.max_tokens != null ? String(dp.max_tokens) : ''
    delete dp.temperature
    delete dp.max_tokens
    setEditingModelId(m.id)
    setEditModelForm({
      model_id: m.model_id,
      display_name: m.display_name,
      tags: [...(m.tags || [])],
      temperature: temp,
      max_tokens: maxTok,
      extra_params: Object.keys(dp).length ? JSON.stringify(dp) : '',
    })
  }

  const saveEditModel = async () => {
    if (!editingModelId || !editModelForm.model_id.trim()) {
      push('模型 ID 必填', 'info')
      return
    }
    let params: Record<string, unknown> = {}
    if (editModelForm.extra_params.trim()) {
      try {
        params = JSON.parse(editModelForm.extra_params)
      } catch {
        push('其他默认参数不是合法 JSON', 'error')
        return
      }
    }
    if (editModelForm.temperature.trim() !== '') params.temperature = Number(editModelForm.temperature)
    if (editModelForm.max_tokens.trim() !== '') params.max_tokens = Number(editModelForm.max_tokens)
    try {
      await api.updateModel(editingModelId, {
        model_id: editModelForm.model_id,
        display_name: editModelForm.display_name || editModelForm.model_id,
        tags: editModelForm.tags,
        default_params: params,
      })
      setEditingModelId(null)
      await refreshModels()
      push('模型已更新', 'success')
    } catch (err) {
      push(err instanceof ApiError ? err.message : '更新失败', 'error')
    }
  }

  useEffect(() => {
    if (!providerId && providers.length) setProviderId(providers[0].id)
  }, [providers, providerId])

  const create = async () => {
    if (!providerId || !modelId.trim()) {
      push('选择 Provider 并填写模型 ID', 'info')
      return
    }
    const params: Record<string, unknown> = {}
    if (temperature.trim() !== '') params.temperature = Number(temperature)
    if (maxTokens.trim() !== '') params.max_tokens = Number(maxTokens)
    try {
      await api.createModel({
        provider_id: providerId,
        model_id: modelId,
        display_name: displayName || modelId,
        tags,
        default_params: params,
        is_default: isDefault,
        is_enabled: true,
      })
      setModelId('')
      setDisplayName('')
      setTags([])
      setIsDefault(false)
      await refreshModels()
      push('模型已添加', 'success')
    } catch (err) {
      push(err instanceof ApiError ? err.message : '添加失败', 'error')
    }
  }

  const test = async (m: ModelRecord) => {
    setBusyId(m.id)
    try {
      const r = await api.testModel(m.id)
      setTestInfo((prev) => ({
        ...prev,
        [m.id]: r.ok
          ? `可调用 · 首字 ${r.ttft_ms ?? r.latency_ms} ms · 返回「${r.sample ?? ''}」`
          : `失败：${r.error}${r.hint ? ' — ' + r.hint : ''}`,
      }))
    } finally {
      setBusyId(null)
    }
  }

  const remove = async (m: ModelRecord) => {
    await api.deleteModel(m.id)
    await refreshModels()
  }

  const setDefault = async (m: ModelRecord) => {
    await api.updateModel(m.id, { is_default: true })
    await refreshModels()
  }

  const toggle = async (m: ModelRecord) => {
    await api.updateModel(m.id, { is_enabled: !m.is_enabled })
    await refreshModels()
  }

  return (
    <div className="mt-6">
      <div className="mb-3 flex items-center gap-2 text-[14px] font-medium">
        <Cpu size={15} />
        模型
      </div>

      <div className="mb-4 rounded-lg p-3" style={{ background: 'var(--bg-elevated)' }}>
        <div className="grid gap-3 md:grid-cols-3">
          <div>
            <div className="label">Provider</div>
            <select className="select" value={providerId} onChange={(e) => setProviderId(e.target.value)}>
              {providers.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <div className="label">模型 ID（发往接口的实际名称）</div>
            <input
              className="input"
              placeholder="例如：gpt-4o-mini / deepseek-chat"
              value={modelId}
              onChange={(e) => setModelId(e.target.value)}
            />
          </div>
          <div>
            <div className="label">展示名（可留空）</div>
            <input
              className="input"
              placeholder="例如：快模型"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
            />
          </div>
          <div>
            <div className="label">默认 temperature</div>
            <input className="input" value={temperature} onChange={(e) => setTemperature(e.target.value)} />
          </div>
          <div>
            <div className="label">默认 max_tokens</div>
            <input className="input" value={maxTokens} onChange={(e) => setMaxTokens(e.target.value)} />
          </div>
          <div className="flex items-end">
            <label className="flex items-center gap-2 text-[13px]">
              <input type="checkbox" checked={isDefault} onChange={(e) => setIsDefault(e.target.checked)} />
              设为默认模型
            </label>
          </div>
        </div>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[12px]" style={{ color: 'var(--text-dim)' }}>
              能力标签
            </span>
            {TAG_OPTIONS.map((t) => {
              const active = tags.includes(t.value)
              return (
                <button
                  key={t.value}
                  className={`chip ${active ? 'chip-active' : ''}`}
                  onClick={() =>
                    setTags((prev) => (active ? prev.filter((x) => x !== t.value) : [...prev, t.value]))
                  }
                >
                  {t.label}
                </button>
              )
            })}
          </div>
          <button className="btn btn-primary" onClick={() => void create()}>
            <Plus size={14} />
            手动添加模型
          </button>
        </div>
      </div>

      {models.length === 0 ? (
        <div className="rounded-lg p-4 text-[13px]" style={{ background: 'var(--bg-elevated)', color: 'var(--text-faint)' }}>
          还没有模型。可以点上面的「拉取模型」自动导入，或手动填写模型 ID。
        </div>
      ) : (
        <div className="space-y-2">
          {models.map((m) => (
            <div key={m.id} className="rounded-lg p-3" style={{ background: 'var(--bg-elevated)' }}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[13.5px] font-medium">{m.display_name}</span>
                    <span className="badge">{m.model_id}</span>
                    <span className="badge">{m.provider_name}</span>
                    {m.is_default && <span className="badge" style={{ color: 'var(--accent)' }}>默认</span>}
                    {!m.is_enabled && <span className="badge">已停用</span>}
                    {m.tags.map((t) => (
                      <span key={t} className="badge">
                        {t}
                      </span>
                    ))}
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <button className="btn" onClick={() => void test(m)} disabled={busyId === m.id}>
                    {busyId === m.id ? <Loader2 size={13} className="animate-spin" /> : <Plug size={13} />}
                    测试
                  </button>
                  <button
                    className="btn"
                    onClick={() =>
                      editingModelId === m.id ? setEditingModelId(null) : startEditModel(m)
                    }
                  >
                    <Pencil size={13} />
                    {editingModelId === m.id ? '收起' : '编辑'}
                  </button>
                  {!m.is_default && (
                    <button className="btn" onClick={() => void setDefault(m)}>
                      设为默认
                    </button>
                  )}
                  <button className="btn" onClick={() => void toggle(m)}>
                    {m.is_enabled ? '停用' : '启用'}
                  </button>
                  <button className="btn btn-danger" onClick={() => void remove(m)}>
                    <Trash2 size={13} />
                  </button>
                </div>
              </div>
              {editingModelId === m.id && (
                <div className="mt-3 rounded-lg p-3" style={{ background: 'var(--bg-card)' }}>
                  <div className="grid gap-3 md:grid-cols-2">
                    <div>
                      <div className="label">模型 ID</div>
                      <input
                        className="input"
                        value={editModelForm.model_id}
                        onChange={(e) =>
                          setEditModelForm((f) => ({ ...f, model_id: e.target.value }))
                        }
                      />
                    </div>
                    <div>
                      <div className="label">展示名</div>
                      <input
                        className="input"
                        value={editModelForm.display_name}
                        onChange={(e) =>
                          setEditModelForm((f) => ({ ...f, display_name: e.target.value }))
                        }
                      />
                    </div>
                    <div>
                      <div className="label">默认 temperature</div>
                      <input
                        className="input"
                        value={editModelForm.temperature}
                        onChange={(e) =>
                          setEditModelForm((f) => ({ ...f, temperature: e.target.value }))
                        }
                      />
                    </div>
                    <div>
                      <div className="label">默认 max_tokens</div>
                      <input
                        className="input"
                        value={editModelForm.max_tokens}
                        onChange={(e) =>
                          setEditModelForm((f) => ({ ...f, max_tokens: e.target.value }))
                        }
                      />
                    </div>
                    <div className="md:col-span-2">
                      <div className="label">其他默认参数（JSON，可留空）</div>
                      <input
                        className="input font-mono text-[12px]"
                        placeholder='{"thinking_budget": 1024}'
                        value={editModelForm.extra_params}
                        onChange={(e) =>
                          setEditModelForm((f) => ({ ...f, extra_params: e.target.value }))
                        }
                      />
                    </div>
                  </div>
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      {TAG_OPTIONS.map((t) => {
                        const active = editModelForm.tags.includes(t.value)
                        return (
                          <button
                            key={t.value}
                            className={`chip ${active ? 'chip-active' : ''}`}
                            onClick={() =>
                              setEditModelForm((f) => ({
                                ...f,
                                tags: active
                                  ? f.tags.filter((x) => x !== t.value)
                                  : [...f.tags, t.value],
                              }))
                            }
                          >
                            {t.label}
                          </button>
                        )
                      })}
                    </div>
                    <div className="flex gap-2">
                      <button className="btn" onClick={() => setEditingModelId(null)}>
                        取消
                      </button>
                      <button className="btn btn-primary" onClick={() => void saveEditModel()}>
                        保存修改
                      </button>
                    </div>
                  </div>
                </div>
              )}
              {testInfo[m.id] && (
                <div
                  className="mt-2 flex items-center gap-1.5 text-[12.5px]"
                  style={{ color: testInfo[m.id].startsWith('可调用') ? 'var(--accent)' : 'var(--danger)' }}
                >
                  {testInfo[m.id].startsWith('可调用') ? <CheckCircle2 size={13} /> : <XCircle size={13} />}
                  {testInfo[m.id]}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function BackupSection() {
  const refreshSessions = useAppStore((s) => s.refreshSessions)
  const refreshProviders = useAppStore((s) => s.refreshProviders)
  const refreshModels = useAppStore((s) => s.refreshModels)
  const push = useToastStore((s) => s.push)
  const fileRef = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const [resultText, setResultText] = useState('')

  const handleExport = async () => {
    setBusy(true)
    try {
      const data = await api.exportBackup()
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json;charset=utf-8' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `clarify-backup-${new Date().toISOString().slice(0, 10)}.json`
      a.click()
      URL.revokeObjectURL(url)
      push('备份已导出（不含 API Key）', 'success')
    } catch (err) {
      push(err instanceof ApiError ? err.message : '导出备份失败', 'error')
    } finally {
      setBusy(false)
    }
  }

  const handleImport = async (file: File) => {
    setBusy(true)
    setResultText('')
    try {
      const text = await file.text()
      const parsed = JSON.parse(text) as Record<string, unknown>
      const res = await api.importBackup(parsed)
      const c = res.imported
      setResultText(
        `已合并导入：会话 ${c.sessions ?? 0} · 轮次 ${c.session_turns ?? 0} · 版本 ${c.session_versions ?? 0} · Provider ${c.providers ?? 0} · 模型 ${c.models ?? 0} · 专属指令 ${c.user_profiles ?? 0}`,
      )
      await Promise.all([refreshSessions(), refreshProviders(), refreshModels()])
      push('备份导入完成', 'success')
    } catch (err) {
      push(err instanceof Error ? err.message : '导入备份失败', 'error')
    } finally {
      setBusy(false)
      if (fileRef.current) fileRef.current.value = ''
    }
  }

  return (
    <div className="mt-6">
      <div className="mb-3 flex items-center justify-between">
        <div className="text-[14px] font-medium">数据备份与导入</div>
      </div>
      <div className="rounded-lg p-3" style={{ background: 'var(--bg-elevated)' }}>
        <div className="text-[12.5px]" style={{ color: 'var(--text-dim)' }}>
          导出为 JSON 整库备份（包含会话、轮次、版本历史、专属指令和 Provider/模型结构，出于安全考虑不含 API Key）。
          导入采用增量合并策略，不会覆盖现有会话与密钥。
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button className="btn" onClick={() => void handleExport()} disabled={busy}>
            <Download size={14} />
            导出 JSON 备份
          </button>
          <button className="btn" onClick={() => fileRef.current?.click()} disabled={busy}>
            <Upload size={14} />
            导入备份恢复
          </button>
          <input
            ref={fileRef}
            type="file"
            accept=".json,application/json"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file) void handleImport(file)
            }}
          />
        </div>
        {resultText && (
          <div className="mt-2 text-[12.5px]" style={{ color: 'var(--accent)' }}>
            {resultText}
          </div>
        )}
      </div>
    </div>
  )
}

export default function SettingsModal({ onClose }: { onClose: () => void }) {
  const [encryption, setEncryption] = useState<boolean | null>(null)
  const [encryptionSource, setEncryptionSource] = useState<string>('')

  useEffect(() => {
    void api
      .listProviders()
      .then((r) => {
        setEncryption(r.encryption_enabled)
        setEncryptionSource(r.encryption_source || '')
      })
      .catch(() => setEncryption(null))
  }, [])

  const encLabel =
    encryptionSource === 'env'
      ? ' · 已启用静态加密（环境变量 SECRET_KEY）'
      : encryptionSource === 'auto_file'
        ? ' · 已启用静态加密（数据目录自动密钥）'
        : encryption === true
          ? ' · 已启用静态加密'
          : encryption === false
            ? ' · 未启用静态加密（降级明文）'
            : ''

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div
          className="flex items-center justify-between border-b px-5 py-3.5"
          style={{ borderColor: 'var(--border)' }}
        >
          <div>
            <div className="text-[15px] font-medium">模型与 API 设置</div>
            <div className="text-[12px]" style={{ color: 'var(--text-faint)' }}>
              密钥只存服务端，前端只看到脱敏值{encLabel}
            </div>
          </div>
          <button className="chip" onClick={onClose}>
            <X size={15} />
          </button>
        </div>

        <div className="overflow-y-auto p-5">
          <ProviderSection />
          <ModelSection />
          <BackupSection />
        </div>
      </div>
    </div>
  )
}

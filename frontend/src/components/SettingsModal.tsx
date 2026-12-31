import { useEffect, useState } from 'react'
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
                  <button className="btn" onClick={() => void toggle(p)}>
                    {p.is_enabled ? '停用' : '启用'}
                  </button>
                  <button className="btn btn-danger" onClick={() => void remove(p)}>
                    <Trash2 size={13} />
                  </button>
                </div>
              </div>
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

export default function SettingsModal({ onClose }: { onClose: () => void }) {
  const [encryption, setEncryption] = useState<boolean | null>(null)

  useEffect(() => {
    void api
      .listProviders()
      .then((r) => setEncryption(r.encryption_enabled))
      .catch(() => setEncryption(null))
  }, [])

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
              密钥只存服务端，前端只看到脱敏值
              {encryption === false && ' · 当前未设置 SECRET_KEY，密钥以明文存库'}
              {encryption === true && ' · 已启用静态加密'}
            </div>
          </div>
          <button className="chip" onClick={onClose}>
            <X size={15} />
          </button>
        </div>

        <div className="overflow-y-auto p-5">
          <ProviderSection />
          <ModelSection />
        </div>
      </div>
    </div>
  )
}

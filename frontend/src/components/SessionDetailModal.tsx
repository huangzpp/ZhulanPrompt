import { useEffect, useState } from 'react'
import {
  X,
  Copy,
  Check,
  Download,
  Trash2,
  History,
  MessageSquare,
  FileText,
  Loader2,
  ArrowRight,
  ChevronDown,
} from 'lucide-react'
import { api } from '../api/client'
import type { SessionDetail } from '../types'
import { formatFullTime, formatWhen, stageLabel } from '../utils'

interface Props {
  sessionId: string
  onClose: () => void
  onOpenInWorkbench: (id: string) => void
  onDelete: (id: string) => void
}

export default function SessionDetailModal({
  sessionId,
  onClose,
  onOpenInWorkbench,
  onDelete,
}: Props) {
  const [detail, setDetail] = useState<SessionDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [copiedKey, setCopiedKey] = useState('')
  const [expanded, setExpanded] = useState<Record<string, boolean>>({})

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError('')
    ;(async () => {
      try {
        const d = await api.getSession(sessionId)
        if (!cancelled) setDetail(d)
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : '读取历史失败')
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [sessionId])

  const copy = async (key: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedKey(key)
      window.setTimeout(() => setCopiedKey(''), 1500)
    } catch {
      /* 剪贴板不可用时用户可手动复制 */
    }
  }

  const exportMd = async () => {
    try {
      const text = (await api.exportSession(sessionId, 'md')) as string
      const blob = new Blob([text], { type: 'text/markdown;charset=utf-8' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `${detail?.title || '明意历史'}.md`
      a.click()
      URL.revokeObjectURL(url)
    } catch {
      /* 导出失败时保持静默，用户仍可复制正文 */
    }
  }

  const toggle = (key: string) => setExpanded((prev) => ({ ...prev, [key]: !prev[key] }))

  const state = detail?.state || {}
  const turns = detail?.turns || []
  const versions = detail?.versions || []

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div
          className="flex items-start justify-between gap-3 border-b px-5 py-3.5"
          style={{ borderColor: 'var(--border)' }}
        >
          <div className="min-w-0">
            <div className="flex items-center gap-2 text-[15px] font-medium">
              <History size={16} style={{ color: 'var(--accent)' }} />
              历史详情
            </div>
            <div className="mt-0.5 truncate text-[13px]" style={{ color: 'var(--text-dim)' }}>
              {detail?.title || '读取中…'}
            </div>
          </div>
          <button className="chip shrink-0" onClick={onClose}>
            <X size={15} />
          </button>
        </div>

        <div className="overflow-y-auto p-5">
          {loading && (
            <div className="flex items-center gap-2 text-[13px]" style={{ color: 'var(--text-faint)' }}>
              <Loader2 size={14} className="animate-spin" />
              读取中…
            </div>
          )}

          {error && (
            <div
              className="rounded-lg p-3 text-[13px]"
              style={{ background: 'var(--danger-bg)', color: 'var(--danger)' }}
            >
              {error}
            </div>
          )}

          {!loading && !error && detail && (
            <>
              {/* 元信息 */}
              <div className="mb-4 flex flex-wrap items-center gap-2 text-[12px]">
                <span className="badge">更新于 {formatFullTime(detail.updated_at)}</span>
                <span className="badge">创建于 {formatFullTime(detail.created_at)}</span>
                <span className="badge">轮次 {turns.length}</span>
                <span className="badge">版本 {versions.length}</span>
                {detail.incognito && <span className="badge">无痕</span>}
                {detail.is_starred && <span className="badge">已收藏</span>}
              </div>

              {/* 当前原话 */}
              <Section
                title="原话（完整内容）"
                icon={<MessageSquare size={13} />}
                action={
                  state.input ? (
                    <CopyButton
                      copied={copiedKey === 'input'}
                      onClick={() => void copy('input', state.input || '')}
                    />
                  ) : null
                }
              >
                {state.input ? (
                  <div className="text-[13px] whitespace-pre-wrap">{state.input}</div>
                ) : (
                  <div className="text-[13px]" style={{ color: 'var(--text-faint)' }}>
                    这条记录没有保存原话。
                  </div>
                )}
              </Section>

              {state.facts?.trim() && (
                <Section title="补充材料" icon={<FileText size={13} />}>
                  <div className="text-[13px] whitespace-pre-wrap">{state.facts}</div>
                </Section>
              )}

              {state.previous?.trim() && (
                <Section title="上次结果（纠偏对照）" icon={<FileText size={13} />}>
                  <div className="text-[13px] whitespace-pre-wrap">{state.previous}</div>
                </Section>
              )}

              {state.correction?.trim() && (
                <Section title="这次要改什么" icon={<FileText size={13} />}>
                  <div className="text-[13px] whitespace-pre-wrap">{state.correction}</div>
                </Section>
              )}

              {/* 轮次记录 */}
              <div className="mt-4">
                <div className="label flex items-center gap-1.5">
                  <History size={13} />
                  每轮记录（{turns.length}）
                </div>
                {turns.length === 0 ? (
                  <div className="text-[12.5px]" style={{ color: 'var(--text-faint)' }}>
                    还没有产生过产物，只保存了草稿。
                  </div>
                ) : (
                  <div className="space-y-2">
                    {[...turns].reverse().map((t) => {
                      const key = `turn-${t.id}`
                      const open = expanded[key] ?? false
                      return (
                        <div
                          key={t.id}
                          className="rounded-lg p-3"
                          style={{ background: 'var(--bg-elevated)' }}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
                              <span>#{t.turn_index}</span>
                              <span className="badge">{stageLabel(t.stage)}</span>
                              {t.source_model && <span className="badge">{t.source_model}</span>}
                              <span style={{ color: 'var(--text-faint)' }}>
                                {formatWhen(t.created_at)}
                              </span>
                            </div>
                            <div className="flex items-center gap-1">
                              {t.output_prompt && (
                                <CopyButton
                                  copied={copiedKey === key}
                                  onClick={() => void copy(key, t.output_prompt)}
                                />
                              )}
                              <button className="chip !px-1.5" onClick={() => toggle(key)}>
                                <ChevronDown size={13} className={open ? 'rotate-180' : ''} />
                              </button>
                            </div>
                          </div>

                          <div
                            className={`mt-1.5 text-[13px] whitespace-pre-wrap ${
                              open ? '' : 'line-clamp-3'
                            }`}
                          >
                            {t.output_prompt || '（这一轮没有产物）'}
                          </div>

                          {open && (
                            <div className="mt-2 space-y-2">
                              {t.intent && (
                                <div className="text-[12.5px]" style={{ color: 'var(--text-dim)' }}>
                                  <span style={{ color: 'var(--text-faint)' }}>本轮交付：</span>
                                  {t.intent}
                                </div>
                              )}
                              {t.explanation && (
                                <div className="text-[12.5px]" style={{ color: 'var(--text-dim)' }}>
                                  <span style={{ color: 'var(--text-faint)' }}>说明：</span>
                                  {t.explanation}
                                </div>
                              )}
                              {t.notes?.length > 0 && (
                                <div className="text-[12.5px]" style={{ color: 'var(--text-dim)' }}>
                                  <span style={{ color: 'var(--text-faint)' }}>核对要点：</span>
                                  {t.notes.join('；')}
                                </div>
                              )}
                              {t.questions?.length > 0 && (
                                <div className="text-[12.5px]" style={{ color: 'var(--text-dim)' }}>
                                  <span style={{ color: 'var(--text-faint)' }}>追问：</span>
                                  {t.questions.map((q) => q.text).join('；')}
                                </div>
                              )}
                              {t.raw_input && t.raw_input !== state.input && (
                                <div>
                                  <div className="text-[12px]" style={{ color: 'var(--text-faint)' }}>
                                    当时的原话
                                  </div>
                                  <div
                                    className="text-[12.5px] whitespace-pre-wrap"
                                    style={{ color: 'var(--text-dim)' }}
                                  >
                                    {t.raw_input}
                                  </div>
                                </div>
                              )}
                              {t.reasoning_text && (
                                <div>
                                  <div className="text-[12px]" style={{ color: 'var(--text-faint)' }}>
                                    思考过程（未计入产物）
                                  </div>
                                  <div
                                    className="max-h-[200px] overflow-auto text-[12.5px] whitespace-pre-wrap"
                                    style={{ color: 'var(--text-dim)' }}
                                  >
                                    {t.reasoning_text}
                                  </div>
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      )
                    })}
                  </div>
                )}
              </div>

              {/* 版本历史 */}
              {versions.length > 0 && (
                <div className="mt-4">
                  <div className="label flex items-center gap-1.5">
                    <History size={13} />
                    版本历史（{versions.length}）
                  </div>
                  <div className="space-y-1.5">
                    {versions.map((v) => {
                      const key = `ver-${v.id}`
                      const open = expanded[key] ?? false
                      return (
                        <div
                          key={v.id}
                          className="rounded-lg px-3 py-2"
                          style={{ background: 'var(--bg-elevated)' }}
                        >
                          <div className="flex items-center justify-between gap-2 text-[12.5px]">
                            <div className="flex flex-wrap items-center gap-2">
                              <span>#{v.seq}</span>
                              {v.source_model && <span className="badge">{v.source_model}</span>}
                              <span style={{ color: 'var(--text-faint)' }}>
                                {formatWhen(v.created_at)}
                              </span>
                            </div>
                            <div className="flex items-center gap-1">
                              <CopyButton
                                copied={copiedKey === key}
                                onClick={() => void copy(key, v.body)}
                              />
                              <button className="chip !px-1.5" onClick={() => toggle(key)}>
                                <ChevronDown size={13} className={open ? 'rotate-180' : ''} />
                              </button>
                            </div>
                          </div>
                          <div
                            className={`mt-1 text-[12.5px] whitespace-pre-wrap ${
                              open ? '' : 'line-clamp-2'
                            }`}
                            style={{ color: 'var(--text-dim)' }}
                          >
                            {v.body}
                          </div>
                        </div>
                      )
                    })}
                  </div>
                </div>
              )}
            </>
          )}
        </div>

        <div
          className="flex flex-wrap items-center justify-between gap-2 border-t px-5 py-3"
          style={{ borderColor: 'var(--border)' }}
        >
          <button
            className="btn"
            onClick={() => onDelete(sessionId)}
            disabled={loading || !!error}
            style={{ color: 'var(--danger)' }}
          >
            <Trash2 size={14} />
            删除
          </button>
          <div className="flex items-center gap-2">
            <button className="btn" onClick={() => void exportMd()} disabled={loading || !!error}>
              <Download size={14} />
              导出
            </button>
            <button
              className="btn btn-primary"
              onClick={() => onOpenInWorkbench(sessionId)}
              disabled={loading || !!error}
            >
              在工作台中打开
              <ArrowRight size={14} />
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

function Section({
  title,
  icon,
  action,
  children,
}: {
  title: string
  icon?: React.ReactNode
  action?: React.ReactNode
  children: React.ReactNode
}) {
  return (
    <div className="mb-3">
      <div className="mb-1 flex items-center justify-between gap-2">
        <div className="label !mb-0 flex items-center gap-1.5">
          {icon}
          {title}
        </div>
        {action}
      </div>
      <div
        className="max-h-[280px] overflow-auto rounded-lg p-3"
        style={{ background: 'var(--bg-input)', border: '1px solid var(--border)' }}
      >
        {children}
      </div>
    </div>
  )
}

function CopyButton({ copied, onClick }: { copied: boolean; onClick: () => void }) {
  return (
    <button className="chip !px-2 !py-1" onClick={onClick} title="复制">
      {copied ? <Check size={13} /> : <Copy size={13} />}
      {copied ? '已复制' : '复制'}
    </button>
  )
}

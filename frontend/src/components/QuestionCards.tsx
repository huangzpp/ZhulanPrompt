import { useState } from 'react'
import { Check, HelpCircle, Hand, SkipForward, Plus } from 'lucide-react'
import type { QuestionOut } from '../types'

interface Props {
  questions: QuestionOut[]
  onAnswer: (q: QuestionOut, value: string | null) => void
  busy: boolean
  title?: string
  subtitle?: string
}

export default function QuestionCards({ questions, onAnswer, busy, title, subtitle }: Props) {
  const [multi, setMulti] = useState<Record<string, string[]>>({})
  const [custom, setCustom] = useState<Record<string, string>>({})
  const [editing, setEditing] = useState<Record<string, boolean>>({})

  if (!questions.length) return null

  const toggleMulti = (q: QuestionOut, option: string) => {
    setMulti((prev) => {
      const current = prev[q.id] || []
      const next = current.includes(option)
        ? current.filter((v) => v !== option)
        : [...current, option]
      const pieces = [...next]
      const extra = (custom[q.id] || '').trim()
      if (extra) pieces.push(extra)
      onAnswer(q, pieces.length ? pieces.join('、') : null)
      return { ...prev, [q.id]: next }
    })
  }

  const saveCustom = (q: QuestionOut) => {
    const extra = (custom[q.id] || '').trim()
    if (!extra) return
    if (q.multi) {
      const picks = multi[q.id] || []
      onAnswer(q, [...picks, extra].join('、'))
    } else {
      onAnswer(q, extra)
    }
    setEditing((prev) => ({ ...prev, [q.id]: false }))
  }

  return (
    <div className="card p-4">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <HelpCircle size={16} style={{ color: 'var(--accent)' }} />
        <span className="text-[14px] font-medium">{title ?? `需要你拍板（${questions.length}）`}</span>
        {subtitle && (
          <span className="text-[12px]" style={{ color: 'var(--text-faint)' }}>
            {subtitle}
          </span>
        )}
      </div>

      <div className="space-y-3">
        {questions.map((q) => {
          const answered = q.answered
          const picks = multi[q.id] || []
          const showCustom =
            editing[q.id] || q.multi || (answered !== null && !q.options.includes(answered))
          return (
            <div key={q.id} className="rounded-lg p-3" style={{ background: 'var(--bg-elevated)' }}>
              <div className="mb-1 flex items-start justify-between gap-2">
                <div className="text-[13.5px] font-medium">{q.text}</div>
                <button
                  className="chip shrink-0 !px-2 !py-1"
                  onClick={() => onAnswer(q, null)}
                  disabled={busy}
                  title="跳过：按待确认处理，不视为授权"
                >
                  <SkipForward size={12} />
                  {q.skipped ? '已跳过' : '跳过'}
                </button>
              </div>

              {q.reason && (
                <div className="mb-2 text-[12.5px]" style={{ color: 'var(--text-dim)' }}>
                  {q.reason}
                </div>
              )}

              {!q.recommended && (
                <div
                  className="mb-2 flex items-center gap-1.5 text-[12px]"
                  style={{ color: 'var(--warn)' }}
                >
                  <Hand size={12} />
                  这一项请单独选择，也可以跳过。
                </div>
              )}

              <div className="flex flex-col gap-1.5">
                {q.options.map((option, index) => {
                  const on = q.multi ? picks.includes(option) : answered === option
                  const isRecommended = q.recommended && q.recommended_option === option
                  return (
                    <button
                      key={option}
                      className="flex items-center gap-2 rounded-lg px-3 py-2 text-left text-[13px]"
                      style={{
                        background: on ? 'var(--accent-bg)' : 'var(--bg-card)',
                        border: `1px solid ${on ? 'var(--accent-border)' : 'var(--border)'}`,
                        color: on ? 'var(--accent)' : 'var(--text)',
                      }}
                      disabled={busy}
                      onClick={() => (q.multi ? toggleMulti(q, option) : onAnswer(q, option))}
                    >
                      <span className="mt-0.5 w-3 shrink-0">
                        {on && <Check size={13} />}
                      </span>
                      <span className="min-w-0 flex-1">{option}</span>
                      {isRecommended && (
                        <span
                          className="shrink-0 rounded-full px-2 py-0.5 text-[11px]"
                          style={{ background: 'var(--accent-bg)', color: 'var(--accent)' }}
                        >
                          推荐
                        </span>
                      )}
                      {index === 0 && q.multi && <span className="shrink-0 text-[11px] opacity-60">可多选</span>}
                    </button>
                  )
                })}
              </div>

              {showCustom ? (
                <div className="mt-2 flex items-center gap-2">
                  <input
                    className="input text-[12.5px]"
                    placeholder={q.multi ? '其他补充（可选）' : '按你的想法回答'}
                    value={custom[q.id] ?? (answered && !q.options.includes(answered) ? answered : '')}
                    onChange={(e) => setCustom((prev) => ({ ...prev, [q.id]: e.target.value }))}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault()
                        saveCustom(q)
                      }
                    }}
                  />
                  <button className="btn" onClick={() => saveCustom(q)} disabled={busy}>
                    确定
                  </button>
                </div>
              ) : (
                <button
                  className="chip mt-2 !px-2 !py-1"
                  onClick={() => setEditing((prev) => ({ ...prev, [q.id]: true }))}
                >
                  <Plus size={12} />
                  自己补充
                </button>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

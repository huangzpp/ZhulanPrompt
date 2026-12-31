import { useState } from 'react'
import { Check, HelpCircle, Hand, SkipForward, Plus } from 'lucide-react'
import type { QuestionOut } from '../types'

interface Props {
  questions: QuestionOut[]
  onAnswer: (q: QuestionOut, value: string | null) => void
  onAcceptRecommended?: (targets: QuestionOut[]) => void
  busy: boolean
  title?: string
  subtitle?: string
  /** 当前选择记录：优先于问题自带的 answered/skipped（模型追问不带这两个字段） */
  decisions?: Record<string, string>
  skipped?: string[]
  compact?: boolean
}

export default function QuestionCards({
  questions,
  onAnswer,
  onAcceptRecommended,
  busy,
  title,
  subtitle,
  decisions,
  skipped,
  compact = false,
}: Props) {
  const [multi, setMulti] = useState<Record<string, string[]>>({})
  const [custom, setCustom] = useState<Record<string, string>>({})
  const [editing, setEditing] = useState<Record<string, boolean>>({})

  if (!questions.length) return null

  const recommendedTargets = questions.filter((q) => {
    const answered = decisions?.[q.id] ?? q.answered ?? null
    const isSkipped = skipped ? skipped.includes(q.id) : !!q.skipped
    return q.recommended && Boolean(q.recommended_option) && answered === null && !isSkipped
  })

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
    <div className={compact ? '' : 'card p-4'}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <HelpCircle size={16} style={{ color: 'var(--accent)' }} />
          <span className="text-[14px] font-medium">{title ?? `需要你拍板（${questions.length}）`}</span>
          {subtitle && (
            <span className="text-[12px]" style={{ color: 'var(--text-faint)' }}>
              {subtitle}
            </span>
          )}
        </div>
        {onAcceptRecommended && recommendedTargets.length >= 2 && (
          <button
            className="chip"
            disabled={busy}
            onClick={() => onAcceptRecommended(recommendedTargets)}
            title="仅填选带有保守推荐的问题，不含需人工确认的权限题"
          >
            <Check size={12} />
            按推荐填选（{recommendedTargets.length}）
          </button>
        )}
      </div>

      <div className="space-y-3">
        {questions.map((q) => {
          // 模型追问（ai.*）不带 answered/skipped，必须从当前选择记录里取
          const answered = decisions?.[q.id] ?? q.answered ?? null
          const isSkipped = skipped ? skipped.includes(q.id) : !!q.skipped
          const picks = multi[q.id] || []
          const isCustom = answered !== null && !q.options.includes(answered)
          const showCustom = editing[q.id] || q.multi || isCustom
          return (
            <div key={q.id} className="rounded-lg p-3" style={{ background: 'var(--bg-elevated)' }}>
              <div className="mb-1 flex items-start justify-between gap-2">
                <div className="text-[13.5px] font-medium">{q.text}</div>
                <button
                  className={`chip shrink-0 !px-2 !py-1 ${isSkipped ? 'chip-active' : ''}`}
                  onClick={() => onAnswer(q, null)}
                  disabled={busy}
                  title="跳过：按待确认处理，不视为授权"
                >
                  <SkipForward size={12} />
                  {isSkipped ? '已跳过' : '跳过'}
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
                      type="button"
                      className={`option ${on ? 'option-on' : ''}`}
                      aria-pressed={on}
                      disabled={busy}
                      onClick={() => (q.multi ? toggleMulti(q, option) : onAnswer(q, option))}
                    >
                      <span
                        className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full"
                        style={{
                          border: `1.5px solid ${on ? 'var(--accent)' : 'var(--border-strong)'}`,
                          background: on ? 'var(--accent)' : 'transparent',
                          color: 'var(--bg-app)',
                        }}
                      >
                        {on && <Check size={11} strokeWidth={3} />}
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
                      {index === 0 && q.multi && (
                        <span className="shrink-0 text-[11px] opacity-60">可多选</span>
                      )}
                    </button>
                  )
                })}
              </div>

              {answered !== null && !isSkipped && (
                <div
                  className="mt-2 flex items-center gap-1.5 text-[12px]"
                  style={{ color: 'var(--accent)' }}
                >
                  <Check size={12} />
                  已选：{answered}
                </div>
              )}

              {showCustom ? (
                <div className="mt-2 flex items-center gap-2">
                  <input
                    className="input text-[12.5px]"
                    placeholder={q.multi ? '其他补充（可选）' : '按你的想法回答'}
                    value={custom[q.id] ?? (isCustom && answered ? answered : '')}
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

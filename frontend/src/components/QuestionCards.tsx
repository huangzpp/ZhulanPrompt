import { useState } from 'react'
import { Check, HelpCircle, Sparkles } from 'lucide-react'
import type { ClarifyingQuestion } from '../types'

interface Props {
  questions: ClarifyingQuestion[]
  onSubmit: (answers: string[]) => void
  busy: boolean
}

export default function QuestionCards({ questions, onSubmit, busy }: Props) {
  const [selected, setSelected] = useState<Record<string, string[]>>({})
  const [freeText, setFreeText] = useState<Record<string, string>>({})

  if (!questions.length) return null

  const toggle = (q: ClarifyingQuestion, value: string) => {
    setSelected((prev) => {
      const current = prev[q.id] || []
      if (q.multi) {
        return {
          ...prev,
          [q.id]: current.includes(value) ? current.filter((v) => v !== value) : [...current, value],
        }
      }
      return { ...prev, [q.id]: current.includes(value) ? [] : [value] }
    })
  }

  const submit = () => {
    const answers: string[] = []
    for (const q of questions) {
      const picks = selected[q.id] || []
      const extra = (freeText[q.id] || '').trim()
      const parts = [...picks]
      if (extra) parts.push(extra)
      if (parts.length) answers.push(`${q.question} → ${parts.join('；')}`)
    }
    onSubmit(answers)
  }

  const answered = questions.some(
    (q) => (selected[q.id] || []).length > 0 || (freeText[q.id] || '').trim().length > 0,
  )

  return (
    <div className="card p-4">
      <div className="mb-3 flex items-center gap-2">
        <HelpCircle size={16} style={{ color: 'var(--accent)' }} />
        <span className="text-[14px] font-medium">需要你拍板（{questions.length}）</span>
        <span className="text-[12px]" style={{ color: 'var(--text-faint)' }}>
          只问会明显改变结果、且必须由你决定的事
        </span>
      </div>

      <div className="space-y-4">
        {questions.map((q) => {
          const picks = selected[q.id] || []
          return (
            <div key={q.id} className="rounded-lg p-3" style={{ background: 'var(--bg-elevated)' }}>
              <div className="mb-2 text-[13.5px]">
                {q.question}
                {q.multi && (
                  <span className="badge ml-2">可多选</span>
                )}
              </div>
              <div className="flex flex-wrap gap-2">
                {q.options.map((opt) => {
                  const active = picks.includes(opt.value)
                  return (
                    <button
                      key={opt.value}
                      className={`chip !px-3 !py-1.5 !text-[13px] ${active ? 'chip-active' : ''}`}
                      style={{ borderColor: active ? undefined : 'var(--border-strong)' }}
                      onClick={() => toggle(q, opt.value)}
                      title={opt.reason}
                    >
                      {active && <Check size={13} />}
                      {opt.label}
                      {opt.recommended && (
                        <span className="text-[11px]" style={{ color: 'var(--accent)' }}>
                          推荐
                        </span>
                      )}
                    </button>
                  )
                })}
              </div>
              {q.options.some((o) => o.recommended && o.reason) && (
                <div className="mt-2 space-y-0.5">
                  {q.options
                    .filter((o) => o.recommended && o.reason)
                    .map((o) => (
                      <div key={o.value} className="text-[12px]" style={{ color: 'var(--text-faint)' }}>
                        推荐「{o.label}」：{o.reason}
                      </div>
                    ))}
                </div>
              )}
              <input
                className="input mt-2 text-[12.5px]"
                placeholder="或补充一句你的想法（可留空）"
                value={freeText[q.id] || ''}
                onChange={(e) => setFreeText((prev) => ({ ...prev, [q.id]: e.target.value }))}
              />
            </div>
          )
        })}
      </div>

      <div className="mt-3 flex items-center justify-between gap-3">
        <span className="text-[12px]" style={{ color: 'var(--text-faint)' }}>
          不回答也可以直接继续，当前草稿已按现有信息生成。
        </span>
        <button className="btn btn-primary" disabled={busy || !answered} onClick={submit}>
          <Sparkles size={14} />
          带回答重新精修
        </button>
      </div>
    </div>
  )
}

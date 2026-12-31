import { useState } from 'react'
import { AlertTriangle, Check, Copy, Lock, ShieldCheck, Hash, ListChecks } from 'lucide-react'
import type { LocalParseResult } from '../types'

const KIND_LABEL: Record<string, string> = {
  scope: '范围限定',
  negation: '否定/禁止',
  sequence: '时序',
  temporal: '暂缓/待确认',
  mandatory: '强制',
}

interface Props {
  result: LocalParseResult
  draft: string
  onDraftChange: (v: string) => void
  onCopy: () => void
}

export default function LocalAnalysisPanel({ result, draft, onDraftChange, onCopy }: Props) {
  const [copied, setCopied] = useState(false)

  const copy = () => {
    onCopy()
    setCopied(true)
    window.setTimeout(() => setCopied(false), 1600)
  }

  return (
    <div className="card p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ShieldCheck size={16} style={{ color: 'var(--accent)' }} />
          <span className="text-[14px] font-medium">本机整理结果</span>
          <span className="badge">
            未联网 · 规则引擎 · {result.elapsed_ms} ms
          </span>
        </div>
        <button className="btn" onClick={copy}>
          {copied ? <Check size={14} /> : <Copy size={14} />}
          {copied ? '已复制草稿' : '复制草稿'}
        </button>
      </div>

      <div className="grid gap-3 md:grid-cols-2">
        {/* 约束词 */}
        <div className="rounded-lg p-3" style={{ background: 'var(--bg-elevated)' }}>
          <div className="mb-2 flex items-center gap-1.5 text-[12.5px]" style={{ color: 'var(--text-dim)' }}>
            <ListChecks size={14} />
            显式约束词（{result.constraints.length}）
          </div>
          {result.constraints.length === 0 ? (
            <div className="text-[12.5px]" style={{ color: 'var(--text-faint)' }}>
              未识别到「只 / 不要 / 先 / 必须」等限定词
            </div>
          ) : (
            <div className="flex flex-wrap gap-1.5">
              {result.constraints.map((c, i) => (
                <span key={`${c.word}-${i}`} className="badge" title={c.context}>
                  <b style={{ color: 'var(--accent)' }}>{c.word}</b>
                  <span style={{ color: 'var(--text-faint)' }}>{KIND_LABEL[c.kind] ?? c.kind}</span>
                </span>
              ))}
            </div>
          )}
        </div>

        {/* 数值 */}
        <div className="rounded-lg p-3" style={{ background: 'var(--bg-elevated)' }}>
          <div className="mb-2 flex items-center gap-1.5 text-[12.5px]" style={{ color: 'var(--text-dim)' }}>
            <Hash size={14} />
            数值与条件（{result.numerics.length}）
          </div>
          {result.numerics.length === 0 ? (
            <div className="text-[12.5px]" style={{ color: 'var(--text-faint)' }}>
              未识别到数字、单位或时间条件
            </div>
          ) : (
            <ul className="space-y-1">
              {result.numerics.map((n, i) => (
                <li key={`${n.raw}-${i}`} className="text-[12.5px]">
                  <code
                    className="rounded px-1"
                    style={{ background: 'var(--bg-card)', color: 'var(--accent)' }}
                  >
                    {n.raw}
                  </code>
                  {n.unit && (
                    <span className="ml-1" style={{ color: 'var(--text-faint)' }}>
                      = {n.value} {n.unit}
                    </span>
                  )}
                  <span className="ml-1" style={{ color: 'var(--text-faint)' }}>
                    · {n.note}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* 锁定原句 */}
        <div className="rounded-lg p-3" style={{ background: 'var(--bg-elevated)' }}>
          <div className="mb-2 flex items-center gap-1.5 text-[12.5px]" style={{ color: 'var(--text-dim)' }}>
            <Lock size={14} />
            锁定原句（{result.locked_spans.length}）
          </div>
          {result.locked_spans.length === 0 ? (
            <div className="text-[12.5px]" style={{ color: 'var(--text-faint)' }}>
              没有锁定片段。选中文字后点「锁定原句」，模型精修后会被字节级原样还原。
            </div>
          ) : (
            <ul className="space-y-1">
              {result.locked_spans.map((s) => (
                <li key={s.placeholder} className="text-[12.5px]">
                  <code className="mr-1" style={{ color: 'var(--text-faint)' }}>
                    {s.placeholder}
                  </code>
                  <span className="rounded px-1" style={{ background: 'var(--accent-bg)', color: 'var(--accent)' }}>
                    {s.original}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* 缺项 */}
        <div className="rounded-lg p-3" style={{ background: 'var(--bg-elevated)' }}>
          <div className="mb-2 flex items-center gap-1.5 text-[12.5px]" style={{ color: 'var(--text-dim)' }}>
            <AlertTriangle size={14} style={{ color: result.missing.length ? 'var(--warn)' : undefined }} />
            缺项扫描（{result.missing.length}）
          </div>
          {result.missing.length === 0 ? (
            <div className="text-[12.5px]" style={{ color: 'var(--text-faint)' }}>
              未发现明显缺项
            </div>
          ) : (
            <ul className="space-y-1.5">
              {result.missing.map((m) => (
                <li key={m.key} className="text-[12.5px]">
                  <div style={{ color: 'var(--warn)' }}>{m.label}</div>
                  <div style={{ color: 'var(--text-faint)' }}>{m.hint}</div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {/* 可编辑草稿 */}
      <div className="mt-3">
        <div className="label">结构化草稿（可直接编辑后复制，或点「模型精修」继续）</div>
        <textarea
          className="textarea font-mono text-[12.5px]"
          rows={14}
          value={draft}
          onChange={(e) => onDraftChange(e.target.value)}
        />
      </div>
    </div>
  )
}

import { useState } from 'react'
import {
  Check,
  Copy,
  FileDiff,
  CornerDownRight,
  AlertTriangle,
  ShieldCheck,
  PackageOpen,
  ListOrdered,
  Loader2,
  Lightbulb,
  ChevronDown,
} from 'lucide-react'
import type { RefineMeta, RefineResult } from '../types'
import DiffView from './DiffView'

interface Props {
  result: RefineResult | null
  meta: RefineMeta | null
  streamingText: string
  streaming: boolean
  reasoningText: string
  previousPrompt: string
  onContinueRectify: () => void
}

export default function ResultPanel({
  result,
  meta,
  streamingText,
  streaming,
  reasoningText,
  previousPrompt,
  onContinueRectify,
}: Props) {
  const [copied, setCopied] = useState(false)
  const [showDiff, setShowDiff] = useState(false)
  const [showReasoning, setShowReasoning] = useState(false)

  const text = result?.draft_prompt || streamingText
  if (!streaming && !result) return null

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    } catch {
      // 剪贴板不可用时退化为选中，用户可手动复制
    }
  }

  const usage = result?.usage || {}

  return (
    <div className="card p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[14px] font-medium">产物</span>
          {meta && (
            <span className="badge">
              {meta.provider_name} / {meta.model_display_name}
            </span>
          )}
          {meta && meta.locked_count > 0 && (
            <span className="badge">
              锁词 {meta.locked_count} 段
            </span>
          )}
          {streaming && (
            <span className="badge" style={{ color: 'var(--accent)' }}>
              <Loader2 size={12} className="animate-spin" />
              生成中
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button className="btn" onClick={copy} disabled={!text}>
            {copied ? <Check size={14} /> : <Copy size={14} />}
            {copied ? '已复制' : '一键复制'}
          </button>
          <button
            className={`btn ${showDiff ? 'btn-primary' : ''}`}
            onClick={() => setShowDiff((v) => !v)}
            disabled={!result || !previousPrompt}
            title={previousPrompt ? '对比上一版产物' : '没有上一版可对比'}
          >
            <FileDiff size={14} />
            看改动
          </button>
          <button className="btn" onClick={onContinueRectify} disabled={!result}>
            <CornerDownRight size={14} />
            作为纠偏底稿继续
          </button>
        </div>
      </div>

      {/* 思考过程：思考型模型在出正文前会先思考十几秒，这里给出行内反馈 */}
      {reasoningText && (
        <div className="mb-3">
          <button className="chip" onClick={() => setShowReasoning((v) => !v)}>
            <Lightbulb size={13} />
            {streaming && !text ? '模型思考中…' : '思考过程（未计入产物）'}
            <span style={{ color: 'var(--text-faint)' }}>{reasoningText.length} 字</span>
            <ChevronDown size={12} className={showReasoning ? 'rotate-180' : ''} />
          </button>
          {showReasoning && (
            <div
              className="mt-2 max-h-[260px] overflow-auto rounded-lg p-3 text-[12.5px] whitespace-pre-wrap"
              style={{ background: 'var(--bg-elevated)', color: 'var(--text-dim)' }}
            >
              {reasoningText}
            </div>
          )}
        </div>
      )}
      {streaming && !reasoningText && !text && (
        <div className="mb-3 flex items-center gap-2 text-[12.5px]" style={{ color: 'var(--text-faint)' }}>
          <Loader2 size={13} className="animate-spin" />
          正在连接模型…
        </div>
      )}

      {/* 锁词告警 */}
      {result && !result.lock_check_passed && (
        <div
          className="mb-3 rounded-lg p-3 text-[12.5px]"
          style={{ background: 'var(--danger-bg)', color: 'var(--danger)' }}
        >
          <div className="flex items-center gap-1.5 font-medium">
            <AlertTriangle size={14} />
            锁词校验未通过：有原句在模型输出中丢失
          </div>
          <ul className="mt-1 list-disc pl-5">
            {result.lock_warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      {result && result.lock_warnings.length > 0 && result.lock_check_passed && (
        <div
          className="mb-3 rounded-lg p-3 text-[12.5px]"
          style={{ background: 'var(--warn-bg)', color: 'var(--warn)' }}
        >
          {result.lock_warnings.map((w, i) => (
            <div key={i}>{w}</div>
          ))}
        </div>
      )}

      {/* 纯净产物框 */}
      <div
        className="rounded-lg p-3"
        style={{ background: 'var(--bg-input)', border: '1px solid var(--border)' }}
      >
        <div className="markdown-body max-h-[520px] overflow-auto">{text || '（模型尚未输出正文）'}</div>
      </div>

      {/* Diff */}
      {showDiff && result && previousPrompt && (
        <div className="mt-3">
          <DiffView before={previousPrompt} after={result.draft_prompt} />
        </div>
      )}

      {/* 改动说明 */}
      {result && result.change_notes.length > 0 && (
        <div className="mt-3">
          <div className="label flex items-center gap-1.5">
            <ListOrdered size={13} />
            改动说明
          </div>
          <ul className="space-y-1 text-[13px]" style={{ color: 'var(--text-dim)' }}>
            {result.change_notes.map((c, i) => (
              <li key={i}>· {c}</li>
            ))}
          </ul>
        </div>
      )}

      {/* 缺材料 */}
      {result && result.missing_materials.length > 0 && (
        <div className="mt-3">
          <div className="label flex items-center gap-1.5">
            <PackageOpen size={13} />
            需要你补充的材料
          </div>
          <ul className="space-y-1 text-[13px]" style={{ color: 'var(--warn)' }}>
            {result.missing_materials.map((m, i) => (
              <li key={i}>· {m}</li>
            ))}
          </ul>
        </div>
      )}

      {/* 用量与校验 */}
      <div
        className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px]"
        style={{ color: 'var(--text-faint)' }}
      >
        {usage.prompt_tokens != null && (
          <span>
            输入 {usage.prompt_tokens} tokens
            {usage.completion_tokens != null ? ` · 输出 ${usage.completion_tokens} tokens` : ''}
          </span>
        )}
        {usage.latency_ms != null && <span>耗时 {usage.latency_ms} ms</span>}
        {usage.ttft_ms != null && <span>首字 {usage.ttft_ms} ms</span>}
        {usage.first_token_ms != null &&
          usage.ttft_ms != null &&
          usage.ttft_ms - usage.first_token_ms > 500 && (
            <span>其中思考 {Math.round(usage.ttft_ms - usage.first_token_ms)} ms</span>
          )}
        {result && (
          <span className="flex items-center gap-1" style={{ color: result.lock_check_passed ? 'var(--accent)' : 'var(--danger)' }}>
            <ShieldCheck size={13} />
            {result.lock_check_passed ? '锁词全部无损保留' : '占位符异常'}
          </span>
        )}
      </div>
    </div>
  )
}

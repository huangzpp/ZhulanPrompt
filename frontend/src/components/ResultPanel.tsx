import { useState } from 'react'
import {
  Check,
  Copy,
  FileDiff,
  CornerDownRight,
  AlertTriangle,
  ShieldCheck,
  ListChecks,
  Loader2,
  Lightbulb,
  ChevronDown,
  History,
  Download,
  Quote,
  RotateCcw,
} from 'lucide-react'
import type { AdviceOut, QuestionOut, RefineMeta, VersionOut } from '../types'
import DiffView from './DiffView'
import QuestionCards from './QuestionCards'

export type AdviceSource = 'local' | 'refine' | 'original' | 'restore' | null

const SOURCE_LABEL: Record<string, string> = {
  local: '本机成稿',
  refine: '模型精修',
  original: '沿用原话',
  restore: '已恢复版本',
}

interface Props {
  advice: AdviceOut | null
  source: AdviceSource
  streaming: boolean
  streamingText: string
  reasoningText: string
  meta: RefineMeta | null
  warnings: string[]
  lockPassed: boolean
  usage: Record<string, number | null>
  versions: VersionOut[]
  previousBody: string
  reviewPrompts: string[]
  busy: boolean
  onUseOriginal: () => void
  onRestore: (seq: number) => void
  onExport: (format: 'md' | 'handoff' | 'stages') => void
  onContinueRectify: () => void
  onAnswerQuestion: (q: QuestionOut, value: string | null) => void
}

export default function ResultPanel({
  advice,
  source,
  streaming,
  streamingText,
  reasoningText,
  meta,
  warnings,
  lockPassed,
  usage,
  versions,
  previousBody,
  reviewPrompts,
  busy,
  onUseOriginal,
  onRestore,
  onExport,
  onContinueRectify,
  onAnswerQuestion,
}: Props) {
  const [copied, setCopied] = useState(false)
  const [showDiff, setShowDiff] = useState(false)
  const [showReasoning, setShowReasoning] = useState(false)
  const [showVersions, setShowVersions] = useState(false)

  const text = advice?.body || streamingText
  if (!streaming && !advice) return null

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    } catch {
      /* 剪贴板不可用时用户可手动复制 */
    }
  }

  const aiQuestions = (advice?.questions || []).filter((q) => q.id.startsWith('ai.'))

  return (
    <div className="card p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[14px] font-medium">产物</span>
          {source && <span className="badge">{SOURCE_LABEL[source] ?? source}</span>}
          {advice?.model && <span className="badge">{advice.model}</span>}
          {meta && meta.locked_count > 0 && <span className="badge">锁词 {meta.locked_count} 段</span>}
          {streaming && (
            <span className="badge" style={{ color: 'var(--accent)' }}>
              <Loader2 size={12} className="animate-spin" />
              生成中
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button className="btn" onClick={copy} disabled={!text}>
            {copied ? <Check size={14} /> : <Copy size={14} />}
            {copied ? '已复制' : '复制正文'}
          </button>
          <button
            className={`btn ${showDiff ? 'btn-primary' : ''}`}
            onClick={() => setShowDiff((v) => !v)}
            disabled={!advice || !previousBody}
            title={previousBody ? '对比上一版' : '没有上一版可对比'}
          >
            <FileDiff size={14} />
            看改动
          </button>
          <button className="btn" onClick={onUseOriginal} disabled={busy || streaming || !advice}>
            <Quote size={14} />
            沿用原话
          </button>
          <button
            className={`btn ${showVersions ? 'btn-primary' : ''}`}
            onClick={() => setShowVersions((v) => !v)}
            disabled={!versions.length}
            title="查看历史版本"
          >
            <History size={14} />
            版本 {versions.length}
          </button>
          <button className="btn" onClick={() => onExport('md')} disabled={!advice}>
            <Download size={14} />
            导出
          </button>
          <button className="btn" onClick={onContinueRectify} disabled={!advice}>
            <CornerDownRight size={14} />
            作为纠偏底稿
          </button>
        </div>
      </div>

      {/* 本轮交付 */}
      {advice?.interpretation && (
        <div className="mb-3 text-[12.5px]" style={{ color: 'var(--text-dim)' }}>
          <span style={{ color: 'var(--text-faint)' }}>本轮交付：</span>
          {advice.interpretation}
        </div>
      )}

      {/* 告警 */}
      {warnings.length > 0 && (
        <div
          className="mb-3 rounded-lg p-3 text-[12.5px]"
          style={{
            background: lockPassed ? 'var(--warn-bg)' : 'var(--danger-bg)',
            color: lockPassed ? 'var(--warn)' : 'var(--danger)',
          }}
        >
          <div className="mb-1 flex items-center gap-1.5 font-medium">
            <AlertTriangle size={14} />
            {lockPassed ? '请复核' : '锁词校验未通过'}
          </div>
          <ul className="list-disc space-y-0.5 pl-5">
            {warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      {/* 思考过程 */}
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

      {/* 正文 */}
      <div
        className="rounded-lg p-3"
        style={{ background: 'var(--bg-input)', border: '1px solid var(--border)' }}
      >
        <div className="markdown-body max-h-[520px] overflow-auto">{text || '（模型尚未输出正文）'}</div>
      </div>

      {/* 为什么这么改 */}
      {advice?.explanation && (
        <div className="mt-3 text-[12.5px]" style={{ color: 'var(--text-dim)' }}>
          <span style={{ color: 'var(--text-faint)' }}>说明：</span>
          {advice.explanation}
        </div>
      )}

      {/* 核对要点 */}
      {advice && advice.notes.length > 0 && (
        <div className="mt-3">
          <div className="label flex items-center gap-1.5">
            <ListChecks size={13} />
            核对要点
          </div>
          <ul className="space-y-1 text-[13px]" style={{ color: 'var(--text-dim)' }}>
            {advice.notes.map((n, i) => (
              <li key={i}>· {n}</li>
            ))}
          </ul>
        </div>
      )}

      {/* 本机核对提示 */}
      {reviewPrompts.length > 0 && (
        <div className="mt-3">
          <div className="label">本机核对提示（不进入正文）</div>
          <ul className="space-y-1 text-[13px]" style={{ color: 'var(--text-faint)' }}>
            {reviewPrompts.map((p, i) => (
              <li key={i}>· {p}</li>
            ))}
          </ul>
        </div>
      )}

      {/* 模型提出的追问 */}
      {aiQuestions.length > 0 && !streaming && (
        <div className="mt-3">
          <QuestionCards
            questions={aiQuestions}
            onAnswer={onAnswerQuestion}
            busy={busy}
            title={`模型想确认（${aiQuestions.length}）`}
            subtitle="回答后会重新预览并精修"
          />
        </div>
      )}

      {/* Diff */}
      {showDiff && advice && previousBody && (
        <div className="mt-3">
          <DiffView before={previousBody} after={advice.body} />
        </div>
      )}

      {/* 版本历史 */}
      {showVersions && versions.length > 0 && (
        <div className="mt-3 rounded-lg p-3" style={{ background: 'var(--bg-elevated)' }}>
          <div className="mb-2 text-[12.5px]" style={{ color: 'var(--text-dim)' }}>
            最近 {versions.length} 版（恢复会带回当时的设置与选择）
          </div>
          <div className="max-h-[240px] space-y-1.5 overflow-auto">
            {versions.map((v) => (
              <div
                key={v.id}
                className="flex items-center justify-between gap-2 rounded-lg px-2.5 py-2"
                style={{ background: 'var(--bg-card)' }}
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2 text-[12.5px]">
                    <span>#{v.seq}</span>
                    {v.source_model && <span className="badge">{v.source_model}</span>}
                    <span style={{ color: 'var(--text-faint)' }}>{v.created_at}</span>
                  </div>
                  <div className="truncate text-[12px]" style={{ color: 'var(--text-faint)' }}>
                    {v.body}
                  </div>
                </div>
                <button className="btn shrink-0" onClick={() => onRestore(v.seq)} disabled={busy}>
                  <RotateCcw size={13} />
                  恢复
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 用量 */}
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
        {advice && meta && meta.locked_count > 0 && (
          <span
            className="flex items-center gap-1"
            style={{ color: lockPassed ? 'var(--accent)' : 'var(--danger)' }}
          >
            <ShieldCheck size={13} />
            {lockPassed ? '锁词全部无损保留' : '占位符异常'}
          </span>
        )}
      </div>
    </div>
  )
}

import { useEffect, useRef, useState } from 'react'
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
  Pencil,
  Save,
  X,
} from 'lucide-react'
import type { AdviceOut, RefineMeta, VersionOut } from '../types'
import DiffView from './DiffView'

export type AdviceSource = 'local' | 'refine' | 'original' | 'restore' | 'manual' | null

const SOURCE_LABEL: Record<string, string> = {
  local: '本机成稿',
  refine: '模型精修',
  original: '沿用原话',
  restore: '已恢复版本',
  manual: '手动微调',
}

interface Props {
  advice: AdviceOut | null
  source: AdviceSource
  outputMode?: string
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
  showDiffExternal?: boolean
  onToggleDiffExternal?: (next: boolean) => void
  onUseOriginal: () => void
  onManualSave: (body: string) => void
  onRestore: (seq: number) => void
  onExport: (format: 'md' | 'handoff' | 'stages') => void
  onContinueRectify: () => void
}

export default function ResultPanel({
  advice,
  source,
  outputMode,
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
  showDiffExternal,
  onToggleDiffExternal,
  onUseOriginal,
  onManualSave,
  onRestore,
  onExport,
  onContinueRectify,
}: Props) {
  const [copied, setCopied] = useState(false)
  const [showDiffLocal, setShowDiffLocal] = useState(false)
  const [showReasoning, setShowReasoning] = useState(false)
  const [showVersions, setShowVersions] = useState(false)
  const [showExportMenu, setShowExportMenu] = useState(false)
  const [editing, setEditing] = useState(false)
  const [draftBody, setDraftBody] = useState('')
  const [compareSeq, setCompareSeq] = useState<number | 'prev'>('prev')
  const exportRef = useRef<HTMLDivElement>(null)

  const showDiff = showDiffExternal ?? showDiffLocal
  const setShowDiff = (val: boolean | ((v: boolean) => boolean)) => {
    const next = typeof val === 'function' ? val(showDiff) : val
    if (onToggleDiffExternal) onToggleDiffExternal(next)
    else setShowDiffLocal(next)
  }

  useEffect(() => {
    if (!showExportMenu) return
    const onDoc = (e: MouseEvent) => {
      if (exportRef.current && !exportRef.current.contains(e.target as Node)) setShowExportMenu(false)
    }
    document.addEventListener('mousedown', onDoc)
    return () => document.removeEventListener('mousedown', onDoc)
  }, [showExportMenu])

  useEffect(() => {
    if (editing && advice?.body) {
      setDraftBody(advice.body)
    }
  }, [editing, advice?.body])

  const text = advice?.body || streamingText
  if (!streaming && !advice) return null

  const compareTarget =
    compareSeq === 'prev'
      ? { body: previousBody, label: '上一版' }
      : (() => {
          const found = versions.find((v) => v.seq === compareSeq)
          return found ? { body: found.body, label: `#${found.seq}` } : { body: previousBody, label: '上一版' }
        })()

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    } catch {
      /* 剪贴板不可用时用户可手动复制 */
    }
  }

  const saveEdit = () => {
    if (!draftBody.trim()) return
    onManualSave(draftBody)
    setEditing(false)
  }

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
            className={`btn ${editing ? 'btn-primary' : ''}`}
            onClick={() => setEditing((v) => !v)}
            disabled={busy || streaming || !advice}
            title="直接微调产物并保存为新版本"
          >
            <Pencil size={14} />
            {editing ? '取消微调' : '微调正文'}
          </button>
          <button
            className={`btn ${showDiff ? 'btn-primary' : ''}`}
            onClick={() => setShowDiff((v) => !v)}
            disabled={!advice || (!previousBody && versions.length < 2)}
            title={previousBody || versions.length >= 2 ? '对比历史版本（Ctrl/⌘ + Shift + D）' : '没有上一版可对比'}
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
          <div className="relative" ref={exportRef}>
            <button
              className="btn"
              onClick={() => setShowExportMenu((v) => !v)}
              disabled={!advice}
              title={outputMode === 'stages' ? '支持导出 Markdown、接续任务或拆分分阶段稿' : '导出多种格式'}
            >
              <Download size={14} />
              导出
              <ChevronDown size={12} className="opacity-70" />
            </button>
            {showExportMenu && (
              <div
                className="absolute right-0 z-30 mt-1.5 w-[180px] rounded-xl p-1 shadow-lg"
                style={{ background: 'var(--bg-card)', border: '1px solid var(--border-strong)' }}
              >
                <button
                  className="flex w-full items-center rounded-lg px-2.5 py-2 text-left text-[12.5px] hover:opacity-90"
                  onClick={() => {
                    setShowExportMenu(false)
                    onExport('md')
                  }}
                >
                  导出 Markdown（.md）
                </button>
                <button
                  className="flex w-full items-center rounded-lg px-2.5 py-2 text-left text-[12.5px] hover:opacity-90"
                  onClick={() => {
                    setShowExportMenu(false)
                    onExport('handoff')
                  }}
                >
                  导出接续任务稿
                </button>
                <button
                  className="flex w-full items-center rounded-lg px-2.5 py-2 text-left text-[12.5px] hover:opacity-90"
                  onClick={() => {
                    setShowExportMenu(false)
                    onExport('stages')
                  }}
                >
                  拆分分阶段稿
                </button>
              </div>
            )}
          </div>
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
      {editing ? (
        <div className="rounded-lg p-3" style={{ background: 'var(--bg-input)', border: '1px solid var(--accent)' }}>
          <textarea
            className="textarea !border-0 !bg-transparent !p-1 font-mono text-[13px]"
            rows={12}
            value={draftBody}
            onChange={(e) => setDraftBody(e.target.value)}
            autoFocus
          />
          <div className="mt-2 flex items-center justify-end gap-2">
            <button className="btn" onClick={() => setEditing(false)}>
              <X size={13} />
              取消
            </button>
            <button className="btn btn-primary" onClick={saveEdit} disabled={busy || !draftBody.trim()}>
              <Save size={13} />
              保存为新版本
            </button>
          </div>
        </div>
      ) : (
        <div
          className="rounded-lg p-3"
          style={{ background: 'var(--bg-input)', border: '1px solid var(--border)' }}
        >
          <div className="markdown-body max-h-[520px] overflow-auto">{text || '（模型尚未输出正文）'}</div>
        </div>
      )}

      {/* 分阶段快捷提示 */}
      {outputMode === 'stages' && advice && !editing && (
        <div className="mt-2 flex items-center justify-between rounded-lg px-3 py-2 text-[12px]" style={{ background: 'var(--accent-bg)', color: 'var(--accent)' }}>
          <span>当前为分阶段稿，可一键拆成多段并逐段复制。</span>
          <button className="chip !py-1" onClick={() => onExport('stages')}>
            拆分分阶段稿
          </button>
        </div>
      )}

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

      {/* Diff */}
      {showDiff && advice && compareTarget.body && (
        <div className="mt-3">
          {versions.length >= 2 && (
            <div className="mb-2 flex items-center gap-2 text-[12px]" style={{ color: 'var(--text-dim)' }}>
              <span>对比基准版本：</span>
              <select
                className="select !w-auto !py-1 !text-[12px]"
                value={compareSeq}
                onChange={(e) => {
                  const val = e.target.value
                  setCompareSeq(val === 'prev' ? 'prev' : Number(val))
                }}
              >
                <option value="prev">上一版（默认）</option>
                {versions.map((v) => (
                  <option key={v.id} value={v.seq}>
                    #{v.seq} {v.source_model ? `(${v.source_model})` : ''} · {v.created_at}
                  </option>
                ))}
              </select>
            </div>
          )}
          <DiffView
            before={compareTarget.body}
            after={advice.body}
            beforeLabel={compareTarget.label}
            afterLabel="当前正文"
          />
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

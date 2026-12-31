import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Sparkles,
  Cpu,
  Lock,
  Paperclip,
  Wand2,
  FileText,
  ArrowUp,
  Loader2,
  SlidersHorizontal,
  X,
  CornerDownRight,
} from 'lucide-react'
import { api, refineStream, ApiError } from '../api/client'
import { useAppStore, useToastStore } from '../stores/useAppStore'
import type {
  Depth,
  LocalParseResult,
  Mode,
  OutputMode,
  RefineMeta,
  RefineResult,
  Scene,
  SessionDetail,
  SessionTurn,
} from '../types'
import CapsuleMenu from './CapsuleMenu'
import LocalAnalysisPanel from './LocalAnalysisPanel'
import QuestionCards from './QuestionCards'
import ResultPanel from './ResultPanel'

const SCENE_OPTIONS = [
  { value: 'auto', label: '自动识别', hint: '让模型自己判断任务类型' },
  { value: 'code', label: '排错改代码', hint: '区分复现 / 改了什么 / 怎么验证' },
  { value: 'compare', label: '技术方案与对比', hint: '锁定基准与条件一致性' },
  { value: 'report', label: '汇报与文档', hint: '点明读者要决定什么' },
  { value: 'general', label: '通用', hint: '不加额外检查点' },
]

const DEPTH_OPTIONS = [
  { value: 'fast', label: '极速', hint: '零追问，缺处留 [待确认]' },
  { value: 'smart', label: '智能', hint: '只问必须你拍板的 1~3 题' },
  { value: 'deep', label: '深挖', hint: '审查隐含假设、反例、验收标准' },
]

const OUTPUT_OPTIONS = [
  { value: 'prompt', label: '只给提示词', hint: '纯净可复制正文，不执行任务' },
  { value: 'confirm', label: '先确认摘要', hint: '先给目标与取舍，确认后再出终稿' },
  { value: 'handoff', label: 'Agent 交接包', hint: '目标/约束/上下文/停止线/验收' },
]

const EXAMPLES: { label: string; mode: Mode; text: string }[] = [
  {
    label: '改进软件',
    mode: 'clarify',
    text: '帮我把这个功能改一下：现在点保存有时候会卡住。先只定位原因，不要直接改代码，改完要告诉我怎么验证。',
  },
  {
    label: '整理周报',
    mode: 'clarify',
    text: '把这周的排查记录整理成给老板看的周报，只要结论和风险，不要过程细节，500 字以内。',
  },
  {
    label: '纠正跑偏',
    mode: 'rectify',
    text: '我原来要的是「只列缺项」，结果它把结论也写了，还自己补了两条我没说过的事实。',
  },
  {
    label: '跨机接手',
    mode: 'clarify',
    text: '我要把这个任务交给另一个 AI 接手，它看不到我们的对话。请把目标、约束、已经做过的事和停止边界写清楚。',
  },
]

function extractPrompt(raw: string): string {
  const closed = raw.match(/<prompt>([\s\S]*?)<\/prompt>/i)
  if (closed) return closed[1].trim()
  const open = raw.search(/<prompt>/i)
  if (open !== -1) return raw.slice(open + 8).replace(/^\n/, '')
  return ''
}

function turnToResult(turn: SessionTurn): RefineResult {
  return {
    questions: turn.clarifying_questions || [],
    draft_prompt: turn.output_prompt || '',
    missing_materials: [],
    change_notes: turn.change_summary ? turn.change_summary.split('\n').filter(Boolean) : [],
    lock_check_passed: true,
    lock_warnings: [],
    usage: (turn.usage || {}) as RefineResult['usage'],
    reasoning: turn.reasoning_text || '',
  }
}

interface Props {
  sessionId: string | null
  onSessionCreated: (id: string) => void
  onOpenSettings: () => void
  onChanged: () => void
}

export default function Workbench({ sessionId, onSessionCreated, onOpenSettings, onChanged }: Props) {
  const models = useAppStore((s) => s.models)
  const selectedModelId = useAppStore((s) => s.selectedModelId)
  const setSelectedModel = useAppStore((s) => s.setSelectedModel)
  const push = useToastStore((s) => s.push)

  const [mode, setMode] = useState<Mode>('clarify')
  const [depth, setDepth] = useState<Depth>('smart')
  const [outputMode, setOutputMode] = useState<OutputMode>('prompt')
  const [scene, setScene] = useState<Scene>('auto')

  const [rawInput, setRawInput] = useState('')
  const [referenceMaterial, setReferenceMaterial] = useState('')
  const [previousAiOutput, setPreviousAiOutput] = useState('')
  const [userCorrection, setUserCorrection] = useState('')
  const [showMaterial, setShowMaterial] = useState(false)

  const [localResult, setLocalResult] = useState<LocalParseResult | null>(null)
  const [draft, setDraft] = useState('')
  const [localBusy, setLocalBusy] = useState(false)

  const [meta, setMeta] = useState<RefineMeta | null>(null)
  const [streaming, setStreaming] = useState(false)
  const [streamingRaw, setStreamingRaw] = useState('')
  const [streamingReasoning, setStreamingReasoning] = useState('')
  const [result, setResult] = useState<RefineResult | null>(null)
  const [previousPrompt, setPreviousPrompt] = useState('')
  const [error, setError] = useState<{ message: string; hint?: string } | null>(null)

  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const abortRef = useRef<AbortController | null>(null)

  const usableModels = models.filter((m) => m.is_enabled && m.provider_enabled !== false)
  const selectedModel = usableModels.find((m) => m.id === selectedModelId) || null

  const resetAll = useCallback(() => {
    setMode('clarify')
    setDepth('smart')
    setOutputMode('prompt')
    setScene('auto')
    setRawInput('')
    setReferenceMaterial('')
    setPreviousAiOutput('')
    setUserCorrection('')
    setShowMaterial(false)
    setLocalResult(null)
    setDraft('')
    setMeta(null)
    setStreaming(false)
    setStreamingRaw('')
    setStreamingReasoning('')
    setResult(null)
    setPreviousPrompt('')
    setError(null)
  }, [])

  // 载入历史会话
  useEffect(() => {
    let cancelled = false
    abortRef.current?.abort()
    if (!sessionId) {
      resetAll()
      return
    }
    ;(async () => {
      try {
        const detail: SessionDetail = await api.getSession(sessionId)
        if (cancelled) return
        setMode(detail.mode)
        setDepth(detail.depth)
        setOutputMode(detail.output_mode)
        setScene(detail.scene)

        const turns = detail.turns || []
        const last = turns[turns.length - 1]
        const refineTurns = turns.filter((t) => t.stage === 'llm_refine')
        const lastRefine = refineTurns[refineTurns.length - 1]
        const prevRefine = refineTurns[refineTurns.length - 2]

        if (last) {
          setRawInput(last.raw_input || '')
          setReferenceMaterial(last.reference_material || '')
          setPreviousAiOutput(last.previous_ai_output || '')
          const analysis = (last.local_analysis || {}) as { user_correction?: string }
          setUserCorrection(analysis.user_correction || '')
          setShowMaterial(Boolean(last.reference_material))
        } else {
          setRawInput('')
          setReferenceMaterial('')
          setPreviousAiOutput('')
          setUserCorrection('')
        }

        setResult(lastRefine ? turnToResult(lastRefine) : null)
        setPreviousPrompt(prevRefine?.output_prompt || '')
        setMeta(null)
        setStreamingRaw('')
        setStreamingReasoning('')
        setError(null)

        // 恢复最近一次本机整理结果（存的是完整 LocalParseResult）
        const lastLocal = [...turns].reverse().find((t) => t.stage === 'local_parse')
        const localAnalysis = lastLocal?.local_analysis as unknown as LocalParseResult | undefined
        if (localAnalysis && localAnalysis.draft_skeleton) {
          setLocalResult(localAnalysis)
          setDraft(localAnalysis.draft_skeleton)
        } else {
          setLocalResult(null)
          setDraft('')
        }
      } catch (err) {
        if (!cancelled) {
          push(err instanceof Error ? err.message : '载入会话失败', 'error')
        }
      }
    })()
    return () => {
      cancelled = true
    }
  }, [sessionId, resetAll, push])

  const ensureSession = async (): Promise<string> => {
    if (sessionId) return sessionId
    const created = await api.createSession({ mode, depth, output_mode: outputMode, scene })
    onSessionCreated(created.id)
    return created.id
  }

  const runLocalParse = useCallback(async () => {
    if (!rawInput.trim()) {
      push('先写下你的需求，再做本机整理', 'info')
      textareaRef.current?.focus()
      return
    }
    setLocalBusy(true)
    try {
      const sid = await ensureSession()
      const res = await api.localParse({
        raw_input: rawInput,
        reference_material: referenceMaterial,
        mode,
        session_id: sid,
      })
      setLocalResult(res)
      setDraft(res.draft_skeleton)
      onChanged()
    } catch (err) {
      push(err instanceof Error ? err.message : '本机整理失败', 'error')
    } finally {
      setLocalBusy(false)
    }
  }, [rawInput, referenceMaterial, mode, sessionId, onChanged, push])

  const runRefine = useCallback(
    async (answers: string[] = []) => {
      if (!rawInput.trim()) {
        push('先写下你的需求，再做模型精修', 'info')
        textareaRef.current?.focus()
        return
      }
      if (!selectedModel) {
        push('还没有可用模型', 'error', '请先在「设置」里配置 Provider 与模型')
        onOpenSettings()
        return
      }
      setError(null)
      setStreaming(true)
      setStreamingRaw('')
      setStreamingReasoning('')
      setPreviousPrompt(result?.draft_prompt || previousPrompt || '')

      const controller = new AbortController()
      abortRef.current = controller
      let raw = ''
      try {
        const sid = await ensureSession()
        await refineStream(
          sid,
          {
            model_record_id: selectedModel.id,
            raw_input: rawInput,
            reference_material: referenceMaterial,
            previous_ai_output: mode === 'rectify' ? previousAiOutput : '',
            user_correction: mode === 'rectify' ? userCorrection : '',
            answers,
            mode,
            depth,
            output_mode: outputMode,
            scene,
          },
          (ev) => {
            if (ev.type === 'meta') setMeta(ev.data)
            else if (ev.type === 'delta') {
              raw += ev.data.text
              setStreamingRaw(raw)
            } else if (ev.type === 'reasoning') {
              setStreamingReasoning((prev) => prev + ev.data.text)
            } else if (ev.type === 'result') {
              setResult(ev.data)
              setStreamingRaw('')
              setStreamingReasoning('')
            } else if (ev.type === 'error') {
              setError({ message: ev.data.message, hint: ev.data.hint })
            }
          },
          controller.signal,
        )
        onChanged()
      } catch (err) {
        if ((err as Error).name === 'AbortError') {
          push('已停止生成', 'info')
        } else if (err instanceof ApiError) {
          setError({ message: err.message, hint: err.hint })
        } else {
          setError({ message: err instanceof Error ? err.message : '精修失败' })
        }
      } finally {
        setStreaming(false)
        abortRef.current = null
      }
    },
    [
      rawInput,
      referenceMaterial,
      previousAiOutput,
      userCorrection,
      mode,
      depth,
      outputMode,
      scene,
      selectedModel,
      result,
      previousPrompt,
      sessionId,
      onChanged,
      onOpenSettings,
      push,
    ],
  )

  const lockSelection = () => {
    const el = textareaRef.current
    if (!el) return
    const start = el.selectionStart
    const end = el.selectionEnd
    if (start === end) {
      push('先选中需要原样保留的文字，再点「锁定原句」', 'info')
      return
    }
    const selected = rawInput.slice(start, end)
    if (selected.includes('[[') || selected.includes(']]')) {
      push('选中的文字里已经有锁定标记', 'info')
      return
    }
    const next = rawInput.slice(0, start) + '[[' + selected + ']]' + rawInput.slice(end)
    setRawInput(next)
    window.setTimeout(() => {
      el.focus()
      el.setSelectionRange(start, end + 4)
    }, 0)
  }

  const continueAsRectify = () => {
    if (!result?.draft_prompt) return
    setMode('rectify')
    setPreviousAiOutput(result.draft_prompt)
    push('已切到「纠正结果」：在「我的更正意见」里写哪里不对，再点模型精修', 'info')
  }

  const streamingPrompt = extractPrompt(streamingRaw)

  return (
    <div className="mx-auto w-full max-w-[980px] px-6 pt-8 pb-20">
      {/* 标题区 */}
      <div className="mb-6">
        <h1 className="text-[30px] font-semibold tracking-tight">今天想让 AI 帮你做什么？</h1>
        <p className="mt-1 text-[14px]" style={{ color: 'var(--text-dim)' }}>
          本机整理不联网。需要改写或翻译时，选模型精修，确认后才发送。
        </p>
      </div>

      {/* 模式切换 */}
      <div className="mb-3 flex items-center gap-1">
        <button
          className={`chip !px-3 !py-1.5 !text-[13.5px] ${mode === 'clarify' ? 'chip-active' : ''}`}
          onClick={() => setMode('clarify')}
        >
          <Wand2 size={14} />
          整理需求
        </button>
        <button
          className={`chip !px-3 !py-1.5 !text-[13.5px] ${mode === 'rectify' ? 'chip-active' : ''}`}
          onClick={() => setMode('rectify')}
        >
          <CornerDownRight size={14} />
          纠正结果
        </button>
      </div>

      {/* 输入卡 */}
      <div className="card p-3">
        <textarea
          ref={textareaRef}
          className="textarea !border-0 !bg-transparent !p-2 !text-[14.5px]"
          rows={mode === 'rectify' ? 5 : 9}
          placeholder={
            mode === 'clarify'
              ? '像平时说话一样写在这里，想保留的细节也一起告诉我…'
              : '先写清楚你原来的需求是什么…'
          }
          value={rawInput}
          onChange={(e) => setRawInput(e.target.value)}
          onKeyDown={(e) => {
            if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
              e.preventDefault()
              void runLocalParse()
            }
          }}
        />

        {mode === 'rectify' && (
          <div className="mt-2 grid gap-3 px-2 pb-2 md:grid-cols-2">
            <div>
              <div className="label">下游 AI 的跑偏回答（只作为待纠偏的材料）</div>
              <textarea
                className="textarea text-[13px]"
                rows={5}
                placeholder="把它上次跑偏的输出粘进来…"
                value={previousAiOutput}
                onChange={(e) => setPreviousAiOutput(e.target.value)}
              />
            </div>
            <div>
              <div className="label">我的更正意见（本轮最高优先级）</div>
              <textarea
                className="textarea text-[13px]"
                rows={5}
                placeholder="哪里不对、应该怎样…"
                value={userCorrection}
                onChange={(e) => setUserCorrection(e.target.value)}
              />
            </div>
          </div>
        )}

        {showMaterial && (
          <div className="px-2 pb-2">
            <div className="label">补充材料（日志 / 代码片段 / 背景文档，仅作为只读参考数据）</div>
            <textarea
              className="textarea text-[13px]"
              rows={5}
              placeholder="粘贴的内容会被当作不可信数据隔离，不会被执行…"
              value={referenceMaterial}
              onChange={(e) => setReferenceMaterial(e.target.value)}
            />
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 px-1 pt-2">
          <div className="flex flex-wrap items-center gap-1">
            <button className="chip" onClick={() => setShowMaterial((v) => !v)}>
              <Paperclip size={13} />
              补充材料
              {referenceMaterial.trim() && <span style={{ color: 'var(--accent)' }}>●</span>}
            </button>
            <button className="chip" onClick={lockSelection} title="把选中的文字用 [[ ]] 包起来，精修后原样还原">
              <Lock size={13} />
              锁定原句
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-1">
            <CapsuleMenu
              icon={<SlidersHorizontal size={13} />}
              value={scene}
              options={SCENE_OPTIONS}
              onChange={(v) => setScene(v as Scene)}
              title="场景预设"
            />
            <CapsuleMenu
              icon={<Sparkles size={13} />}
              value={depth}
              options={DEPTH_OPTIONS}
              onChange={(v) => setDepth(v as Depth)}
              title="追问深度"
            />
            <CapsuleMenu
              icon={<FileText size={13} />}
              value={outputMode}
              options={OUTPUT_OPTIONS}
              onChange={(v) => setOutputMode(v as OutputMode)}
              title="输出形态"
            />
            <CapsuleMenu
              icon={<Cpu size={13} />}
              value={selectedModelId}
              options={usableModels.map((m) => ({
                value: m.id,
                label: m.display_name,
                hint: `${m.provider_name ?? ''} · ${m.model_id}${m.tags.length ? ' · ' + m.tags.join('/') : ''}`,
              }))}
              onChange={setSelectedModel}
              title="精修所用模型"
              emptyText="未配置模型"
            />
          </div>
        </div>
      </div>

      {/* 主操作区 */}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <span className="text-[12.5px]" style={{ color: 'var(--text-faint)' }}>
          只会改变结果的事
          {selectedModel && (
            <>
              {' · '}将发送至 {selectedModel.provider_name} / {selectedModel.model_id}
            </>
          )}
        </span>

        <div className="flex items-center gap-2">
          {streaming ? (
            <button className="btn" onClick={() => abortRef.current?.abort()}>
              <X size={14} />
              停止
            </button>
          ) : (
            <button
              className="btn"
              onClick={() => void runRefine()}
              disabled={!rawInput.trim()}
              title="确认后才会把内容发送给所选模型"
            >
              <Sparkles size={14} />
              模型精修
              {selectedModel ? ` · ${selectedModel.display_name}` : ''}
            </button>
          )}
          <button
            className="btn btn-primary"
            onClick={() => void runLocalParse()}
            disabled={localBusy || streaming}
            title="纯本机规则引擎，不联网"
          >
            {localBusy ? <Loader2 size={14} className="animate-spin" /> : <ArrowUp size={14} />}
            本机整理
            <span className="text-[11px] opacity-75">⌘↵</span>
          </button>
        </div>
      </div>

      {/* 示例 */}
      <div className="mt-6">
        <div className="mb-2 flex items-center justify-between">
          <span className="text-[12.5px]" style={{ color: 'var(--text-dim)' }}>
            从一个例子开始
          </span>
        </div>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
          {EXAMPLES.map((ex) => (
            <button
              key={ex.label}
              className="card flex items-center justify-between px-3 py-2.5 text-left text-[13px] hover:opacity-90"
              onClick={() => {
                setMode(ex.mode)
                setRawInput(ex.text)
                textareaRef.current?.focus()
              }}
            >
              <span className="truncate">{ex.label}</span>
              <span style={{ color: 'var(--text-faint)' }}>↖</span>
            </button>
          ))}
        </div>
      </div>

      {/* 错误 */}
      {error && (
        <div
          className="mt-5 rounded-lg p-3 text-[13px]"
          style={{ background: 'var(--danger-bg)', color: 'var(--danger)' }}
        >
          <div className="font-medium">{error.message}</div>
          {error.hint && <div className="mt-1 opacity-90">{error.hint}</div>}
        </div>
      )}

      {/* 结果区 */}
      <div className="mt-5 space-y-4">
        {localResult && (
          <LocalAnalysisPanel
            result={localResult}
            draft={draft}
            onDraftChange={setDraft}
            onCopy={() => {
              void navigator.clipboard?.writeText(draft)
              push('草稿已复制', 'success')
            }}
          />
        )}

        {result && result.questions.length > 0 && !streaming && (
          <QuestionCards
            questions={result.questions}
            onSubmit={(answers) => void runRefine(answers)}
            busy={streaming}
          />
        )}

        {(streaming || result) && (
          <ResultPanel
            result={result}
            meta={meta}
            streamingText={streamingPrompt}
            streaming={streaming}
            reasoningText={streaming ? streamingReasoning : result?.reasoning || ''}
            previousPrompt={previousPrompt}
            onContinueRectify={continueAsRectify}
          />
        )}
      </div>
    </div>
  )
}

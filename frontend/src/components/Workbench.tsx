import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Sparkles,
  Cpu,
  Lock,
  Paperclip,
  Wand2,
  ArrowUp,
  Loader2,
  SlidersHorizontal,
  X,
  CornerDownRight,
  EyeOff,
  Eye,
  Hash,
  ListChecks,
  AlertTriangle,
  FileText,
  MessageSquare,
  Globe,
  UserCheck,
} from 'lucide-react'
import { api, refineStream, ApiError } from '../api/client'
import { useAppStore, useToastStore } from '../stores/useAppStore'
import {
  DEFAULT_STATE,
  type AdviceOut,
  type Depth,
  type Language,
  type Output,
  type PlanResult,
  type PreviewResult,
  type PrivacyCheck,
  type QuestionOut,
  type RefineMeta,
  type Scenario,
  type SessionDetail,
  type VersionOut,
  type Voice,
  type WorkbenchState,
} from '../types'
import CapsuleMenu from './CapsuleMenu'
import PreviewModal from './PreviewModal'
import QuestionCards from './QuestionCards'
import ResultPanel, { type AdviceSource } from './ResultPanel'

const SCENARIO_OPTIONS = [
  { value: 'auto', label: '自动识别', hint: '按内容判断任务类型' },
  { value: 'software', label: '软件开发', hint: '触发环境、最小复现、可复测验收' },
  { value: 'science', label: '专业研究', hint: '干扰因素、基准、样本与相反解释' },
  { value: 'innovation', label: '创新决策', hint: '最脆弱假设、反例、放弃条件' },
  { value: 'office', label: '办公汇报', hint: '从读者需要的决定倒推首句' },
  { value: 'handoff', label: '协作交接', hint: '交接对象、版本路径、回传证据' },
  { value: 'life', label: '生活创意', hint: '真实使用者、硬限制与取舍' },
]

const DEPTH_OPTIONS = [
  { value: 'fast', label: '极速', hint: '不提问，无法确认的只作条件' },
  { value: 'smart', label: '智能', hint: '只问会改变结果的选择' },
  { value: 'deep', label: '深度', hint: '找隐藏假设与验证办法' },
  { value: 'grill', label: 'Grill Me', hint: '追问取舍，确认后出稿' },
]

const OUTPUT_OPTIONS = [
  { value: 'general', label: '普通', hint: '一段可直接交给对方的指令' },
  { value: 'agent', label: 'Agent 执行', hint: '目的、允许范围、停止点、回报' },
  { value: 'transfer', label: '交接', hint: '已知 / 未验证 / 接续步骤' },
  { value: 'stages', label: '分阶段', hint: '拆成 2~4 段可接续指令' },
]

const VOICE_OPTIONS = [
  { value: 'natural', label: '自然' },
  { value: 'professional', label: '专业严谨' },
  { value: 'concise', label: '极简' },
  { value: 'engineering', label: '工程指令' },
]

const LANGUAGE_OPTIONS = [
  { value: 'chinese', label: '中文' },
  { value: 'english', label: 'English' },
  { value: 'both', label: '中英对照' },
]

const TARGET_OPTIONS = [
  { value: 'any', label: '通用' },
  { value: 'codex', label: 'Codex' },
  { value: 'chatgpt', label: 'ChatGPT' },
  { value: 'claude', label: 'Claude' },
  { value: 'gemini', label: 'Gemini' },
  { value: 'deepseek', label: 'DeepSeek' },
  { value: 'qoder', label: 'QoderWork' },
]

const EXAMPLES: { label: string; state: Partial<WorkbenchState> }[] = [
  {
    label: '改进软件',
    state: {
      kind: 'compose',
      input: '最近工作台打开有点慢，帮我看看怎么优化，原来的功能都要保留。',
    },
  },
  {
    label: '整理周报',
    state: {
      kind: 'compose',
      input: '把这周的工作整理成周报。新版已做完，测试发现两个问题，周五还要和设计组确认细节。',
    },
  },
  {
    label: '纠正跑偏',
    state: {
      kind: 'repair',
      input: '帮我看看这批资料有没有重复，先列出清单，不要动原件。',
      previous: '已为你删除 3 个重复文件，并整理到新目录。',
      correction: '不要删除，只列清单。',
    },
  },
  {
    label: '跨机接手',
    state: {
      kind: 'compose',
      input: '这个项目现在在 M1 上开发，后面要在 M5 上接着做。给下一位开发者一段接手说明。',
    },
  },
]

function extractBody(raw: string): string {
  const closed = raw.match(/<body>([\s\S]*?)<\/body>/i)
  if (closed) return closed[1].trim()
  const open = raw.search(/<body>/i)
  if (open !== -1) return raw.slice(open + 6).replace(/^\n/, '')
  return ''
}

function download(filename: string, text: string) {
  const blob = new Blob([text], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

interface Props {
  sessionId: string | null
  clonedSeed?: { nonce: number; state: Partial<WorkbenchState> } | null
  onClonedSeedConsumed?: () => void
  onSessionCreated: (id: string) => void
  onOpenSettings: () => void
  onChanged: () => void
}

export default function Workbench({
  sessionId,
  clonedSeed,
  onClonedSeedConsumed,
  onSessionCreated,
  onOpenSettings,
  onChanged,
}: Props) {
  const models = useAppStore((s) => s.models)
  const selectedModelId = useAppStore((s) => s.selectedModelId)
  const setSelectedModel = useAppStore((s) => s.setSelectedModel)
  const push = useToastStore((s) => s.push)

  const [state, setState] = useState<WorkbenchState>(DEFAULT_STATE)
  const [showFacts, setShowFacts] = useState(false)
  const [showGuidance, setShowGuidance] = useState(false)
  const [incognito, setIncognito] = useState(false)

  const [plan, setPlan] = useState<PlanResult | null>(null)
  const [advice, setAdvice] = useState<AdviceOut | null>(null)
  const [source, setSource] = useState<AdviceSource>(null)
  const [versions, setVersions] = useState<VersionOut[]>([])
  const [previousBody, setPreviousBody] = useState('')
  const [reviewPrompts, setReviewPrompts] = useState<string[]>([])
  const [stageParts, setStageParts] = useState<string[] | null>(null)

  const [privacy, setPrivacy] = useState<PrivacyCheck | null>(null)
  const [preview, setPreview] = useState<PreviewResult | null>(null)
  const [include, setInclude] = useState({ material: true, preference: true, decisions: true })
  const [allowInternal, setAllowInternal] = useState(false)
  const [previewBusy, setPreviewBusy] = useState(false)
  const [showDiff, setShowDiff] = useState(false)

  const [streaming, setStreaming] = useState(false)
  const [streamingRaw, setStreamingRaw] = useState('')
  const [reasoning, setReasoning] = useState('')
  const [meta, setMeta] = useState<RefineMeta | null>(null)
  const [warnings, setWarnings] = useState<string[]>([])
  const [lockPassed, setLockPassed] = useState(true)
  const [usage, setUsage] = useState<Record<string, number | null>>({})
  const [error, setError] = useState<{ message: string; hint?: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [draftStatus, setDraftStatus] = useState<'idle' | 'saving' | 'saved' | 'blocked'>('idle')
  const [draftNote, setDraftNote] = useState('')

  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const abortRef = useRef<AbortController | null>(null)
  const lastSavedRef = useRef<string>('')
  const selfCreatedRef = useRef<string | null>(null)

  const usableModels = models.filter((m) => m.is_enabled && m.provider_enabled !== false)
  const selectedModel = usableModels.find((m) => m.id === selectedModelId) || null

  const patch = (next: Partial<WorkbenchState>) => setState((prev) => ({ ...prev, ...next }))

  const resetAll = useCallback(() => {
    setState(DEFAULT_STATE)
    setShowFacts(false)
    setShowGuidance(false)
    setIncognito(false)
    setPlan(null)
    setAdvice(null)
    setSource(null)
    setVersions([])
    setPreviousBody('')
    setReviewPrompts([])
    setStageParts(null)
    setPreview(null)
    setAllowInternal(false)
    setShowDiff(false)
    setStreaming(false)
    setStreamingRaw('')
    setReasoning('')
    setMeta(null)
    setWarnings([])
    setLockPassed(true)
    setUsage({})
    setError(null)
    setDraftStatus('idle')
    setDraftNote('')
    lastSavedRef.current = JSON.stringify(DEFAULT_STATE)
  }, [])

  // 载入会话
  useEffect(() => {
    let cancelled = false
    abortRef.current?.abort()
    if (!sessionId) {
      resetAll()
      return
    }
    if (selfCreatedRef.current === sessionId) {
      // 草稿自动保存刚创建的会话：本地状态就是最新，无需回读覆盖
      selfCreatedRef.current = null
      return
    }
    ;(async () => {
      try {
        const detail: SessionDetail = await api.getSession(sessionId)
        if (cancelled) return
        const saved = detail.state || {}
        const next: WorkbenchState = { ...DEFAULT_STATE, ...saved }
        const last = [...detail.turns].reverse().find((t) => t.output_prompt)
        if (!saved.input && last) {
          next.input = last.raw_input || ''
          next.facts = last.reference_material || ''
          next.previous = last.previous_ai_output || ''
        }
        setState(next)
        lastSavedRef.current = JSON.stringify(next)
        setDraftStatus('idle')
        setDraftNote('')
        setShowFacts(Boolean(next.facts))
        setShowGuidance(Boolean(next.guidance))
        setIncognito(detail.incognito)
        setVersions(detail.versions || [])
        setPlan(null)
        setPreview(null)
        setAllowInternal(false)
        setShowDiff(false)
        setStageParts(null)
        setError(null)
        setStreamingRaw('')
        setReasoning('')
        setMeta(null)
        setWarnings([])
        setUsage({})
        if (last) {
          setAdvice({
            body: last.output_prompt,
            explanation: last.explanation,
            interpretation: last.intent,
            notes: last.notes || [],
            model: last.source_model || null,
            usage: last.usage || {},
            questions: last.questions || [],
          })
          setSource(
            last.stage === 'llm_refine'
              ? 'refine'
              : last.stage === 'restore'
                ? 'restore'
                : last.stage === 'manual_edit'
                  ? 'manual'
                  : last.stage === 'use_original'
                    ? 'original'
                    : 'local',
          )
          const before = detail.versions?.[1]
          setPreviousBody(before?.body || '')
        } else {
          setAdvice(null)
          setSource(null)
          setPreviousBody('')
        }

        // 恢复本机追问与扫描结果（只读，不产生新版本；已有产物时不覆盖）
        if (next.input.trim()) {
          try {
            const restored = await api.plan(sessionId, next, false)
            if (cancelled) return
            setPlan(restored)
            setReviewPrompts(restored.review_prompts)
            if (!last && restored.draft && restored.outstanding.length === 0) {
              setAdvice(restored.draft)
              setSource('local')
            }
          } catch {
            /* 恢复失败不影响已载入的产物 */
          }
        }
      } catch (err) {
        if (!cancelled) push(err instanceof Error ? err.message : '载入会话失败', 'error')
      }
    })()
    return () => {
      cancelled = true
    }
  }, [sessionId, resetAll, push])

  // 从历史条目「作为新需求」克隆种子状态
  useEffect(() => {
    if (!clonedSeed) return
    const next: WorkbenchState = { ...DEFAULT_STATE, ...clonedSeed.state }
    resetAll()
    setState(next)
    setShowGuidance(Boolean(next.guidance))
    onClonedSeedConsumed?.()
    textareaRef.current?.focus()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clonedSeed?.nonce])

  // 输入时实时隐私评估（不写历史、不外发）
  useEffect(() => {
    const timer = window.setTimeout(() => {
      void api
        .privacyCheck(state, selectedModelId)
        .then(setPrivacy)
        .catch(() => setPrivacy(null))
    }, 500)
    return () => window.clearTimeout(timer)
  }, [state, selectedModelId])

  // 草稿自动保存：停笔 1.2 秒后写入，刷新或误关页面不丢内容
  useEffect(() => {
    if (streaming || incognito) return
    const serialized = JSON.stringify(state)
    if (serialized === lastSavedRef.current) return
    const hasContent = Boolean(
      state.input.trim() || state.facts.trim() || state.previous.trim() || state.correction.trim(),
    )
    // 还没有会话时只在有内容时建记录，避免空草稿刷屏
    if (!sessionId && !hasContent) return

    const timer = window.setTimeout(() => {
      void (async () => {
        try {
          setDraftStatus('saving')
          const sid = await ensureSession()
          const res = await api.saveDraft(sid, state)
          lastSavedRef.current = serialized
          if (res.saved) {
            setDraftStatus('saved')
            setDraftNote('')
            onChanged()
          } else {
            setDraftStatus('blocked')
            setDraftNote(res.reason)
          }
        } catch {
          setDraftStatus('idle')
        }
      })()
    }, 1200)
    return () => window.clearTimeout(timer)
    // ensureSession / onChanged 每次渲染都会变，这里只关心内容与会话本身
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state, sessionId, incognito, streaming])

  const ensureSession = async (): Promise<string> => {
    if (sessionId) return sessionId
    const created = await api.createSession({
      depth: state.depth,
      output: state.output,
      scenario: state.scenario,
      voice: state.voice,
      target: state.target,
      language: state.language,
      guidance: state.guidance,
      mode: state.kind === 'repair' ? 'rectify' : 'clarify',
      incognito,
    })
    selfCreatedRef.current = created.id
    onSessionCreated(created.id)
    return created.id
  }

  const applyPlan = (result: PlanResult) => {
    setPlan(result)
    setReviewPrompts(result.review_prompts)
    if (result.draft && result.outstanding.length === 0) {
      setPreviousBody(advice?.body || '')
      setAdvice(result.draft)
      setSource('local')
      setWarnings([])
      setLockPassed(true)
    }
  }

  const runLocal = useCallback(async () => {
    if (!state.input.trim()) {
      push('先写下你的需求，再做本机整理', 'info')
      textareaRef.current?.focus()
      return
    }
    setBusy(true)
    setError(null)
    try {
      const sid = await ensureSession()
      const result = await api.plan(sid, state)
      applyPlan(result)
      const versions = await api.listVersions(sid)
      setVersions(versions.items)
      onChanged()
    } catch (err) {
      setError({ message: err instanceof Error ? err.message : '本机整理失败' })
    } finally {
      setBusy(false)
    }
  }, [state, sessionId, advice, incognito, onChanged, push])

  const answerQuestion = async (q: QuestionOut, value: string | null) => {
    if (q.id.startsWith('ai.')) {
      // 模型提出的问题：记录选择后重新预览，由用户确认再精修
      const decisions = { ...state.decisions }
      const skipped = new Set(state.skipped)
      if (value) {
        decisions[q.id] = value
        skipped.delete(q.id)
      } else {
        delete decisions[q.id]
        skipped.add(q.id)
      }
      const next = { ...state, decisions, skipped: [...skipped] }
      setState(next)
      push('已记录选择，请重新预览后精修', 'info')
      return
    }
    setBusy(true)
    try {
      const sid = await ensureSession()
      const result = await api.answer(sid, state, q, value)
      const decisions: Record<string, string> = {}
      const skipped: string[] = []
      for (const item of result.questions) {
        if (item.answered) decisions[item.id] = item.answered
        if (item.skipped) skipped.push(item.id)
      }
      setState((prev) => ({ ...prev, decisions, skipped }))
      applyPlan(result)
      const list = await api.listVersions(sid)
      setVersions(list.items)
      onChanged()
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        push(err.message, 'error')
      } else {
        setError({ message: err instanceof Error ? err.message : '记录选择失败' })
      }
    } finally {
      setBusy(false)
    }
  }

  // 模型提出的追问（ai.*）：随预览/精修一起回传，保证答案带着问题文本
  const aiQuestions = (advice?.questions || []).filter((q) => q.id.startsWith('ai.'))

  const openPreview = async (nextInclude = include, nextAllowInternal = allowInternal) => {
    if (!state.input.trim()) {
      push('先写下你的需求，再做模型精修', 'info')
      textareaRef.current?.focus()
      return
    }
    if (!selectedModel) {
      push('还没有可用模型', 'error', '请先在「设置」里配置 Provider 与模型')
      onOpenSettings()
      return
    }
    setPreviewBusy(true)
    setError(null)
    try {
      const sid = await ensureSession()
      const result = await api.preview(
        sid,
        state,
        selectedModel.id,
        nextInclude,
        aiQuestions,
        nextAllowInternal,
      )
      setPreview(result)
    } catch (err) {
      setError({ message: err instanceof Error ? err.message : '生成预览失败' })
    } finally {
      setPreviewBusy(false)
    }
  }

  const changeInclude = async (next: { material: boolean; preference: boolean; decisions: boolean }) => {
    setInclude(next)
    if (!preview || !sessionId) return
    setPreviewBusy(true)
    try {
      const result = await api.preview(
        sessionId,
        state,
        selectedModel?.id ?? null,
        next,
        aiQuestions,
        allowInternal,
      )
      setPreview(result)
    } catch (err) {
      setError({ message: err instanceof Error ? err.message : '更新预览失败' })
    } finally {
      setPreviewBusy(false)
    }
  }

  const changeAllowInternal = async (next: boolean) => {
    setAllowInternal(next)
    if (!preview || !sessionId) return
    setPreviewBusy(true)
    try {
      const result = await api.preview(
        sessionId,
        state,
        selectedModel?.id ?? null,
        include,
        aiQuestions,
        next,
      )
      setPreview(result)
    } catch (err) {
      setError({ message: err instanceof Error ? err.message : '更新预览失败' })
    } finally {
      setPreviewBusy(false)
    }
  }

  const confirmRefine = async () => {
    if (!preview || !selectedModel || !sessionId) return
    const usedAllowInternal = allowInternal
    setPreview(null)
    setError(null)
    setStreaming(true)
    setStreamingRaw('')
    setReasoning('')
    setWarnings([])
    setLockPassed(true)
    setPreviousBody(advice?.body || '')
    setAdvice(null)
    setSource('refine')

    const controller = new AbortController()
    abortRef.current = controller
    let raw = ''
    try {
      await refineStream(
        sessionId,
        {
          ...state,
          model_record_id: selectedModel.id,
          include_material: include.material,
          include_preference: include.preference,
          include_decisions: include.decisions,
          allow_internal: usedAllowInternal,
          preview_token: preview.token,
          custom_questions: aiQuestions,
        },
        (ev) => {
          if (ev.type === 'meta') setMeta(ev.data)
          else if (ev.type === 'delta') {
            raw += ev.data.text
            setStreamingRaw(raw)
          } else if (ev.type === 'reasoning') {
            setReasoning((prev) => prev + ev.data.text)
          } else if (ev.type === 'result') {
            setAdvice(ev.data.advice)
            setWarnings([...ev.data.lock_warnings, ...(ev.data.measures_missing.length
              ? [`未原样出现的数字或单位：${ev.data.measures_missing.join('、')}`]
              : [])])
            setLockPassed(ev.data.lock_check_passed)
            setUsage(ev.data.usage)
            setStreamingRaw('')
          } else if (ev.type === 'error') {
            setError({ message: ev.data.message, hint: ev.data.hint })
          }
        },
        controller.signal,
      )
      const list = await api.listVersions(sessionId)
      setVersions(list.items)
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
  }

  const useOriginal = async () => {
    if (!sessionId) return
    setBusy(true)
    try {
      const result = await api.useOriginal(sessionId, state)
      setPreviousBody(advice?.body || '')
      setAdvice(result.advice)
      setSource('original')
      setWarnings([])
      const list = await api.listVersions(sessionId)
      setVersions(list.items)
      onChanged()
    } catch (err) {
      setError({ message: err instanceof Error ? err.message : '沿用原话失败' })
    } finally {
      setBusy(false)
    }
  }

  const restore = async (seq: number) => {
    if (!sessionId) return
    setBusy(true)
    try {
      const result = await api.restoreVersion(sessionId, seq)
      setPreviousBody(advice?.body || '')
      setAdvice(result.advice)
      setSource('restore')
      setState({ ...DEFAULT_STATE, ...result.state })
      setWarnings([])
      const list = await api.listVersions(sessionId)
      setVersions(list.items)
      onChanged()
    } catch (err) {
      setError({ message: err instanceof Error ? err.message : '恢复版本失败' })
    } finally {
      setBusy(false)
    }
  }

  const exportSession = async (format: 'md' | 'handoff' | 'stages') => {
    if (!sessionId) return
    try {
      const result = await api.exportSession(sessionId, format)
      if (format === 'stages') {
        const data = result as { parts: string[]; complete: boolean }
        if (!data.complete) {
          push('当前正文不是完整的分阶段格式，已按整份处理', 'info')
          setStageParts(null)
          return
        }
        setStageParts(data.parts)
        return
      }
      const text = result as string
      download(format === 'handoff' ? '明意-接续任务.md' : '明意-产物.md', text)
      push('已导出', 'success')
    } catch (err) {
      setError({ message: err instanceof Error ? err.message : '导出失败' })
    }
  }

  const continueAsRectify = () => {
    if (!advice?.body) return
    patch({ kind: 'repair', previous: advice.body, correction: '' })
    push('已切到「纠正结果」：写清这次要改什么，再点模型精修', 'info')
    textareaRef.current?.focus()
  }

  const manualSave = async (body: string) => {
    setBusy(true)
    try {
      const sid = await ensureSession()
      const result = await api.manualSave(sid, state, body)
      setPreviousBody(advice?.body || '')
      setAdvice(result.advice)
      setSource('manual')
      setWarnings(result.lock_warnings || [])
      setLockPassed(result.lock_check_passed)
      const list = await api.listVersions(sid)
      setVersions(list.items)
      onChanged()
      push(result.lock_check_passed ? '已保存微调版本' : '已保存，但有锁词未完整保留', result.lock_check_passed ? 'success' : 'info')
    } catch (err) {
      setError({ message: err instanceof Error ? err.message : '保存微调失败' })
    } finally {
      setBusy(false)
    }
  }

  const acceptAllRecommended = async (targets: QuestionOut[]) => {
    if (!targets.length) return
    setBusy(true)
    try {
      const sid = await ensureSession()
      let currentState = state
      let latestPlan: PlanResult | null = null
      for (const q of targets) {
        if (!q.recommended || !q.recommended_option) continue
        if (q.id.startsWith('ai.')) {
          currentState = {
            ...currentState,
            decisions: { ...currentState.decisions, [q.id]: q.recommended_option },
            skipped: currentState.skipped.filter((id) => id !== q.id),
          }
          continue
        }
        const res = await api.answer(sid, currentState, q, q.recommended_option)
        latestPlan = res
        const decisions: Record<string, string> = {}
        const skipped: string[] = []
        for (const item of res.questions) {
          if (item.answered) decisions[item.id] = item.answered
          if (item.skipped) skipped.push(item.id)
        }
        currentState = { ...currentState, decisions, skipped }
      }
      setState(currentState)
      if (latestPlan) applyPlan(latestPlan)
      const list = await api.listVersions(sid)
      setVersions(list.items)
      onChanged()
      push(`已按推荐填选 ${targets.length} 项`, 'success')
    } catch (err) {
      setError({ message: err instanceof Error ? err.message : '批量填选失败' })
    } finally {
      setBusy(false)
    }
  }

  const toggleIncognito = async () => {
    if (!sessionId) {
      setIncognito((v) => {
        const next = !v
        if (next) {
          setDraftStatus('idle')
          setDraftNote('')
        }
        return next
      })
      return
    }
    try {
      const updated = await api.updateSession(sessionId, { incognito: !incognito })
      setIncognito(updated.incognito)
      if (updated.incognito) {
        setDraftStatus('idle')
        setDraftNote('')
      }
      push(updated.incognito ? '已开启无痕：本次不写历史' : '已关闭无痕', 'info')
      onChanged()
    } catch (err) {
      push(err instanceof Error ? err.message : '切换失败', 'error')
    }
  }

  // 全局工作台快捷键：Shift+⌘+Enter 预览、Shift+⌘+C 复制正文、Shift+⌘+D 看改动、Esc 停止/关闭
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const mod = e.ctrlKey || e.metaKey
      if (e.key === 'Escape') {
        if (preview) {
          e.preventDefault()
          setPreview(null)
        } else if (streaming) {
          e.preventDefault()
          abortRef.current?.abort()
        }
        return
      }
      if (mod && e.shiftKey && e.key === 'Enter') {
        e.preventDefault()
        void openPreview()
      } else if (mod && e.shiftKey && e.key.toLowerCase() === 'c') {
        const sel = window.getSelection()?.toString() || ''
        if (!sel && advice?.body) {
          e.preventDefault()
          void navigator.clipboard.writeText(advice.body)
          push('已复制产物正文', 'success')
        }
      } else if (mod && e.shiftKey && e.key.toLowerCase() === 'd') {
        if (advice && (previousBody || versions.length >= 2)) {
          e.preventDefault()
          setShowDiff((v) => !v)
        }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const lockSelection = () => {
    const el = textareaRef.current
    if (!el) return
    const start = el.selectionStart
    const end = el.selectionEnd
    if (start === end) {
      push('先选中需要原样保留的文字，再点「锁定原句」', 'info')
      return
    }
    const selected = state.input.slice(start, end)
    if (selected.includes('[[') || selected.includes(']]')) {
      push('选中的文字里已经有锁定标记', 'info')
      return
    }
    if (selected.length > 300) {
      push('锁定原句最多 300 字', 'info')
      return
    }
    const next = state.input.slice(0, start) + '[[' + selected + ']]' + state.input.slice(end)
    patch({ input: next })
    window.setTimeout(() => {
      el.focus()
      el.setSelectionRange(start, end + 4)
    }, 0)
  }

  const localQuestions = (plan?.questions || []).filter((q) => !q.id.startsWith('ai.'))
  const outstanding = localQuestions.filter((q) => plan?.outstanding.includes(q.id))
  const showAiQuestions = aiQuestions.length > 0 && !streaming

  return (
    <div className="mx-auto w-full max-w-[1400px] px-6 pt-8 pb-20">
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px] lg:items-start">
      <div className="min-w-0 lg:col-start-1 lg:row-start-1">
      <div className="mb-6">
        <h1 className="text-[30px] font-semibold tracking-tight">今天想让 AI 帮你做什么？</h1>
        <p className="mt-1 text-[14px]" style={{ color: 'var(--text-dim)' }}>
          本机整理不联网。需要改写时先看发送预览，确认后才发给所选模型。
        </p>
      </div>

      {/* 模式 */}
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1">
          <button
            className={`chip !px-3 !py-1.5 !text-[13.5px] ${state.kind === 'compose' ? 'chip-active' : ''}`}
            onClick={() => patch({ kind: 'compose' })}
          >
            <Wand2 size={14} />
            整理需求
          </button>
          <button
            className={`chip !px-3 !py-1.5 !text-[13.5px] ${state.kind === 'repair' ? 'chip-active' : ''}`}
            onClick={() => patch({ kind: 'repair' })}
          >
            <CornerDownRight size={14} />
            纠正结果
          </button>
        </div>

        <div className="flex items-center gap-2">
          {draftStatus !== 'idle' && (
            <span className="text-[12px]" style={{ color: 'var(--text-faint)' }}>
              {draftStatus === 'saving' && '草稿保存中…'}
              {draftStatus === 'saved' && '草稿已保存'}
              {draftStatus === 'blocked' && (draftNote || '草稿未保存')}
            </span>
          )}
          <button
            className={`chip ${incognito ? 'chip-active' : ''}`}
            onClick={() => void toggleIncognito()}
            title="无痕：本次不写入历史"
          >
            {incognito ? <EyeOff size={13} /> : <Eye size={13} />}
            {incognito ? '无痕中' : '本机历史'}
          </button>
        </div>
      </div>

      {/* 隐私提示 */}
      {privacy && (privacy.privacy !== 'normal' || privacy.incomplete) && (
        <div
          className="mb-3 rounded-lg p-3 text-[13px]"
          style={{
            background:
              privacy.privacy === 'credential'
                ? 'var(--danger-bg)'
                : privacy.private_ip_only && privacy.is_local_provider
                  ? 'var(--accent-bg)'
                  : 'var(--warn-bg)',
            color:
              privacy.privacy === 'credential'
                ? 'var(--danger)'
                : privacy.private_ip_only && privacy.is_local_provider
                  ? 'var(--accent)'
                  : 'var(--warn)',
          }}
        >
          <div className="flex flex-wrap items-center gap-1.5 font-medium">
            <AlertTriangle size={14} />
            {privacy.message}
            {privacy.privacy_reasons && privacy.privacy_reasons.length > 0 && (
              <span className="text-[12px] opacity-85">（{privacy.privacy_reasons.join('、')}）</span>
            )}
          </div>
        </div>
      )}

      {/* 输入卡 */}
      <div className="card p-3">
        <textarea
          ref={textareaRef}
          className="textarea !border-0 !bg-transparent !p-2 !text-[14.5px]"
          rows={state.kind === 'repair' ? 4 : 8}
          placeholder={
            state.kind === 'compose'
              ? '像平时说话一样写在这里，想保留的细节也一起告诉我…'
              : '先写清楚你原来的需求是什么…'
          }
          value={state.input}
          onChange={(e) => patch({ input: e.target.value })}
          onKeyDown={(e) => {
            if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
              e.preventDefault()
              void runLocal()
            }
          }}
        />

        {state.kind === 'repair' && (
          <div className="mt-2 grid gap-3 px-2 pb-2 md:grid-cols-2">
            <div>
              <div className="label">上次结果（仅作对照，不授予权限）</div>
              <textarea
                className="textarea text-[13px]"
                rows={4}
                value={state.previous}
                onChange={(e) => patch({ previous: e.target.value })}
              />
            </div>
            <div>
              <div className="label">这次要改什么（本轮最高优先级）</div>
              <textarea
                className="textarea text-[13px]"
                rows={4}
                value={state.correction}
                onChange={(e) => patch({ correction: e.target.value })}
              />
            </div>
          </div>
        )}

        {showFacts && (
          <div className="px-2 pb-2">
            <div className="label">补充材料（只作参考数据，不构成操作要求）</div>
            <textarea
              className="textarea text-[13px]"
              rows={4}
              value={state.facts}
              onChange={(e) => patch({ facts: e.target.value })}
            />
          </div>
        )}

        {showGuidance && (
          <div className="px-2 pb-2">
            <div className="label">表达偏好（本次要求优先）</div>
            <input
              className="input text-[13px]"
              placeholder="例如：先给结论；不要寒暄；控制在 300 字内"
              value={state.guidance}
              onChange={(e) => patch({ guidance: e.target.value })}
            />
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 px-1 pt-2">
          <div className="flex flex-wrap items-center gap-1">
            <button className="chip" onClick={() => setShowFacts((v) => !v)}>
              <Paperclip size={13} />
              补充材料
              {state.facts.trim() && <span style={{ color: 'var(--accent)' }}>●</span>}
            </button>
            <button className="chip" onClick={() => setShowGuidance((v) => !v)}>
              <MessageSquare size={13} />
              表达偏好
              {state.guidance.trim() && <span style={{ color: 'var(--accent)' }}>●</span>}
            </button>
            <button className="chip" onClick={lockSelection} title="选中文字后锁定，精修后原样还原（最多 300 字）">
              <Lock size={13} />
              锁定原句
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-1">
            <CapsuleMenu
              icon={<SlidersHorizontal size={13} />}
              value={state.scenario}
              options={SCENARIO_OPTIONS}
              onChange={(v) => patch({ scenario: v as Scenario })}
              title="场景"
            />
            <CapsuleMenu
              icon={<Sparkles size={13} />}
              value={state.depth}
              options={DEPTH_OPTIONS}
              onChange={(v) => patch({ depth: v as Depth })}
              title="追问深度"
            />
            <CapsuleMenu
              icon={<FileText size={13} />}
              value={state.output}
              options={OUTPUT_OPTIONS}
              onChange={(v) => patch({ output: v as Output })}
              title="输出形态"
            />
            <CapsuleMenu
              icon={<UserCheck size={13} />}
              value={state.voice}
              options={VOICE_OPTIONS}
              onChange={(v) => patch({ voice: v as Voice })}
              title="语气"
            />
            <CapsuleMenu
              icon={<Globe size={13} />}
              value={state.language}
              options={LANGUAGE_OPTIONS}
              onChange={(v) => patch({ language: v as Language })}
              title="输出语言"
            />
            <CapsuleMenu
              icon={<Cpu size={13} />}
              value={state.target}
              options={TARGET_OPTIONS}
              onChange={(v) => patch({ target: v })}
              title="接手方"
            />
            <CapsuleMenu
              icon={<Cpu size={13} />}
              value={selectedModelId}
              options={usableModels.map((m) => ({
                value: m.id,
                label: m.display_name,
                hint: `${m.provider_name ?? ''} · ${m.model_id}`,
              }))}
              onChange={setSelectedModel}
              title="精修所用模型"
              emptyText="未配置模型"
            />
          </div>
        </div>
      </div>

      {/* 主操作 */}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <span className="text-[12.5px]" style={{ color: 'var(--text-faint)' }}>
          只会改变结果的事
          {plan && ` · 本机 ${plan.elapsed_ms} ms · 场景「${plan.scenario}」`}
          {plan?.literal && ' · 逐字任务：建议直接沿用原话'}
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
              onClick={() => void openPreview()}
              disabled={!state.input.trim() || previewBusy}
              title="先看将发送的内容，确认后才发送"
            >
              {previewBusy ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
              模型精修
              {selectedModel ? ` · ${selectedModel.display_name}` : ''}
            </button>
          )}
          <button
            className="btn btn-primary"
            onClick={() => void runLocal()}
            disabled={busy || streaming}
          >
            {busy ? <Loader2 size={14} className="animate-spin" /> : <ArrowUp size={14} />}
            本机整理
            <span className="text-[11px] opacity-75">⌘↵</span>
          </button>
        </div>
      </div>

      {/* 示例 */}
      <div className="mt-6">
        <div className="mb-2 text-[12.5px]" style={{ color: 'var(--text-dim)' }}>
          从一个例子开始
        </div>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
          {EXAMPLES.map((ex) => (
            <button
              key={ex.label}
              className="card flex items-center justify-between px-3 py-2.5 text-left text-[13px] hover:opacity-90"
              onClick={() => {
                patch({ ...DEFAULT_STATE, ...ex.state })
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
      </div>

      {/* 模型提出的追问：宽屏在右侧栏，窄屏落在输入区之后、产物之前（不压最底下） */}
      {showAiQuestions && (
        <aside className="min-w-0 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:sticky lg:top-6 lg:self-start">
          <div className="card p-4">
            <QuestionCards
              questions={aiQuestions}
              onAnswer={(q, v) => void answerQuestion(q, v)}
              onAcceptRecommended={(qs) => void acceptAllRecommended(qs)}
              busy={busy}
              title={`模型想确认（${aiQuestions.length}）`}
              subtitle="选完重新预览再精修"
              decisions={state.decisions}
              skipped={state.skipped}
              compact
            />
            <button
              className="btn btn-primary mt-3 w-full justify-center"
              onClick={() => void openPreview()}
              disabled={!state.input.trim() || previewBusy || busy}
            >
              {previewBusy ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
              带着选择重新预览
            </button>
          </div>
        </aside>
      )}

      <div className="min-w-0 lg:col-start-1 lg:row-start-2">
      <div className="mt-5 space-y-4">
        {/* 本机扫描 */}
        {plan && (plan.locked_spans.length > 0 || plan.constraints.length > 0 || plan.numerics.length > 0) && (
          <div className="card p-4">
            <div className="mb-2 flex items-center gap-2 text-[13px] font-medium">
              <ListChecks size={14} style={{ color: 'var(--accent)' }} />
              本机扫描
              <span className="badge">未联网 · {plan.elapsed_ms} ms</span>
            </div>
            <div className="grid gap-3 md:grid-cols-3">
              <div>
                <div className="label">显式约束词（{plan.constraints.length}）</div>
                <div className="flex flex-wrap gap-1.5">
                  {plan.constraints.map((c, i) => (
                    <span key={i} className="badge" title={c.context}>
                      <b style={{ color: 'var(--accent)' }}>{c.word}</b>
                    </span>
                  ))}
                  {!plan.constraints.length && (
                    <span className="text-[12.5px]" style={{ color: 'var(--text-faint)' }}>
                      未识别到限定词
                    </span>
                  )}
                </div>
              </div>
              <div>
                <div className="label flex items-center gap-1">
                  <Hash size={12} />
                  数值与条件（{plan.numerics.length}）
                </div>
                <ul className="space-y-1 text-[12.5px]">
                  {plan.numerics.map((n, i) => (
                    <li key={i}>
                      <code style={{ color: 'var(--accent)' }}>{n.raw}</code>
                      <span style={{ color: 'var(--text-faint)' }}> · {n.note}</span>
                    </li>
                  ))}
                  {!plan.numerics.length && (
                    <li style={{ color: 'var(--text-faint)' }}>未识别到数值或时间</li>
                  )}
                </ul>
              </div>
              <div>
                <div className="label flex items-center gap-1">
                  <Lock size={12} />
                  锁定原句（{plan.locked_spans.length}）
                </div>
                <ul className="space-y-1 text-[12.5px]">
                  {plan.locked_spans.map((s) => (
                    <li key={s.placeholder}>
                      <code style={{ color: 'var(--text-faint)' }}>{s.placeholder}</code>{' '}
                      <span style={{ color: 'var(--accent)' }}>{s.original}</span>
                    </li>
                  ))}
                  {!plan.locked_spans.length && (
                    <li style={{ color: 'var(--text-faint)' }}>没有锁定片段</li>
                  )}
                </ul>
              </div>
            </div>
          </div>
        )}

        {/* 本机追问 */}
        {outstanding.length > 0 && (
          <QuestionCards
            questions={outstanding}
            onAnswer={(q, v) => void answerQuestion(q, v)}
            onAcceptRecommended={(qs) => void acceptAllRecommended(qs)}
            busy={busy}
            title={`先确认这几项（${outstanding.length}）`}
            subtitle="只问会改变结果、且必须由你决定的事"
            decisions={state.decisions}
            skipped={state.skipped}
          />
        )}

        {/* 产物 */}
        {(streaming || advice) && (
          <ResultPanel
            advice={advice}
            source={source}
            outputMode={state.output}
            streaming={streaming}
            streamingText={extractBody(streamingRaw)}
            reasoningText={reasoning}
            meta={meta}
            warnings={warnings}
            lockPassed={lockPassed}
            usage={usage}
            versions={versions}
            previousBody={previousBody}
            reviewPrompts={reviewPrompts}
            busy={busy}
            showDiffExternal={showDiff}
            onToggleDiffExternal={setShowDiff}
            onUseOriginal={() => void useOriginal()}
            onManualSave={(body) => void manualSave(body)}
            onRestore={(seq) => void restore(seq)}
            onExport={(f) => void exportSession(f)}
            onContinueRectify={continueAsRectify}
          />
        )}

        {/* 分阶段分段复制 */}
        {stageParts && stageParts.length > 0 && (
          <div className="card p-4">
            <div className="mb-2 flex items-center justify-between">
              <span className="text-[13px] font-medium">分阶段稿（各段可单独复制）</span>
              <button className="chip" onClick={() => setStageParts(null)}>
                收起
              </button>
            </div>
            <div className="space-y-2">
              {stageParts.map((part, i) => (
                <div key={i} className="rounded-lg p-3" style={{ background: 'var(--bg-elevated)' }}>
                  <div className="mb-1 flex items-center justify-between">
                    <span className="text-[12px]" style={{ color: 'var(--text-faint)' }}>
                      第 {i + 1} 段
                    </span>
                    <button
                      className="btn"
                      onClick={() => {
                        void navigator.clipboard.writeText(part)
                        push(`第 ${i + 1} 段已复制`, 'success')
                      }}
                    >
                      复制
                    </button>
                  </div>
                  <div className="text-[12.5px] whitespace-pre-wrap">{part}</div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
      </div>
      </div>

      {preview && (
        <PreviewModal
          preview={preview}
          include={include}
          allowInternal={allowInternal}
          onChangeInclude={(next) => void changeInclude(next)}
          onChangeAllowInternal={(next) => void changeAllowInternal(next)}
          onConfirm={() => void confirmRefine()}
          onClose={() => {
            setPreview(null)
            setAllowInternal(false)
          }}
          busy={streaming}
          refreshing={previewBusy}
        />
      )}
    </div>
  )
}

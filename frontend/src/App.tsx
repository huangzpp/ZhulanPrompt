import { useEffect, useState } from 'react'
import { PanelLeft, Star, Sun, Moon, HelpCircle, History, Lock } from 'lucide-react'
import { api, getPassword, setPassword } from './api/client'
import { useAppStore, useToastStore } from './stores/useAppStore'
import Sidebar from './components/Sidebar'
import Workbench from './components/Workbench'
import SettingsModal from './components/SettingsModal'
import ProfileModal from './components/ProfileModal'
import SessionDetailModal from './components/SessionDetailModal'

function Toasts() {
  const toasts = useToastStore((s) => s.toasts)
  const dismiss = useToastStore((s) => s.dismiss)
  if (!toasts.length) return null
  return (
    <div className="fixed right-5 bottom-5 z-[60] flex w-[340px] flex-col gap-2">
      {toasts.map((t) => (
        <div
          key={t.id}
          className="cursor-pointer rounded-xl px-3.5 py-2.5 text-[13px] shadow-lg"
          style={{
            background: 'var(--bg-card)',
            border: '1px solid var(--border-strong)',
            color: t.kind === 'error' ? 'var(--danger)' : t.kind === 'success' ? 'var(--accent)' : 'var(--text)',
          }}
          onClick={() => dismiss(t.id)}
        >
          <div>{t.message}</div>
          {t.hint && (
            <div className="mt-0.5 text-[12px]" style={{ color: 'var(--text-faint)' }}>
              {t.hint}
            </div>
          )}
        </div>
      ))}
    </div>
  )
}

function PasswordGate({ onOk }: { onOk: () => void }) {
  const [value, setValue] = useState('')
  const [err, setErr] = useState('')
  const submit = async () => {
    setPassword(value)
    try {
      const r = await api.authStatus()
      if (r.authenticated) onOk()
      else setErr('口令不正确')
    } catch {
      setErr('无法连接服务')
    }
  }
  return (
    <div className="flex h-full items-center justify-center">
      <div className="card w-[340px] p-5">
        <div className="mb-3 flex items-center gap-2 text-[15px] font-medium">
          <Lock size={16} style={{ color: 'var(--accent)' }} />
          明意 · 需要访问口令
        </div>
        <input
          className="input"
          type="password"
          autoFocus
          placeholder="输入内网访问口令"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && void submit()}
        />
        {err && (
          <div className="mt-2 text-[12.5px]" style={{ color: 'var(--danger)' }}>
            {err}
          </div>
        )}
        <button className="btn btn-primary mt-3 w-full justify-center" onClick={() => void submit()}>
          进入
        </button>
      </div>
    </div>
  )
}

function sessionIdFromHash(): string | null {
  const m = window.location.hash.match(/^#\/s\/([\w-]+)$/)
  return m ? m[1] : null
}

export default function App() {
  const boot = useAppStore((s) => s.boot)
  const refreshSessions = useAppStore((s) => s.refreshSessions)
  const sessions = useAppStore((s) => s.sessions)
  const theme = useAppStore((s) => s.theme)
  const toggleTheme = useAppStore((s) => s.toggleTheme)
  const push = useToastStore((s) => s.push)

  const [auth, setAuth] = useState<'checking' | 'need' | 'ok'>('checking')
  const [sessionId, setSessionId] = useState<string | null>(() => sessionIdFromHash())
  const [showSettings, setShowSettings] = useState(false)
  const [showProfile, setShowProfile] = useState(false)
  const [showHelp, setShowHelp] = useState(false)
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [inspectId, setInspectId] = useState<string | null>(null)
  const [clonedSeed, setClonedSeed] = useState<{ nonce: number; state: Partial<import('./types').WorkbenchState> } | null>(null)

  // 会话与地址栏同步：刷新页面不丢当前会话
  useEffect(() => {
    const next = sessionId ? `#/s/${sessionId}` : ''
    if (window.location.hash !== next) {
      window.history.replaceState(null, '', next || window.location.pathname + window.location.search)
    }
  }, [sessionId])

  useEffect(() => {
    ;(async () => {
      try {
        const r = await api.authStatus()
        if (!r.password_required || r.authenticated || getPassword()) setAuth('ok')
        else setAuth('need')
      } catch {
        setAuth('ok')
      }
    })()
  }, [])

  useEffect(() => {
    if (auth === 'ok') void boot()
  }, [auth, boot])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'n') {
        e.preventDefault()
        setSessionId(null)
      } else if ((e.ctrlKey || e.metaKey) && e.key === ',') {
        e.preventDefault()
        setShowSettings(true)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const current = sessions.find((s) => s.id === sessionId) || null

  const toggleStar = async () => {
    if (!current) return
    await api.updateSession(current.id, { is_starred: !current.is_starred })
    await refreshSessions()
  }

  const cloneSession = async (id: string) => {
    try {
      const detail = await api.getSession(id)
      const saved = detail.state || {}
      const last = [...detail.turns].reverse().find((t) => t.raw_input)
      const input = (saved.input || last?.raw_input || '').trim()
      setSessionId(null)
      setClonedSeed({
        nonce: Date.now(),
        state: {
          input,
          kind: 'compose',
          depth: saved.depth ?? detail.depth,
          output: saved.output ?? detail.output,
          scenario: saved.scenario ?? detail.scenario,
          voice: saved.voice ?? detail.voice,
          target: saved.target ?? detail.target,
          language: saved.language ?? detail.language,
          guidance: saved.guidance ?? detail.guidance,
          facts: '',
          previous: '',
          correction: '',
          decisions: {},
          skipped: [],
        },
      })
      push('已作为新需求打开：保留原话与设置，清空了问答和材料', 'info')
    } catch (err) {
      push(err instanceof Error ? err.message : '读取会话失败', 'error')
    }
  }

  const deleteSession = async (id: string) => {
    if (!window.confirm('删除这条记录及其全部轮次？')) return
    await api.deleteSession(id)
    if (sessionId === id) setSessionId(null)
    if (inspectId === id) setInspectId(null)
    await refreshSessions()
    push('已删除', 'info')
  }

  if (auth === 'checking') {
    return <div className="flex h-full items-center justify-center text-[13px]" style={{ color: 'var(--text-faint)' }}>加载中…</div>
  }
  if (auth === 'need') {
    return <PasswordGate onOk={() => setAuth('ok')} />
  }

  return (
    <div className="flex h-full">
      {sidebarOpen && (
        <Sidebar
          currentId={sessionId}
          onSelect={(id) => setSessionId(id)}
          onInspect={(id) => setInspectId(id)}
          onClone={(id) => void cloneSession(id)}
          onNew={() => setSessionId(null)}
          onOpenSettings={() => setShowSettings(true)}
          onOpenProfile={() => setShowProfile(true)}
          onDelete={(id) => void deleteSession(id)}
        />
      )}

      <main className="flex h-full min-w-0 flex-1 flex-col">
        {/* 顶栏 */}
        <header
          className="flex shrink-0 items-center justify-between border-b px-5 py-3"
          style={{ borderColor: 'var(--border)' }}
        >
          <div className="flex items-center gap-2 text-[14px]">
            <button className="chip !px-1.5" onClick={() => setSidebarOpen((v) => !v)} title="折叠/展开侧栏">
              <PanelLeft size={16} />
            </button>
            <span className="font-medium">工作台</span>
          </div>

          <div className="flex items-center gap-1">
            <button
              className={`chip ${current?.is_starred ? 'chip-active' : ''}`}
              onClick={() => void toggleStar()}
              disabled={!current}
              title="收藏当前会话"
            >
              <Star size={15} />
            </button>
            <span className="chip !cursor-default" title="历史全部保存在本机 SQLite">
              <History size={15} />
              本机历史
            </span>
            <button className="chip" onClick={toggleTheme} title="切换深色 / 浅色">
              {theme === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
            </button>
            <button className="chip" onClick={() => setShowHelp((v) => !v)} title="快捷键与说明">
              <HelpCircle size={15} />
            </button>
          </div>
        </header>

        {showHelp && (
          <div className="mx-5 mt-3 rounded-lg p-3 text-[12.5px]" style={{ background: 'var(--bg-elevated)' }}>
            <div className="mb-1 font-medium">快捷键与工作方式</div>
            <ul className="space-y-0.5" style={{ color: 'var(--text-dim)' }}>
              <li>· Ctrl/⌘ + Enter：本机整理（不联网）</li>
              <li>· Ctrl/⌘ + Shift + Enter：打开发送预览</li>
              <li>· Ctrl/⌘ + Shift + C：复制当前产物正文</li>
              <li>· Ctrl/⌘ + Shift + D：切换「看改动」对比</li>
              <li>· Esc：关闭预览弹窗或停止流式生成</li>
              <li>· Ctrl/⌘ + N：新建需求</li>
              <li>· Ctrl/⌘ + ,：打开模型与 API 设置</li>
              <li>· 选中文字后点「锁定原句」，精修后会按字节级原样还原</li>
              <li>· 「模型精修」只在点击后才把内容发给所选模型</li>
            </ul>
          </div>
        )}

        <div className="min-h-0 flex-1 overflow-y-auto">
          <Workbench
            sessionId={sessionId}
            clonedSeed={clonedSeed}
            onClonedSeedConsumed={() => setClonedSeed(null)}
            onSessionCreated={(id) => {
              setSessionId(id)
              void refreshSessions()
            }}
            onOpenSettings={() => setShowSettings(true)}
            onChanged={() => void refreshSessions()}
          />
        </div>
      </main>

      {showSettings && <SettingsModal onClose={() => setShowSettings(false)} />}
      {showProfile && <ProfileModal onClose={() => setShowProfile(false)} />}
      {inspectId && (
        <SessionDetailModal
          sessionId={inspectId}
          onClose={() => setInspectId(null)}
          onOpenInWorkbench={(id) => {
            setInspectId(null)
            setSessionId(id)
          }}
          onDelete={(id) => void deleteSession(id)}
        />
      )}
      <Toasts />
    </div>
  )
}

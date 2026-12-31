import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { ChevronDown, Check, Search } from 'lucide-react'

export interface CapsuleOption {
  value: string
  label: string
  hint?: string
}

interface Props {
  icon?: ReactNode
  value: string
  options: CapsuleOption[]
  onChange: (value: string) => void
  title?: string
  emptyText?: string
}

const SEARCH_THRESHOLD = 6
const MAX_HEIGHT = 360
const MIN_HEIGHT = 160
const PANEL_WIDTH = 300

export default function CapsuleMenu({ icon, value, options, onChange, title, emptyText }: Props) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [placement, setPlacement] = useState<'up' | 'down'>('up')
  const [align, setAlign] = useState<'left' | 'right'>('left')
  const [maxHeight, setMaxHeight] = useState(MAX_HEIGHT)
  const ref = useRef<HTMLDivElement>(null)
  const btnRef = useRef<HTMLButtonElement>(null)
  const searchRef = useRef<HTMLInputElement>(null)

  const searchable = options.length > SEARCH_THRESHOLD

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return options
    return options.filter(
      (o) => o.label.toLowerCase().includes(q) || (o.hint || '').toLowerCase().includes(q),
    )
  }, [options, query])

  // 打开时按剩余空间决定展开方向与限高，避免长列表顶出屏幕
  useEffect(() => {
    if (!open) {
      setQuery('')
      return
    }
    const el = btnRef.current
    if (el) {
      const rect = el.getBoundingClientRect()
      const spaceAbove = rect.top - 12
      const spaceBelow = window.innerHeight - rect.bottom - 12
      const wanted = Math.min(MAX_HEIGHT, 64 + options.length * 46)
      if (spaceAbove < wanted && spaceBelow > spaceAbove) {
        setPlacement('down')
        setMaxHeight(Math.max(MIN_HEIGHT, Math.min(MAX_HEIGHT, spaceBelow)))
      } else {
        setPlacement('up')
        setMaxHeight(Math.max(MIN_HEIGHT, Math.min(MAX_HEIGHT, spaceAbove)))
      }
      // 面板固定 300px 宽：靠右的胶囊要右对齐，否则会溢出屏幕右侧
      const panelWidth = Math.min(PANEL_WIDTH, window.innerWidth * 0.88)
      setAlign(rect.left + panelWidth > window.innerWidth - 12 ? 'right' : 'left')
    }
    if (searchable) {
      const id = window.setTimeout(() => searchRef.current?.focus(), 0)
      return () => window.clearTimeout(id)
    }
  }, [open, options.length, searchable])

  useEffect(() => {
    if (!open) return
    const onDocClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onDocClick)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDocClick)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  const current = options.find((o) => o.value === value)

  const pick = (v: string) => {
    onChange(v)
    setOpen(false)
  }

  return (
    <div className="relative" ref={ref}>
      <button
        ref={btnRef}
        className={`chip ${open ? 'chip-active' : ''}`}
        onClick={() => setOpen((v) => !v)}
        title={title}
      >
        {icon}
        <span className="max-w-[180px] truncate">{current?.label ?? emptyText ?? '未选择'}</span>
        <ChevronDown size={12} className="opacity-70" />
      </button>

      {open && (
        <div
          className={`absolute z-30 flex w-[300px] max-w-[88vw] flex-col rounded-xl p-1 shadow-lg ${
            placement === 'up' ? 'bottom-full mb-2' : 'top-full mt-2'
          } ${align === 'right' ? 'right-0' : 'left-0'}`}
          style={{
            maxHeight,
            background: 'var(--bg-card)',
            border: '1px solid var(--border-strong)',
          }}
        >
          {searchable && (
            <div className="shrink-0 p-1">
              <div className="relative">
                <Search
                  size={13}
                  className="pointer-events-none absolute top-1/2 left-2.5 -translate-y-1/2"
                  style={{ color: 'var(--text-faint)' }}
                />
                <input
                  ref={searchRef}
                  className="input !py-1.5 pl-7 text-[12.5px]"
                  placeholder={`搜索 ${options.length} 项…`}
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && filtered.length > 0) {
                      e.preventDefault()
                      pick(filtered[0].value)
                    }
                  }}
                />
              </div>
            </div>
          )}

          <div className="min-h-0 flex-1 overflow-y-auto">
            {filtered.length === 0 ? (
              <div className="px-3 py-2 text-[12.5px]" style={{ color: 'var(--text-faint)' }}>
                {options.length === 0 ? (emptyText ?? '没有可选项') : '没有匹配项'}
              </div>
            ) : (
              filtered.map((opt) => {
                const active = opt.value === value
                return (
                  <button
                    key={opt.value}
                    className="flex w-full items-start gap-2 rounded-lg px-2.5 py-1.5 text-left hover:opacity-90"
                    style={{ background: active ? 'var(--bg-elevated)' : 'transparent' }}
                    onClick={() => pick(opt.value)}
                  >
                    <span className="mt-0.5 w-3 shrink-0">
                      {active && <Check size={13} style={{ color: 'var(--accent)' }} />}
                    </span>
                    <span className="min-w-0">
                      <span className="block truncate text-[13px]">{opt.label}</span>
                      {opt.hint && (
                        <span
                          className="block truncate text-[11.5px]"
                          style={{ color: 'var(--text-faint)' }}
                        >
                          {opt.hint}
                        </span>
                      )}
                    </span>
                  </button>
                )
              })
            )}
          </div>
        </div>
      )}
    </div>
  )
}

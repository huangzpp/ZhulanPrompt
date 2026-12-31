import { Plus, Search, Settings, Star, ExternalLink, Trash2, Eye, CopyPlus } from 'lucide-react'
import { useAppStore } from '../stores/useAppStore'
import type { Session } from '../types'
import { formatWhen } from '../utils'

interface Props {
  currentId: string | null
  onSelect: (id: string) => void
  onInspect: (id: string) => void
  onClone: (id: string) => void
  onNew: () => void
  onOpenSettings: () => void
  onOpenProfile: () => void
  onDelete: (id: string) => void
}

export default function Sidebar({
  currentId,
  onSelect,
  onInspect,
  onClone,
  onNew,
  onOpenSettings,
  onOpenProfile,
  onDelete,
}: Props) {
  const sessions = useAppStore((s) => s.sessions)
  const searchQuery = useAppStore((s) => s.searchQuery)
  const setSearchQuery = useAppStore((s) => s.setSearchQuery)
  const onlyStarred = useAppStore((s) => s.onlyStarred)
  const setOnlyStarred = useAppStore((s) => s.setOnlyStarred)

  return (
    <aside
      className="flex h-full w-[264px] shrink-0 flex-col border-r"
      style={{ background: 'var(--bg-sidebar)', borderColor: 'var(--border)' }}
    >
      {/* Logo */}
      <div className="flex items-center gap-3 px-4 pt-5 pb-4">
        <div
          className="flex h-10 w-10 items-center justify-center rounded-xl"
          style={{ background: 'var(--accent-bg)', color: 'var(--accent)' }}
        >
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
            <rect x="3" y="4" width="18" height="14" rx="3" />
            <path d="M8 21h8" />
            <path d="M8 9h6M8 13h4" strokeLinecap="round" />
          </svg>
        </div>
        <div>
          <div className="text-[17px] font-semibold leading-tight">明意</div>
          <div className="text-[10px] tracking-[0.22em]" style={{ color: 'var(--text-faint)' }}>
            CLARIFY
          </div>
        </div>
      </div>

      {/* 新建 */}
      <div className="px-3">
        <button
          className="btn btn-primary w-full justify-between py-2.5"
          onClick={onNew}
          title="新建需求（Ctrl/⌘ + N）"
        >
          <span className="flex items-center gap-2">
            <Plus size={16} />
            新建需求
          </span>
          <span className="text-[11px] opacity-70">⌘N</span>
        </button>
      </div>

      {/* 搜索 */}
      <div className="px-3 pt-3">
        <div className="relative">
          <Search
            size={14}
            className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2"
            style={{ color: 'var(--text-faint)' }}
          />
          <input
            className="input pl-8 text-[13px]"
            placeholder="搜索本机记录"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
          />
        </div>
      </div>

      {/* 列表头 */}
      <div className="flex items-center justify-between px-4 pt-4 pb-1">
        <span className="text-[12px]" style={{ color: 'var(--text-dim)' }}>
          {onlyStarred ? '收藏' : '最近使用'}
        </span>
        <button
          className={`chip !px-1.5 !py-1 ${onlyStarred ? 'chip-active' : ''}`}
          onClick={() => setOnlyStarred(!onlyStarred)}
          title="只看收藏"
        >
          <Star size={13} />
        </button>
      </div>

      {/* 列表 */}
      <div className="flex-1 overflow-y-auto px-2 pb-2">
        {sessions.length === 0 ? (
          <div className="px-3 py-6 text-[12.5px]" style={{ color: 'var(--text-faint)' }}>
            {searchQuery || onlyStarred ? '没有匹配的记录' : '普通草稿会保存在这里'}
          </div>
        ) : (
          sessions.map((s: Session) => (
            <div
              key={s.id}
              className="group relative mb-1 cursor-pointer rounded-lg px-3 py-2"
              style={{
                background: s.id === currentId ? 'var(--bg-elevated)' : 'transparent',
              }}
              onClick={() => onInspect(s.id)}
              title="点击查看这条历史的完整内容"
            >
              <div className="flex items-center gap-1.5 pr-16">
                {s.is_starred && (
                  <Star size={12} style={{ color: 'var(--warn)' }} fill="currentColor" className="shrink-0" />
                )}
                <span className="truncate text-[13px]">{s.title}</span>
              </div>

              {s.preview ? (
                <div
                  className="mt-0.5 line-clamp-2 text-[11.5px] leading-[1.5]"
                  style={{ color: 'var(--text-dim)' }}
                >
                  {s.preview}
                </div>
              ) : (
                <div className="mt-0.5 text-[11.5px]" style={{ color: 'var(--text-faint)' }}>
                  （空记录）
                </div>
              )}

              <div
                className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px]"
                style={{ color: 'var(--text-faint)' }}
              >
                <span>{formatWhen(s.updated_at)}</span>
                {(s.turn_count ?? 0) > 0 && <span>· {s.turn_count} 轮</span>}
                {(s.version_count ?? 0) > 0 && <span>· {s.version_count} 版</span>}
                {(s.turn_count ?? 0) === 0 && s.has_draft && <span>· 草稿</span>}
              </div>

              <div className="absolute top-2 right-2 hidden items-center gap-0.5 group-hover:flex">
                <button
                  className="rounded p-1"
                  style={{ color: 'var(--text-faint)' }}
                  title="作为新需求（保留原话与设置，清空问答和材料）"
                  onClick={(e) => {
                    e.stopPropagation()
                    onClone(s.id)
                  }}
                >
                  <CopyPlus size={13} />
                </button>
                <button
                  className="rounded p-1"
                  style={{ color: 'var(--text-faint)' }}
                  title="在工作台中打开"
                  onClick={(e) => {
                    e.stopPropagation()
                    onSelect(s.id)
                  }}
                >
                  <Eye size={13} />
                </button>
                <button
                  className="rounded p-1"
                  style={{ color: 'var(--text-faint)' }}
                  title="删除该记录"
                  onClick={(e) => {
                    e.stopPropagation()
                    onDelete(s.id)
                  }}
                >
                  <Trash2 size={13} />
                </button>
              </div>
            </div>
          ))
        )}
      </div>

      <div className="divider" />

      {/* 底部入口 */}
      <div className="p-2">
        <button
          className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-[13px] hover:opacity-80"
          style={{ color: 'var(--text-dim)' }}
          onClick={onOpenProfile}
          title="我的专属指令：可复制到其他 AI 对话或 AGENTS.md"
        >
          <span>我的专属指令</span>
          <ExternalLink size={13} />
        </button>
        <button
          className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-[13px] hover:opacity-80"
          style={{ color: 'var(--text-dim)' }}
          onClick={onOpenSettings}
        >
          <span className="flex items-center gap-2">
            <Settings size={14} />
            设置
          </span>
          <span className="text-[11px]" style={{ color: 'var(--text-faint)' }}>
            ⌘,
          </span>
        </button>
      </div>
    </aside>
  )
}

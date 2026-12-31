import { useEffect, useState } from 'react'
import { Copy, History, RotateCcw, Save, X } from 'lucide-react'
import { api } from '../api/client'
import { useToastStore } from '../stores/useAppStore'
import type { ProfileResponse } from '../types'

export default function ProfileModal({ onClose }: { onClose: () => void }) {
  const push = useToastStore((s) => s.push)
  const [data, setData] = useState<ProfileResponse | null>(null)
  const [content, setContent] = useState('')
  const [saving, setSaving] = useState(false)

  const load = async () => {
    const r = await api.getProfile()
    setData(r)
    setContent(r.active?.content_md || '')
  }

  useEffect(() => {
    void load()
  }, [])

  const save = async () => {
    setSaving(true)
    try {
      await api.updateProfile(content)
      await load()
      push('已保存为新版本', 'success')
    } catch (err) {
      push(err instanceof Error ? err.message : '保存失败', 'error')
    } finally {
      setSaving(false)
    }
  }

  const rollback = async (version: number) => {
    await api.activateProfile(version)
    await load()
    push(`已回滚到 v${version}`, 'info')
  }

  const copy = async (text: string, label: string) => {
    await navigator.clipboard.writeText(text)
    push(`${label}已复制`, 'success')
  }

  const asAgentsMd = `# 个人专属指令\n\n${content.trim()}\n`

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div
          className="flex items-center justify-between border-b px-5 py-3.5"
          style={{ borderColor: 'var(--border)' }}
        >
          <div>
            <div className="text-[15px] font-medium">我的专属指令</div>
            <div className="text-[12px]" style={{ color: 'var(--text-faint)' }}>
              长期偏好，会注入每次模型精修；本轮的显式要求优先级更高
            </div>
          </div>
          <button className="chip" onClick={onClose}>
            <X size={15} />
          </button>
        </div>

        <div className="overflow-y-auto p-5">
          <div className="label">
            写清：常见任务、读者、默认做法、容易出错的地方、具体检查办法。不要写访谈题和私人信息。
          </div>
          <textarea
            className="textarea font-mono text-[12.5px]"
            rows={14}
            value={content}
            onChange={(e) => setContent(e.target.value)}
            placeholder={`示例：\n- 常见任务：把排查记录整理成给老板看的周报\n- 默认做法：先给结论，再给风险，最后给待决事项\n- 容易出错：不要替我补没说过的事实；数字必须带单位\n- 检查办法：交付前核对「只 / 不要 / 先 / 必须」这些限定词是否都还在`}
          />

          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <button className="btn" onClick={() => void copy(content, '专属指令')} disabled={!content.trim()}>
                <Copy size={14} />
                复制（贴到其他 AI 对话）
              </button>
              <button
                className="btn"
                onClick={() => void copy(asAgentsMd, 'AGENTS.md 片段')}
                disabled={!content.trim()}
              >
                <Copy size={14} />
                复制为 AGENTS.md 片段
              </button>
            </div>
            <button className="btn btn-primary" onClick={() => void save()} disabled={saving}>
              <Save size={14} />
              保存为新版本
            </button>
          </div>

          {data && data.versions.length > 0 && (
            <div className="mt-6">
              <div className="mb-2 flex items-center gap-1.5 text-[13px] font-medium">
                <History size={14} />
                版本历史
              </div>
              <div className="space-y-1.5">
                {data.versions.map((v) => (
                  <div
                    key={v.version}
                    className="flex items-center justify-between rounded-lg px-3 py-2"
                    style={{ background: 'var(--bg-elevated)' }}
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 text-[13px]">
                        <span>v{v.version}</span>
                        {v.is_active && (
                          <span className="badge" style={{ color: 'var(--accent)' }}>
                            生效中
                          </span>
                        )}
                        <span className="text-[12px]" style={{ color: 'var(--text-faint)' }}>
                          {v.created_at}
                        </span>
                      </div>
                      <div className="truncate text-[12px]" style={{ color: 'var(--text-faint)' }}>
                        {v.content_md || '（空）'}
                      </div>
                    </div>
                    {!v.is_active && (
                      <button className="btn" onClick={() => void rollback(v.version)}>
                        <RotateCcw size={13} />
                        回滚
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

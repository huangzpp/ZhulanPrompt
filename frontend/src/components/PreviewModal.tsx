import { useState } from 'react'
import { X, Send, AlertTriangle, ChevronDown, Eye } from 'lucide-react'
import type { PreviewResult } from '../types'

interface Props {
  preview: PreviewResult
  include: { material: boolean; preference: boolean; decisions: boolean }
  allowInternal: boolean
  onChangeInclude: (next: { material: boolean; preference: boolean; decisions: boolean }) => void
  onChangeAllowInternal: (next: boolean) => void
  onConfirm: () => void
  onClose: () => void
  busy: boolean
  refreshing: boolean
}

export default function PreviewModal({
  preview,
  include,
  allowInternal,
  onChangeInclude,
  onChangeAllowInternal,
  onConfirm,
  onClose,
  busy,
  refreshing,
}: Props) {
  const [showPayload, setShowPayload] = useState(false)

  const toggle = (key: keyof typeof include) => {
    onChangeInclude({ ...include, [key]: !include[key] })
  }

  const isLocalIpAutoPass =
    preview.privacy === 'internal_data' &&
    Boolean(preview.private_ip_only) &&
    Boolean(preview.is_local_provider) &&
    preview.can_send

  const showInternalOverride =
    preview.privacy === 'internal_data' &&
    Boolean(preview.can_override_internal) &&
    !isLocalIpAutoPass

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div
          className="flex items-center justify-between border-b px-5 py-3.5"
          style={{ borderColor: 'var(--border)' }}
        >
          <div>
            <div className="flex items-center gap-2 text-[15px] font-medium">
              <Eye size={16} style={{ color: 'var(--accent)' }} />
              发送预览
            </div>
            <div className="text-[12px]" style={{ color: 'var(--text-faint)' }}>
              下面就是将交给模型的内容。确认后才会发送；之后改动原话或选择，预览会失效。
            </div>
          </div>
          <button className="chip" onClick={onClose}>
            <X size={15} />
          </button>
        </div>

        <div className="overflow-y-auto p-5">
          {/* 目标模型 */}
          <div className="mb-3 flex flex-wrap items-center gap-2 text-[12.5px]">
            <span className="badge">
              {preview.provider_name || '未选择 Provider'} / {preview.model_display_name || '未选择模型'}
            </span>
            {preview.estimated_tokens > 0 && (
              <span className="badge">约 {preview.estimated_tokens} tokens</span>
            )}
            {preview.locked_count > 0 && <span className="badge">锁词 {preview.locked_count} 段</span>}
            {refreshing && <span style={{ color: 'var(--text-faint)' }}>更新中…</span>}
          </div>

          {/* 本地/内网模型命中内网 IP 温和提示 */}
          {isLocalIpAutoPass && (
            <div
              className="mb-3 rounded-lg p-3 text-[13px]"
              style={{ background: 'var(--accent-bg)', color: 'var(--accent)' }}
            >
              <div className="font-medium">含内网 IP，已按本地/内网模型自动放行</div>
              <div className="mt-0.5 text-[12px] opacity-90">{preview.privacy_message}</div>
            </div>
          )}

          {/* 内部/敏感提示：允许用户二次确认放行 */}
          {showInternalOverride && (
            <div
              className="mb-3 rounded-lg p-3 text-[13px]"
              style={{ background: 'var(--warn-bg)', color: 'var(--warn)' }}
            >
              <div className="flex items-center gap-1.5 font-medium">
                <AlertTriangle size={14} />
                检测到可能包含内部或敏感信息
              </div>
              {preview.privacy_reasons && preview.privacy_reasons.length > 0 && (
                <div className="mt-1 text-[12px]">
                  命中原因：{preview.privacy_reasons.join('、')}
                </div>
              )}
              <label className="mt-2 flex cursor-pointer items-center gap-2 text-[12.5px]">
                <input
                  type="checkbox"
                  checked={allowInternal}
                  onChange={(e) => onChangeAllowInternal(e.target.checked)}
                  disabled={busy || refreshing}
                />
                <span>已知晓包含内部/敏感信息，仍继续发送给该模型</span>
              </label>
            </div>
          )}

          {/* 不可发送的原因 */}
          {!preview.can_send && !showInternalOverride && (
            <div
              className="mb-3 rounded-lg p-3 text-[13px]"
              style={{ background: 'var(--danger-bg)', color: 'var(--danger)' }}
            >
              <div className="flex items-center gap-1.5 font-medium">
                <AlertTriangle size={14} />
                现在不能发送
              </div>
              <div className="mt-1">{preview.issue || preview.privacy_message}</div>
              {preview.privacy_reasons && preview.privacy_reasons.length > 0 && (
                <div className="mt-1 text-[12px] opacity-90">
                  命中原因：{preview.privacy_reasons.join('、')}
                </div>
              )}
            </div>
          )}

          {/* 可省略字段 */}
          <div className="mb-3 flex flex-wrap items-center gap-3 text-[12.5px]">
            <span style={{ color: 'var(--text-dim)' }}>本次不发送：</span>
            {(
              [
                ['material', '补充材料'],
                ['preference', '表达偏好'],
                ['decisions', '选择记录'],
              ] as const
            ).map(([key, label]) => (
              <label key={key} className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={!include[key]}
                  onChange={() => toggle(key)}
                  disabled={busy}
                />
                {label}
              </label>
            ))}
            {preview.omitted.length > 0 && (
              <span style={{ color: 'var(--warn)' }}>
                已省略：{preview.omitted.join('、')}（产物会注明）
              </span>
            )}
          </div>

          {/* 分段预览 */}
          <div className="space-y-2">
            {preview.sections.map((s) => (
              <div key={s.label} className="rounded-lg p-3" style={{ background: 'var(--bg-elevated)' }}>
                <div className="mb-1 text-[12px]" style={{ color: 'var(--text-faint)' }}>
                  {s.label}
                </div>
                <div className="text-[13px] whitespace-pre-wrap">{s.text}</div>
              </div>
            ))}
          </div>

          {/* 实际发送文本 */}
          <div className="mt-3">
            <button className="chip" onClick={() => setShowPayload((v) => !v)}>
              实际发送的 JSON
              <ChevronDown size={12} className={showPayload ? 'rotate-180' : ''} />
            </button>
            {showPayload && (
              <pre
                className="mt-2 max-h-[260px] overflow-auto rounded-lg p-3 font-mono text-[12px] whitespace-pre-wrap"
                style={{ background: 'var(--bg-input)', color: 'var(--text-dim)' }}
              >
                {preview.payload || '（不可发送）'}
              </pre>
            )}
          </div>
        </div>

        <div
          className="flex items-center justify-end gap-2 border-t px-5 py-3"
          style={{ borderColor: 'var(--border)' }}
        >
          <button className="btn" onClick={onClose} disabled={busy}>
            取消
          </button>
          <button
            className="btn btn-primary"
            onClick={onConfirm}
            disabled={busy || !preview.can_send || refreshing}
          >
            <Send size={14} />
            确认并精修
          </button>
        </div>
      </div>
    </div>
  )
}

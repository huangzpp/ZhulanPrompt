import { useMemo } from 'react'
import { diffLines } from 'diff'

interface Props {
  before: string
  after: string
  beforeLabel?: string
  afterLabel?: string
}

const MAX_DIFF_CHARS = 20000

export default function DiffView({
  before,
  after,
  beforeLabel = '上一版',
  afterLabel = '这一版',
}: Props) {
  const safeBefore = before || ''
  const safeAfter = after || ''
  const tooLong = safeBefore.length + safeAfter.length > MAX_DIFF_CHARS

  const parts = useMemo(() => {
    if (tooLong) {
      return diffLines(safeBefore.slice(0, MAX_DIFF_CHARS / 2), safeAfter.slice(0, MAX_DIFF_CHARS / 2))
    }
    return diffLines(safeBefore, safeAfter)
  }, [safeBefore, safeAfter, tooLong])

  return (
    <div className="rounded-lg p-3" style={{ background: 'var(--bg-elevated)' }}>
      <div className="mb-2 flex flex-wrap items-center gap-3 text-[12px]" style={{ color: 'var(--text-dim)' }}>
        <span>
          <span
            className="mr-1 inline-block h-2 w-2 rounded-full"
            style={{ background: 'var(--diff-del-text)' }}
          />
          {beforeLabel}（删除）
        </span>
        <span>
          <span
            className="mr-1 inline-block h-2 w-2 rounded-full"
            style={{ background: 'var(--diff-add-text)' }}
          />
          {afterLabel}（新增）
        </span>
        {tooLong && (
          <span style={{ color: 'var(--warn)' }}>
            文本较长，仅对比前 {MAX_DIFF_CHARS / 2} 字以保证流畅度
          </span>
        )}
      </div>
      <div className="max-h-[420px] overflow-auto rounded" style={{ background: 'var(--bg-card)' }}>
        {parts.map((part, i) => {
          const isAdd = part.added
          const isDel = part.removed
          const style = isAdd
            ? { background: 'var(--diff-add-bg)', color: 'var(--diff-add-text)' }
            : isDel
              ? { background: 'var(--diff-del-bg)', color: 'var(--diff-del-text)' }
              : { color: 'var(--text-dim)' }
          const prefix = isAdd ? '+' : isDel ? '-' : ' '
          return (
            <pre
              key={i}
              className="m-0 px-3 py-0.5 font-mono text-[12.5px] whitespace-pre-wrap break-words"
              style={style}
            >
              {part.value
                .replace(/\n$/, '')
                .split('\n')
                .map((line, j) => (
                  <div key={j}>
                    <span className="mr-2 select-none opacity-60">{prefix}</span>
                    {line}
                  </div>
                ))}
            </pre>
          )
        })}
      </div>
    </div>
  )
}

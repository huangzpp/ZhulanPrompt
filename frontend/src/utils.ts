/** 会话与轮次共用的展示工具。 */

export const STAGE_LABEL: Record<string, string> = {
  local: '本机成稿',
  local_parse: '本机扫描',
  llm_refine: '模型精修',
  use_original: '沿用原话',
  manual_edit: '手动微调',
  restore: '恢复版本',
}

export function stageLabel(stage: string): string {
  return STAGE_LABEL[stage] || stage
}

function pad(n: number): string {
  return n < 10 ? `0${n}` : `${n}`
}

/** 相对时间：刚刚 / N 分钟前 / 今天 HH:mm / MM-DD HH:mm / YYYY-MM-DD */
export function formatWhen(iso: string): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const now = new Date()
  const diff = (now.getTime() - d.getTime()) / 1000
  if (diff >= 0 && diff < 60) return '刚刚'
  if (diff >= 0 && diff < 3600) return `${Math.floor(diff / 60)} 分钟前`
  const sameDay =
    d.getFullYear() === now.getFullYear() &&
    d.getMonth() === now.getMonth() &&
    d.getDate() === now.getDate()
  if (sameDay) return `今天 ${pad(d.getHours())}:${pad(d.getMinutes())}`
  const sameYear = d.getFullYear() === now.getFullYear()
  const base = `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
  return sameYear ? base : `${d.getFullYear()}-${base}`
}

export function formatFullTime(iso: string): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(
    d.getMinutes(),
  )}`
}

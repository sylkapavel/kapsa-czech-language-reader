import type { TextStatus } from './api'

export function pluralRu(n: number, one: string, few: string, many: string): string {
  const abs = Math.abs(n) % 100
  const last = abs % 10
  if (abs > 10 && abs < 20) return many
  if (last === 1) return one
  if (last >= 2 && last <= 4) return few
  return many
}

export function formatWords(count: number | null | undefined): string {
  if (count == null) return ''
  return `≈ ${count} ${pluralRu(count, 'слово', 'слова', 'слов')}`
}

/** ISO date/time -> "22 дек., 16:45" (falls back to the raw value). */
export function formatPublished(value: string | null | undefined): string {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  try {
    return new Intl.DateTimeFormat('ru-RU', {
      day: 'numeric',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit',
    }).format(date)
  } catch {
    return date.toLocaleString('ru-RU')
  }
}

/** "2026-12-22 13:45:00" or "2026-12-22" -> "22.12.2026" */
export function formatDate(value: string | null | undefined): string {
  if (!value) return ''
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value)
  if (!match) return value
  return `${match[3]}.${match[2]}.${match[1]}`
}

export function statusLabel(status: TextStatus): string {
  switch (status) {
    case 'new':
      return 'новый'
    case 'reading':
      return 'читаю'
    case 'finished':
      return 'прочитан'
  }
}

export function hostFromUrl(url: string | null | undefined): string {
  if (!url) return ''
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return ''
  }
}

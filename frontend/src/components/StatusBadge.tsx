import type { TextStatus } from '../lib/api'
import { statusLabel } from '../lib/format'

const STYLES: Record<TextStatus, string> = {
  new: 'bg-stone-100 text-stone-600 dark:bg-stone-800 dark:text-stone-300',
  reading: 'bg-sky-100 text-sky-800 dark:bg-sky-900/50 dark:text-sky-300',
  finished: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-300',
}

export function StatusBadge({ status }: { status: TextStatus }) {
  return (
    <span className={`inline-flex shrink-0 items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${STYLES[status]}`}>
      {statusLabel(status)}
    </span>
  )
}

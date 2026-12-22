import type { TextStatus } from '../lib/api'
import { statusLabel } from '../lib/format'

const STYLES: Record<TextStatus, string> = {
  new: 'bg-stone-100 text-stone-600',
  reading: 'bg-sky-100 text-sky-800',
  finished: 'bg-emerald-100 text-emerald-800',
}

export function StatusBadge({ status }: { status: TextStatus }) {
  return (
    <span className={`inline-flex shrink-0 items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${STYLES[status]}`}>
      {statusLabel(status)}
    </span>
  )
}

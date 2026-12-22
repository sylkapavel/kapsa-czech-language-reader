import { useEffect, useState } from 'react'
import {
  BookOpen,
  Check,
  LoaderCircle,
  Pencil,
  RefreshCw,
  Search,
  Trash2,
  Wallet,
  X,
} from 'lucide-react'
import { PageHeader } from '../components/PageHeader'
import {
  deletePocketItem,
  listPocketItems,
  updatePocketItem,
  type PocketItem,
  type PocketStatus,
  type PocketUpdatePayload,
} from '../lib/api'
import { formatDate } from '../lib/format'
import { navigate } from '../lib/router'

type StatusFilter = 'all' | PocketStatus

const TEXTAREA_CLASS =
  'w-full resize-y rounded-xl border border-stone-200 dark:border-stone-700 bg-white dark:bg-stone-900 px-3 py-2 text-sm leading-relaxed text-stone-900 dark:text-stone-100 outline-none transition-colors placeholder:text-stone-400 dark:placeholder:text-stone-500 focus:border-[#11457e] dark:focus:border-sky-500 focus:ring-2 focus:ring-[#11457e]/15 dark:focus:ring-sky-500/20 disabled:bg-stone-50 dark:disabled:bg-stone-800 disabled:text-stone-400'

function StatusSwitch({
  status,
  busy,
  onChange,
}: {
  status: PocketStatus
  busy: boolean
  onChange: (status: PocketStatus) => void
}) {
  const base = 'rounded-lg px-3 py-1 text-xs font-medium transition-colors disabled:opacity-60'
  return (
    <div
      className="inline-flex shrink-0 items-center rounded-xl bg-stone-100 dark:bg-stone-800 p-0.5"
      role="group"
      aria-label="Статус записи"
    >
      <button
        type="button"
        aria-pressed={status === 'learning'}
        disabled={busy}
        onClick={() => onChange('learning')}
        className={`${base} ${
          status === 'learning' ? 'bg-white dark:bg-stone-900 text-[#11457e] dark:text-sky-300 shadow-sm' : 'text-stone-500 dark:text-stone-400 hover:text-stone-800 dark:hover:text-stone-200'
        }`}
      >
        учу
      </button>
      <button
        type="button"
        aria-pressed={status === 'known'}
        disabled={busy}
        onClick={() => onChange('known')}
        className={`${base} ${
          status === 'known' ? 'bg-white dark:bg-stone-900 text-emerald-700 dark:text-emerald-300 shadow-sm' : 'text-stone-500 dark:text-stone-400 hover:text-stone-800 dark:hover:text-stone-200'
        }`}
      >
        знаю
      </button>
    </div>
  )
}

function PocketItemCard({
  item,
  onUpdate,
  onDelete,
}: {
  item: PocketItem
  onUpdate: (id: number, payload: PocketUpdatePayload) => Promise<PocketItem>
  onDelete: (id: number) => Promise<void>
}) {
  const [editing, setEditing] = useState(false)
  const [translation, setTranslation] = useState(item.translation ?? '')
  const [note, setNote] = useState(item.note ?? '')
  const [busy, setBusy] = useState<'status' | 'save' | 'delete' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [confirming, setConfirming] = useState(false)

  const startEdit = () => {
    setTranslation(item.translation ?? '')
    setNote(item.note ?? '')
    setEditing(true)
    setConfirming(false)
    setError(null)
  }

  const cancelEdit = () => {
    setEditing(false)
    setError(null)
  }

  const changeStatus = async (status: PocketStatus) => {
    if (busy || item.status === status) return
    setBusy('status')
    setError(null)
    try {
      await onUpdate(item.id, { status })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не удалось изменить статус.')
    } finally {
      setBusy(null)
    }
  }

  const save = async () => {
    if (busy) return
    setBusy('save')
    setError(null)
    try {
      await onUpdate(item.id, { translation, note })
      setEditing(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не удалось сохранить изменения.')
    } finally {
      setBusy(null)
    }
  }

  const remove = async () => {
    if (busy) return
    setBusy('delete')
    setError(null)
    try {
      await onDelete(item.id)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не удалось удалить запись.')
      setBusy(null)
    }
  }

  const showContext = Boolean(item.context && item.context.trim() && item.context.trim() !== item.text.trim())

  return (
    <li className="rounded-2xl bg-white dark:bg-stone-900 p-4 shadow-sm ring-1 ring-stone-200/80 dark:ring-stone-800 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={[
                'rounded-md px-2 py-0.5 text-[11px] font-medium uppercase tracking-wide',
                item.kind === 'word' ? 'bg-[#11457e]/10 dark:bg-sky-400/10 text-[#11457e] dark:text-sky-300' : 'bg-amber-50 dark:bg-amber-950/40 text-amber-800 dark:text-amber-300',
              ].join(' ')}
            >
              {item.kind === 'word' ? 'слово' : 'фраза'}
            </span>
            <h2 className="break-words text-[17px] font-semibold leading-snug text-stone-900 dark:text-stone-100">
              {item.text}
            </h2>
            {item.kind === 'word' && item.lemma && item.lemma.toLowerCase() !== item.text.toLowerCase() && (
              <span className="text-xs text-stone-500 dark:text-stone-400">
                → <span className="font-medium text-stone-600 dark:text-stone-300">{item.lemma}</span>
              </span>
            )}
          </div>
        </div>
        <StatusSwitch status={item.status} busy={busy !== null} onChange={(next) => void changeStatus(next)} />
      </div>

      {editing ? (
        <div className="mt-3 space-y-3">
          <div>
            <label htmlFor={`pocket-translation-${item.id}`} className="mb-1 block text-xs font-medium text-stone-600 dark:text-stone-300">
              Перевод
            </label>
            <textarea
              id={`pocket-translation-${item.id}`}
              rows={2}
              value={translation}
              onChange={(event) => setTranslation(event.target.value)}
              disabled={busy !== null}
              placeholder="Перевод слова или фразы"
              className={TEXTAREA_CLASS}
            />
          </div>
          <div>
            <label htmlFor={`pocket-note-${item.id}`} className="mb-1 block text-xs font-medium text-stone-600 dark:text-stone-300">
              Заметка
            </label>
            <textarea
              id={`pocket-note-${item.id}`}
              rows={3}
              value={note}
              onChange={(event) => setNote(event.target.value)}
              disabled={busy !== null}
              placeholder="Падеж, управление, пример или своя ассоциация"
              className={TEXTAREA_CLASS}
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => void save()}
              disabled={busy !== null}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#11457e] dark:bg-sky-700 px-3.5 py-2 text-sm font-medium text-white shadow-sm transition-colors hover:bg-[#0d3764] dark:hover:bg-sky-600 disabled:cursor-default disabled:opacity-70"
            >
              {busy === 'save' ? <LoaderCircle className="size-4 animate-spin" /> : <Check className="size-4" />}
              Сохранить
            </button>
            <button
              type="button"
              onClick={cancelEdit}
              disabled={busy !== null}
              className="inline-flex items-center gap-1.5 rounded-xl border border-stone-200 dark:border-stone-700 bg-white dark:bg-stone-900 px-3.5 py-2 text-sm font-medium text-stone-600 dark:text-stone-300 transition-colors hover:bg-stone-50 dark:hover:bg-stone-800/60 disabled:opacity-60"
            >
              <X className="size-4" />
              Отмена
            </button>
          </div>
        </div>
      ) : (
        <>
          <p
            className={[
              'mt-2 whitespace-pre-line text-[15px] leading-snug',
              item.translation ? 'text-stone-800 dark:text-stone-200' : 'text-xs italic text-stone-400 dark:text-stone-500',
            ].join(' ')}
          >
            {item.translation || 'перевод пока не указан'}
          </p>
          {item.note && (
            <p className="mt-2 whitespace-pre-line rounded-xl bg-amber-50/60 dark:bg-amber-950/30 px-3 py-2 text-sm leading-relaxed text-stone-700 dark:text-stone-300 ring-1 ring-amber-100/80 dark:ring-amber-900/60">
              {item.note}
            </p>
          )}
        </>
      )}

      {showContext && (
        <p className="mt-2 border-l-2 border-stone-200 dark:border-stone-700 pl-3 font-serif text-sm leading-relaxed text-stone-500 dark:text-stone-400">
          «{item.context}»
        </p>
      )}

      {item.source_text_id != null && (
        <button
          type="button"
          onClick={() => navigate(`reader/${item.source_text_id}`)}
          className="mt-2 inline-flex items-center gap-1.5 text-left text-xs font-medium text-[#11457e] dark:text-sky-300 underline-offset-2 hover:underline"
        >
          <BookOpen className="size-3.5 shrink-0" />
          {item.source_title ? `Из текста «${item.source_title}»` : 'Открыть исходный текст'}
        </button>
      )}

      {error && (
        <p role="alert" className="mt-2 text-sm leading-relaxed text-red-600 dark:text-red-400">
          {error}
        </p>
      )}

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-stone-100 dark:border-stone-800 pt-3">
        <span className="text-[11px] text-stone-400 dark:text-stone-500">
          добавлено {formatDate(item.created_at)}
          {item.status === 'known' && item.known_at ? ` · знаю с ${formatDate(item.known_at)}` : ''}
        </span>

        {confirming ? (
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-xs text-stone-500 dark:text-stone-400">Удалить запись?</span>
            <button
              type="button"
              onClick={() => void remove()}
              disabled={busy !== null}
              className="inline-flex items-center gap-1 rounded-lg bg-red-600 px-2.5 py-1.5 text-xs font-medium text-white transition-colors hover:bg-red-700 disabled:opacity-60"
            >
              {busy === 'delete' && <LoaderCircle className="size-3.5 animate-spin" />}
              Удалить
            </button>
            <button
              type="button"
              onClick={() => setConfirming(false)}
              disabled={busy !== null}
              className="rounded-lg px-2 py-1.5 text-xs font-medium text-stone-500 dark:text-stone-400 transition-colors hover:bg-stone-100 dark:hover:bg-stone-800 hover:text-stone-800 dark:hover:text-stone-200 disabled:opacity-60"
            >
              Отмена
            </button>
          </div>
        ) : (
          <div className="flex items-center gap-1">
            {!editing && (
              <button
                type="button"
                onClick={startEdit}
                disabled={busy !== null}
                className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-stone-600 dark:text-stone-300 transition-colors hover:bg-stone-100 dark:hover:bg-stone-800 hover:text-stone-900 dark:hover:text-stone-100 disabled:opacity-60"
              >
                <Pencil className="size-3.5" />
                Редактировать
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setConfirming(true)
                setError(null)
              }}
              disabled={busy !== null || editing}
              className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-stone-500 dark:text-stone-400 transition-colors hover:bg-red-50 dark:hover:bg-red-950/40 hover:text-red-700 dark:hover:text-red-300 disabled:opacity-40"
            >
              <Trash2 className="size-3.5" />
              Удалить
            </button>
          </div>
        )}
      </div>
    </li>
  )
}

export function PocketPage() {
  const [items, setItems] = useState<PocketItem[] | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [reloadTick, setReloadTick] = useState(0)
  const [query, setQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all')

  useEffect(() => {
    let cancelled = false
    setLoadError(null)
    listPocketItems()
      .then((data) => {
        if (!cancelled) setItems(data)
      })
      .catch((err: unknown) => {
        if (cancelled) return
        setLoadError(err instanceof Error ? err.message : 'Не удалось загрузить карман.')
        setItems((prev) => prev ?? [])
      })
    return () => {
      cancelled = true
    }
  }, [reloadTick])

  const retry = () => {
    setItems(null)
    setReloadTick((n) => n + 1)
  }

  const handleUpdate = async (id: number, payload: PocketUpdatePayload): Promise<PocketItem> => {
    const updated = await updatePocketItem(id, payload)
    setItems((prev) => (prev ? prev.map((item) => (item.id === id ? updated : item)) : prev))
    return updated
  }

  const handleDelete = async (id: number): Promise<void> => {
    await deletePocketItem(id)
    setItems((prev) => (prev ? prev.filter((item) => item.id !== id) : prev))
  }

  const allItems = items ?? []
  const learningCount = allItems.filter((item) => item.status === 'learning').length
  const knownCount = allItems.filter((item) => item.status === 'known').length
  const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean)
  const filtered = allItems.filter((item) => {
    if (statusFilter !== 'all' && item.status !== statusFilter) return false
    if (terms.length === 0) return true
    const haystack = [item.text, item.lemma, item.translation, item.note, item.context, item.source_title]
      .filter(Boolean)
      .join(' ')
      .toLowerCase()
    return terms.every((term) => haystack.includes(term))
  })

  const filters: { value: StatusFilter; label: string; count: number }[] = [
    { value: 'all', label: 'Все', count: allItems.length },
    { value: 'learning', label: 'Учу', count: learningCount },
    { value: 'known', label: 'Знаю', count: knownCount },
  ]

  return (
    <>
      <PageHeader
        title="Карман"
        description="Слова и фразы из текстов: перевод, контекст, статусы «учу» и «знаю»."
      />

      {loadError ? (
        <section className="rounded-2xl bg-red-50 dark:bg-red-950/40 px-5 py-5 ring-1 ring-red-100 dark:ring-red-900/70">
          <p className="text-sm font-medium text-red-800 dark:text-red-300">Не удалось загрузить карман</p>
          <p className="mt-1 text-sm leading-relaxed text-red-700 dark:text-red-300">{loadError}</p>
          <button
            type="button"
            onClick={retry}
            className="mt-3 inline-flex items-center gap-2 rounded-xl bg-white dark:bg-stone-900 px-3.5 py-2 text-sm font-medium text-red-700 dark:text-red-300 ring-1 ring-red-200 dark:ring-red-900/70 transition-colors hover:bg-red-100 dark:hover:bg-red-950/60"
          >
            <RefreshCw className="size-4" />
            Повторить
          </button>
        </section>
      ) : items === null ? (
        <div className="space-y-3" aria-hidden="true">
          {[0, 1, 2].map((n) => (
            <div key={n} className="h-[132px] animate-pulse rounded-2xl bg-white dark:bg-stone-900 ring-1 ring-stone-200/80 dark:ring-stone-800" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <section className="rounded-2xl border border-dashed border-stone-300 dark:border-stone-700 bg-white/60 dark:bg-stone-900/60 px-6 py-12 text-center">
          <div className="mx-auto grid size-12 place-items-center rounded-2xl bg-white dark:bg-stone-900 text-[#11457e] dark:text-sky-300 shadow-sm ring-1 ring-stone-200 dark:ring-stone-700">
            <Wallet className="size-6" strokeWidth={1.8} />
          </div>
          <h2 className="mt-4 text-base font-semibold text-stone-900 dark:text-stone-100">Карман пока пуст</h2>
          <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-stone-500 dark:text-stone-400">
            Открой текст в читалке и нажми «В карман» в карточке слова или выделенной фразы — сохранённое
            появится здесь с переводом и контекстом.
          </p>
          <button
            type="button"
            onClick={() => navigate('library')}
            className="mt-5 inline-flex items-center gap-2 rounded-xl bg-[#11457e] dark:bg-sky-700 px-4 py-2.5 text-sm font-medium text-white shadow-sm transition-colors hover:bg-[#0d3764] dark:hover:bg-sky-600"
          >
            В библиотеку
          </button>
        </section>
      ) : (
        <>
          <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center">
            <div className="relative min-w-0 flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-stone-400 dark:text-stone-500" />
              <input
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                aria-label="Поиск по карману"
                placeholder="Поиск: слово, перевод, контекст…"
                className="w-full rounded-xl border border-stone-200 dark:border-stone-700 bg-white dark:bg-stone-900 py-2.5 pl-9 pr-3.5 text-sm text-stone-900 dark:text-stone-100 outline-none transition-colors placeholder:text-stone-400 dark:placeholder:text-stone-500 focus:border-[#11457e] dark:focus:border-sky-500 focus:ring-2 focus:ring-[#11457e]/15 dark:focus:ring-sky-500/20"
              />
            </div>
            <div
              className="inline-flex shrink-0 rounded-xl bg-white dark:bg-stone-900 p-0.5 shadow-sm ring-1 ring-stone-200/80 dark:ring-stone-800"
              role="group"
              aria-label="Фильтр по статусу"
            >
              {filters.map((filter) => (
                <button
                  key={filter.value}
                  type="button"
                  aria-pressed={statusFilter === filter.value}
                  onClick={() => setStatusFilter(filter.value)}
                  className={[
                    'rounded-lg px-3 py-1.5 text-xs font-medium transition-colors sm:text-sm',
                    statusFilter === filter.value
                      ? 'bg-stone-900 text-white shadow-sm dark:bg-stone-100 dark:text-stone-900'
                      : 'text-stone-600 dark:text-stone-300 hover:bg-stone-100 dark:hover:bg-stone-800 hover:text-stone-900 dark:hover:text-stone-100',
                  ].join(' ')}
                >
                  {filter.label} <span className="tabular-nums opacity-70">{filter.count}</span>
                </button>
              ))}
            </div>
          </div>

          {filtered.length === 0 ? (
            <section className="rounded-2xl border border-dashed border-stone-300 dark:border-stone-700 bg-white/60 dark:bg-stone-900/60 px-6 py-10 text-center">
              <h2 className="text-base font-semibold text-stone-900 dark:text-stone-100">Ничего не найдено</h2>
              <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-stone-500 dark:text-stone-400">
                Попробуй изменить запрос или сбросить фильтр по статусу.
              </p>
              <button
                type="button"
                onClick={() => {
                  setQuery('')
                  setStatusFilter('all')
                }}
                className="mt-4 inline-flex items-center rounded-xl border border-stone-200 dark:border-stone-700 bg-white dark:bg-stone-900 px-4 py-2 text-sm font-medium text-stone-700 dark:text-stone-300 transition-colors hover:bg-stone-50 dark:hover:bg-stone-800/60"
              >
                Сбросить поиск
              </button>
            </section>
          ) : (
            <ul className="space-y-3">
              {filtered.map((item) => (
                <PocketItemCard key={item.id} item={item} onUpdate={handleUpdate} onDelete={handleDelete} />
              ))}
            </ul>
          )}
        </>
      )}
    </>
  )
}

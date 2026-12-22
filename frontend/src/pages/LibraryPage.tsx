import { useEffect, useState } from 'react'
import { Library, LoaderCircle, Plus, RefreshCw, Trash2 } from 'lucide-react'
import { AddTextForm } from '../components/AddTextForm'
import { PageHeader } from '../components/PageHeader'
import { StatusBadge } from '../components/StatusBadge'
import { deleteText, listTexts, type TextSummary } from '../lib/api'
import { formatDate, formatWords, hostFromUrl } from '../lib/format'
import { navigate } from '../lib/router'

export function LibraryPage() {
  const [texts, setTexts] = useState<TextSummary[] | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [reloadTick, setReloadTick] = useState(0)
  const [showAdd, setShowAdd] = useState(false)
  const [confirmId, setConfirmId] = useState<number | null>(null)
  const [deletingId, setDeletingId] = useState<number | null>(null)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    setLoadError(null)
    listTexts()
      .then((items) => {
        if (!cancelled) setTexts(items)
      })
      .catch((err: unknown) => {
        if (cancelled) return
        setLoadError(err instanceof Error ? err.message : 'Не удалось загрузить список текстов.')
        setTexts((prev) => prev ?? [])
      })
    return () => {
      cancelled = true
    }
  }, [reloadTick])

  const retry = () => {
    setTexts(null)
    setReloadTick((n) => n + 1)
  }

  const openAdd = () => {
    setShowAdd(true)
    setConfirmId(null)
    setDeleteError(null)
  }

  const removeText = async (id: number) => {
    setDeletingId(id)
    setDeleteError(null)
    try {
      await deleteText(id)
      setTexts((prev) => (prev ? prev.filter((item) => item.id !== id) : prev))
      setConfirmId(null)
    } catch (err) {
      setDeleteError(err instanceof Error ? err.message : 'Не удалось удалить текст.')
    } finally {
      setDeletingId(null)
    }
  }

  const showAddButton = texts !== null && texts.length > 0 && !showAdd && !loadError

  return (
    <>
      <PageHeader
        title="Библиотека"
        description="Тексты, которые ты читаешь: вставь свой, загрузи файл .txt или добавь статью по ссылке."
        actions={
          showAddButton ? (
            <button
              type="button"
              onClick={openAdd}
              className="inline-flex items-center gap-2 rounded-xl bg-[#11457e] px-4 py-2.5 text-sm font-medium text-white shadow-sm transition-colors hover:bg-[#0d3764] dark:bg-sky-700 dark:hover:bg-sky-600"
            >
              <Plus className="size-4" />
              Добавить текст
            </button>
          ) : undefined
        }
      />

      {loadError ? (
        <section className="rounded-2xl bg-red-50 px-5 py-5 ring-1 ring-red-100 dark:bg-red-950/40 dark:ring-red-900/70">
          <p className="text-sm font-medium text-red-800 dark:text-red-300">Не удалось загрузить библиотеку</p>
          <p className="mt-1 text-sm leading-relaxed text-red-700 dark:text-red-300/90">{loadError}</p>
          <button
            type="button"
            onClick={retry}
            className="mt-3 inline-flex items-center gap-2 rounded-xl bg-white px-3.5 py-2 text-sm font-medium text-red-700 ring-1 ring-red-200 transition-colors hover:bg-red-100 dark:bg-red-950/60 dark:text-red-200 dark:ring-red-900 dark:hover:bg-red-900/50"
          >
            <RefreshCw className="size-4" />
            Повторить
          </button>
        </section>
      ) : (
        <>
          {showAdd && (
            <AddTextForm
              onAdded={(text) => navigate(`reader/${text.id}`)}
              onCancel={() => setShowAdd(false)}
            />
          )}

          {texts === null ? (
            <div className="space-y-3" aria-hidden="true">
              {[0, 1, 2].map((n) => (
                <div
                  key={n}
                  className="h-[86px] animate-pulse rounded-2xl bg-white ring-1 ring-stone-200/80 dark:bg-stone-900 dark:ring-stone-800"
                />
              ))}
            </div>
          ) : texts.length === 0 && !showAdd ? (
            <section className="rounded-2xl border border-dashed border-stone-300 bg-white/60 px-6 py-12 text-center dark:border-stone-700 dark:bg-stone-900/60">
              <div className="mx-auto grid size-12 place-items-center rounded-2xl bg-white text-[#11457e] shadow-sm ring-1 ring-stone-200 dark:bg-stone-800 dark:text-sky-300 dark:ring-stone-700">
                <Library className="size-6" strokeWidth={1.8} />
              </div>
              <h2 className="mt-4 text-base font-semibold text-stone-900 dark:text-stone-100">
                Пока ни одного текста
              </h2>
              <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-stone-500 dark:text-stone-400">
                Вставь чешский текст, загрузи файл .txt или добавь статью по ссылке. Kapsa разберёт слова:
                начальная форма, падеж, род и вид — всё по клику.
              </p>
              <button
                type="button"
                onClick={openAdd}
                className="mt-5 inline-flex items-center gap-2 rounded-xl bg-[#11457e] px-4 py-2.5 text-sm font-medium text-white shadow-sm transition-colors hover:bg-[#0d3764] dark:bg-sky-700 dark:hover:bg-sky-600"
              >
                <Plus className="size-4" />
                Добавить первый текст
              </button>
            </section>
          ) : (
            <>
              {deleteError && (
                <p
                  role="alert"
                  className="mb-4 rounded-xl bg-red-50 px-4 py-2.5 text-sm text-red-700 ring-1 ring-red-100 dark:bg-red-950/40 dark:text-red-300 dark:ring-red-900/70"
                >
                  {deleteError}
                </p>
              )}
              <ul className="space-y-3">
                {texts.map((item) => {
                  const host = hostFromUrl(item.url)
                  const confirming = confirmId === item.id
                  const deleting = deletingId === item.id
                  return (
                    <li
                      key={item.id}
                      className="flex items-stretch rounded-2xl bg-white shadow-sm ring-1 ring-stone-200/80 transition-shadow hover:shadow-md hover:ring-stone-300 dark:bg-stone-900 dark:ring-stone-800 dark:hover:ring-stone-700"
                    >
                      <button
                        type="button"
                        onClick={() => navigate(`reader/${item.id}`)}
                        className="min-w-0 flex-1 rounded-2xl px-5 py-4 text-left outline-none focus-visible:ring-2 focus-visible:ring-[#11457e]/40 dark:focus-visible:ring-sky-400/50"
                      >
                        <div className="flex items-start gap-2">
                          <h2 className="min-w-0 flex-1 text-[15px] font-semibold leading-snug text-stone-900 dark:text-stone-100">
                            {item.title}
                          </h2>
                          <StatusBadge status={item.status} />
                        </div>
                        <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-stone-500 dark:text-stone-400">
                          <span>{formatWords(item.word_count)}</span>
                          {item.unknown_count != null && item.word_count ? (
                            <>
                              <span className="text-stone-300 dark:text-stone-600">·</span>
                              <span>{Math.round((item.unknown_count / item.word_count) * 100)}% незнакомых</span>
                            </>
                          ) : null}
                          {item.source && (
                            <>
                              <span className="text-stone-300 dark:text-stone-600">·</span>
                              <span>{item.source}</span>
                            </>
                          )}
                          {!item.source && host && (
                            <>
                              <span className="text-stone-300 dark:text-stone-600">·</span>
                              <span>{host}</span>
                            </>
                          )}
                          <span className="text-stone-300 dark:text-stone-600">·</span>
                          <span>добавлен {formatDate(item.added_at)}</span>
                          {item.status === 'finished' && item.finished_at && (
                            <>
                              <span className="text-stone-300 dark:text-stone-600">·</span>
                              <span className="text-emerald-700 dark:text-emerald-400">
                                дочитан {formatDate(item.finished_at)}
                              </span>
                            </>
                          )}
                        </div>
                        {item.status === 'reading' && item.last_position > 0 && (
                          <div className="mt-3 flex items-center gap-3">
                            <div className="h-1.5 min-w-0 flex-1 overflow-hidden rounded-full bg-stone-100 dark:bg-stone-800">
                              <div
                                className="h-full rounded-full bg-[#11457e] dark:bg-sky-400"
                                style={{ width: `${Math.min(100, Math.max(0, item.last_position))}%` }}
                              />
                            </div>
                            <span className="shrink-0 text-xs tabular-nums text-stone-500 dark:text-stone-400">
                              прочитано {item.last_position}%
                            </span>
                          </div>
                        )}
                      </button>

                      {confirming ? (
                        <div className="flex shrink-0 items-center gap-1.5 pl-1 pr-3">
                          <button
                            type="button"
                            onClick={() => removeText(item.id)}
                            disabled={deleting}
                            className="inline-flex items-center gap-1 rounded-lg bg-red-600 px-2.5 py-1.5 text-xs font-medium text-white transition-colors hover:bg-red-700 disabled:opacity-60"
                          >
                            {deleting && <LoaderCircle className="size-3.5 animate-spin" />}
                            Удалить
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmId(null)}
                            disabled={deleting}
                            className="rounded-lg px-2 py-1.5 text-xs font-medium text-stone-500 transition-colors hover:bg-stone-100 hover:text-stone-800 disabled:opacity-60 dark:text-stone-400 dark:hover:bg-stone-800 dark:hover:text-stone-200"
                          >
                            Отмена
                          </button>
                        </div>
                      ) : (
                        <div className="flex shrink-0 items-center pr-3">
                          <button
                            type="button"
                            onClick={() => {
                              setConfirmId(item.id)
                              setDeleteError(null)
                            }}
                            aria-label={`Удалить текст «${item.title}»`}
                            title="Удалить текст"
                            className="grid size-9 place-items-center rounded-xl text-stone-400 transition-colors hover:bg-red-50 hover:text-red-600 dark:text-stone-500 dark:hover:bg-red-950/50 dark:hover:text-red-400"
                          >
                            <Trash2 className="size-[18px]" />
                          </button>
                        </div>
                      )}
                    </li>
                  )
                })}
              </ul>
            </>
          )}
        </>
      )}
    </>
  )
}

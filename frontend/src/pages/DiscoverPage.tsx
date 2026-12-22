import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Compass, LoaderCircle, RefreshCw } from 'lucide-react'
import { PageHeader } from '../components/PageHeader'
import {
  getDiscoverArticles,
  getDiscoverTopics,
  openDiscoverArticle,
  type DiscoverArticle,
  type DiscoverTopic,
} from '../lib/api'
import { formatPublished, formatWords } from '../lib/format'
import { navigate } from '../lib/router'

type BatchState =
  | { kind: 'loading' }
  | { kind: 'ready'; articles: DiscoverArticle[]; exhausted: boolean }
  | { kind: 'error'; message: string }

function ArticleSkeleton() {
  return (
    <li className="rounded-2xl bg-white dark:bg-stone-900 p-5 shadow-sm ring-1 ring-stone-200/80 dark:ring-stone-800 sm:p-6" aria-hidden="true">
      <div className="h-4 w-24 animate-pulse rounded bg-stone-100 dark:bg-stone-800" />
      <div className="mt-4 h-5 w-11/12 animate-pulse rounded bg-stone-100 dark:bg-stone-800" />
      <div className="mt-2 h-5 w-2/3 animate-pulse rounded bg-stone-100 dark:bg-stone-800" />
      <div className="mt-4 h-4 w-full animate-pulse rounded bg-stone-100 dark:bg-stone-800" />
      <div className="mt-2 h-4 w-4/5 animate-pulse rounded bg-stone-100 dark:bg-stone-800" />
      <div className="mt-5 h-8 w-28 animate-pulse rounded-xl bg-stone-100 dark:bg-stone-800" />
    </li>
  )
}

export function DiscoverPage() {
  const [topics, setTopics] = useState<DiscoverTopic[] | null>(null)
  const [topicsError, setTopicsError] = useState<string | null>(null)
  const [topicsTick, setTopicsTick] = useState(0)
  const [activeTopic, setActiveTopic] = useState('')
  const [batch, setBatch] = useState<BatchState>({ kind: 'loading' })
  const [openingUrl, setOpeningUrl] = useState<string | null>(null)
  const [openError, setOpenError] = useState<string | null>(null)
  const requestRef = useRef(0)

  useEffect(() => {
    let cancelled = false
    setTopicsError(null)
    getDiscoverTopics()
      .then((data) => {
        if (cancelled) return
        setTopics(data)
        setActiveTopic((prev) => {
          if (prev && data.some((topic) => topic.id === prev)) return prev
          return data[0]?.id ?? ''
        })
      })
      .catch((err: unknown) => {
        if (cancelled) return
        setTopicsError(err instanceof Error ? err.message : 'Не удалось загрузить темы.')
        setTopics([])
      })
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [topicsTick])

  const fetchBatch = async (topic: string) => {
    if (!topic) return
    const requestId = ++requestRef.current
    setBatch({ kind: 'loading' })
    setOpenError(null)
    try {
      const data = await getDiscoverArticles(topic)
      if (requestRef.current !== requestId) return
      setBatch({ kind: 'ready', articles: data.articles, exhausted: data.exhausted })
    } catch (err) {
      if (requestRef.current !== requestId) return
      setBatch({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Не удалось загрузить статьи.',
      })
    }
  }

  useEffect(() => {
    if (activeTopic) void fetchBatch(activeTopic)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTopic])

  const retryTopics = () => {
    setTopics(null)
    setTopicsTick((n) => n + 1)
  }

  const chooseTopic = (topicId: string) => {
    if (openingUrl || topicId === activeTopic) return
    setActiveTopic(topicId)
  }

  const openArticle = async (article: DiscoverArticle) => {
    if (openingUrl || !activeTopic) return
    setOpeningUrl(article.url)
    setOpenError(null)
    try {
      const saved = await openDiscoverArticle({ url: article.url, topic: activeTopic })
      navigate(`reader/${saved.id}`)
    } catch (err) {
      setOpenError(err instanceof Error ? err.message : 'Не удалось открыть статью. Попробуй ещё раз.')
      setOpeningUrl(null)
    }
  }

  return (
    <>
      <PageHeader
        title="Что почитать"
        description="Свежие чешские статьи по выбранной теме — с оценкой объёма и сложности."
      />

      {topics === null ? (
        <>
          <div className="flex flex-wrap gap-2" aria-hidden="true">
            {[0, 1, 2, 3].map((n) => (
              <div key={n} className="h-9 w-28 animate-pulse rounded-xl bg-white dark:bg-stone-900 ring-1 ring-stone-200/80 dark:ring-stone-800" />
            ))}
          </div>
          <ul className="mt-5 space-y-3">
            {[0, 1, 2].map((n) => (
              <ArticleSkeleton key={n} />
            ))}
          </ul>
        </>
      ) : topicsError ? (
        <section className="rounded-2xl bg-red-50 dark:bg-red-950/40 px-5 py-5 ring-1 ring-red-100 dark:ring-red-900/70">
          <p className="text-sm font-medium text-red-800 dark:text-red-300">Не удалось загрузить темы</p>
          <p className="mt-1 text-sm leading-relaxed text-red-700 dark:text-red-300">{topicsError}</p>
          <button
            type="button"
            onClick={retryTopics}
            className="mt-3 inline-flex items-center gap-2 rounded-xl bg-white dark:bg-stone-900 px-3.5 py-2 text-sm font-medium text-red-700 dark:text-red-300 ring-1 ring-red-200 dark:ring-red-900/70 transition-colors hover:bg-red-100 dark:hover:bg-red-950/60"
          >
            <RefreshCw className="size-4" />
            Повторить
          </button>
        </section>
      ) : topics.length === 0 ? (
        <section className="rounded-2xl border border-dashed border-stone-300 dark:border-stone-700 bg-white/60 dark:bg-stone-900/60 px-6 py-12 text-center">
          <div className="mx-auto grid size-12 place-items-center rounded-2xl bg-white dark:bg-stone-900 text-[#11457e] dark:text-sky-300 shadow-sm ring-1 ring-stone-200 dark:ring-stone-700">
            <Compass className="size-6" strokeWidth={1.8} />
          </div>
          <h2 className="mt-4 text-base font-semibold text-stone-900 dark:text-stone-100">Темы пока не настроены</h2>
          <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-stone-500 dark:text-stone-400">
            Проверь конфигурацию лент на сервере и попробуй обновить страницу.
          </p>
        </section>
      ) : (
        <>
          <div
            className="flex flex-wrap gap-2"
            role="group"
            aria-label="Темы статей"
          >
            {topics.map((topic) => {
              const active = topic.id === activeTopic
              return (
                <button
                  key={topic.id}
                  type="button"
                  aria-pressed={active}
                  disabled={openingUrl !== null}
                  onClick={() => chooseTopic(topic.id)}
                  className={[
                    'rounded-xl px-3.5 py-2 text-sm font-medium transition-colors disabled:cursor-default disabled:opacity-60',
                    active
                      ? 'bg-[#11457e] dark:bg-sky-700 text-white shadow-sm'
                      : 'bg-white dark:bg-stone-900 text-stone-600 dark:text-stone-300 ring-1 ring-stone-200 dark:ring-stone-700 hover:bg-stone-50 dark:hover:bg-stone-800/60 hover:text-stone-900 dark:hover:text-stone-100',
                  ].join(' ')}
                >
                  {topic.label}
                </button>
              )
            })}
          </div>
          <p className="mt-3 text-xs leading-relaxed text-stone-500 dark:text-stone-400">
            Три свежие статьи из разных источников. Незнакомые слова считаются офлайн по леммам из твоего
            кармана.
          </p>

          {openError && (
            <p
              role="alert"
              className="mt-4 rounded-xl bg-red-50 dark:bg-red-950/40 px-4 py-3 text-sm leading-relaxed text-red-700 dark:text-red-300 ring-1 ring-red-100 dark:ring-red-900/70"
            >
              {openError}
            </p>
          )}

          {batch.kind === 'loading' ? (
            <ul className="mt-5 space-y-3" aria-label="Загружаю статьи">
              {[0, 1, 2].map((n) => (
                <ArticleSkeleton key={n} />
              ))}
            </ul>
          ) : batch.kind === 'error' ? (
            <section className="mt-5 rounded-2xl bg-red-50 dark:bg-red-950/40 px-5 py-5 ring-1 ring-red-100 dark:ring-red-900/70">
              <p className="text-sm font-medium text-red-800 dark:text-red-300">Не удалось подобрать статьи</p>
              <p className="mt-1 text-sm leading-relaxed text-red-700 dark:text-red-300">{batch.message}</p>
              <button
                type="button"
                onClick={() => void fetchBatch(activeTopic)}
                className="mt-3 inline-flex items-center gap-2 rounded-xl bg-white dark:bg-stone-900 px-3.5 py-2 text-sm font-medium text-red-700 dark:text-red-300 ring-1 ring-red-200 dark:ring-red-900/70 transition-colors hover:bg-red-100 dark:hover:bg-red-950/60"
              >
                <RefreshCw className="size-4" />
                Повторить
              </button>
            </section>
          ) : (
            <>
              {batch.articles.length === 0 ? (
                <section className="mt-5 rounded-2xl border border-dashed border-stone-300 dark:border-stone-700 bg-white/60 dark:bg-stone-900/60 px-6 py-10 text-center">
                  <div className="mx-auto grid size-12 place-items-center rounded-2xl bg-white dark:bg-stone-900 text-[#11457e] dark:text-sky-300 shadow-sm ring-1 ring-stone-200 dark:ring-stone-700">
                    <Compass className="size-6" strokeWidth={1.8} />
                  </div>
                  <h2 className="mt-4 text-base font-semibold text-stone-900 dark:text-stone-100">
                    Свежие варианты по теме закончились
                  </h2>
                  <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-stone-500 dark:text-stone-400">
                    Всё, что нашлось в лентах, уже было показано или добавлено в библиотеку. Попробуй другую
                    тему или загляни позже — ленты обновляются.
                  </p>
                </section>
              ) : (
                <>
                  <ul className="mt-5 space-y-3">
                    {batch.articles.map((article) => {
                      const opening = openingUrl === article.url
                      return (
                        <li key={article.url}>
                          <button
                            type="button"
                            onClick={() => void openArticle(article)}
                            disabled={openingUrl !== null}
                            className="group w-full rounded-2xl bg-white dark:bg-stone-900 p-5 text-left shadow-sm ring-1 ring-stone-200/80 dark:ring-stone-800 transition-all hover:-translate-y-0.5 hover:shadow-md hover:ring-stone-300 dark:hover:ring-stone-700 disabled:cursor-default disabled:opacity-70 disabled:hover:translate-y-0 disabled:hover:shadow-sm sm:p-6"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                              <span className="rounded-md bg-[#11457e]/10 dark:bg-sky-400/10 px-2 py-0.5 font-medium text-[#11457e] dark:text-sky-300">
                                {article.source}
                              </span>
                              {article.published_at && (
                                <span className="text-stone-400 dark:text-stone-500">{formatPublished(article.published_at)}</span>
                              )}
                            </div>
                            <h2 className="mt-2.5 text-[17px] font-semibold leading-snug text-stone-900 dark:text-stone-100 transition-colors group-hover:text-[#11457e] dark:group-hover:text-sky-300 sm:text-lg">
                              {article.title}
                            </h2>
                            {article.excerpt && (
                              <p className="mt-2 line-clamp-3 text-sm leading-relaxed text-stone-600 dark:text-stone-300">
                                {article.excerpt}
                              </p>
                            )}
                            <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                              <span className="inline-flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-stone-500 dark:text-stone-400">
                                <span>{formatWords(article.word_count)}</span>
                                <span className="text-stone-300 dark:text-stone-600">·</span>
                                <span>{article.unknown_count} незнакомых</span>
                              </span>
                              <span className="inline-flex items-center gap-1.5 rounded-xl bg-[#11457e] dark:bg-sky-700 px-3 py-1.5 text-sm font-medium text-white shadow-sm transition-colors group-hover:bg-[#0d3764] dark:group-hover:bg-sky-600">
                                {opening ? (
                                  <LoaderCircle className="size-4 animate-spin" />
                                ) : null}
                                {opening ? 'Открываю…' : 'Читать'}
                                {!opening && <ArrowRight className="size-4" />}
                              </span>
                            </div>
                          </button>
                        </li>
                      )
                    })}
                  </ul>
                  {batch.exhausted && (
                    <p className="mt-3 text-xs text-stone-500 dark:text-stone-400">
                      Это все свежие статьи, которые удалось найти по теме.
                    </p>
                  )}
                </>
              )}

              <div className="mt-5 flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={() => void fetchBatch(activeTopic)}
                  disabled={openingUrl !== null}
                  className="inline-flex items-center gap-2 rounded-xl border border-stone-200 dark:border-stone-700 bg-white dark:bg-stone-900 px-4 py-2.5 text-sm font-medium text-stone-700 dark:text-stone-300 shadow-sm transition-colors hover:bg-stone-50 dark:hover:bg-stone-800/60 disabled:cursor-default disabled:opacity-60"
                >
                  <RefreshCw className="size-4" />
                  Другие варианты
                </button>
                <span className="text-xs text-stone-500 dark:text-stone-400">
                  Показанные и добавленные статьи не повторяются.
                </span>
              </div>
            </>
          )}
        </>
      )}
    </>
  )
}

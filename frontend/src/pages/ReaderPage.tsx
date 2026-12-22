import { Fragment, useEffect, useRef, useState } from 'react'
import {
  ArrowLeft,
  CheckCircle2,
  Languages,
  LoaderCircle,
  RefreshCw,
  Sparkles,
  Square,
  Volume2,
  Wallet,
  X,
} from 'lucide-react'
import { StatusBadge } from '../components/StatusBadge'
import { WordToken } from '../components/WordToken'
import {
  ApiError,
  addPocketItem,
  finishText,
  getSettings,
  logPhraseTranslate,
  logWordLookup,
  openText,
  translatePhraseLlm,
  updatePocketItem,
  updateTextPosition,
  type PhraseTranslation,
  type PocketCreatePayload,
  type PocketItem,
  type PocketRef,
  type PocketStatus,
  type TextDetail,
  type Token,
} from '../lib/api'
import { formatDate, formatWords } from '../lib/format'
import { navigate } from '../lib/router'
import { speakCzech, stopSpeaking, ttsSupported } from '../lib/tts'

type PhraseState =
  | { kind: 'loading' }
  | { kind: 'ready'; data: PhraseTranslation }
  | { kind: 'error'; message: string }

const SENTENCE_END = /[.!?…]+$/
const CLOSING = /^[»"“”')\]]+$/

/** Czech sentence around a token, used as LLM context for the word card. */
function sentenceAround(paragraph: Token[], index: number): string {
  let start = index
  while (start > 0) {
    const prev = paragraph[start - 1]
    if (SENTENCE_END.test(prev.form)) break
    if (CLOSING.test(prev.form) && start >= 2 && SENTENCE_END.test(paragraph[start - 2].form)) break
    start--
  }
  let end = index
  while (end < paragraph.length - 1 && !SENTENCE_END.test(paragraph[end].form)) end++
  while (end + 1 < paragraph.length && CLOSING.test(paragraph[end + 1].form)) end++
  let result = ''
  for (let i = start; i <= end; i++) {
    result += paragraph[i].form
    if (paragraph[i].space && i < end) result += ' '
  }
  result = result.replace(/\s+/g, ' ').trim()
  return result.length > 600 ? `${result.slice(0, 600).trimEnd()}…` : result
}

/** Full paragraph text around the selection, used as phrase context in the pocket. */
function paragraphContext(node: Node | null, container: HTMLElement): string {
  const element = node instanceof Element ? node : node?.parentElement
  const paragraph = element?.closest('p')
  if (!paragraph || !container.contains(paragraph)) return ''
  const text = (paragraph.textContent || '').replace(/\s+/g, ' ').trim()
  return text.length > 600 ? `${text.slice(0, 600).trimEnd()}…` : text
}

function BackToLibrary() {
  return (
    <button
      type="button"
      onClick={() => navigate('library')}
      className="mb-5 inline-flex items-center gap-1.5 text-sm font-medium text-stone-500 dark:text-stone-400 transition-colors hover:text-stone-900 dark:hover:text-stone-100"
    >
      <ArrowLeft className="size-4" />К библиотеке
    </button>
  )
}

export function ReaderPage({ id }: { id: string }) {
  const [detail, setDetail] = useState<TextDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<{ notFound: boolean; message: string } | null>(null)
  const [retryTick, setRetryTick] = useState(0)

  const [activeTokenIndex, setActiveTokenIndex] = useState<number | null>(null)
  const [lookedUp, setLookedUp] = useState<Set<string>>(new Set())
  const [pocketByLemma, setPocketByLemma] = useState<Record<string, PocketRef>>({})
  const [voiceURI, setVoiceURI] = useState<string | undefined>(undefined)
  const [textSpeaking, setTextSpeaking] = useState(false)

  const [selection, setSelection] = useState<string | null>(null)
  const [selectionContext, setSelectionContext] = useState('')
  const [selectionError, setSelectionError] = useState<string | null>(null)
  const [phraseBusy, setPhraseBusy] = useState(false)
  const [phraseAddBusy, setPhraseAddBusy] = useState(false)
  const [phraseAdded, setPhraseAdded] = useState(false)
  const [phraseResult, setPhraseResult] = useState<string | null>(null)
  const [phraseState, setPhraseState] = useState<PhraseState>({ kind: 'loading' })
  const [phrasePocketBusy, setPhrasePocketBusy] = useState(false)
  const [phrasePocketAdded, setPhrasePocketAdded] = useState(false)
  const [phrasePocketError, setPhrasePocketError] = useState<string | null>(null)

  const [finishing, setFinishing] = useState(false)
  const [finishError, setFinishError] = useState<string | null>(null)

  const canSpeak = ttsSupported()
  const textRef = useRef<HTMLDivElement>(null)
  const lastSavedRef = useRef(0)
  const phraseRequestRef = useRef(0)

  // Open the text (marks it as "reading" and logs text_opened on the server).
  useEffect(() => {
    const numericId = Number(id)
    if (!Number.isInteger(numericId) || numericId <= 0) {
      setDetail(null)
      setLoading(false)
      setLoadError({ notFound: true, message: 'Текст не найден.' })
      return
    }
    let cancelled = false
    setLoading(true)
    setLoadError(null)
    setDetail(null)
    stopSpeaking()
    setTextSpeaking(false)
    setActiveTokenIndex(null)
    setSelection(null)
    setSelectionContext('')
    setSelectionError(null)
    setPhraseAdded(false)
    setPhraseAddBusy(false)
    phraseRequestRef.current += 1
    setPhraseResult(null)
    setPhraseState({ kind: 'loading' })
    setPhrasePocketAdded(false)
    setPhrasePocketError(null)
    setPocketByLemma({})
    setFinishError(null)

    openText(numericId)
      .then((data) => {
        if (cancelled) return
        setDetail(data)
        setLookedUp(new Set(data.looked_up))
        const initialPocket: Record<string, PocketRef> = {}
        for (const item of data.pocket ?? []) {
          if (item.kind !== 'word') continue
          const key = (item.lemma || item.text).toLowerCase()
          if (!initialPocket[key]) initialPocket[key] = item
        }
        setPocketByLemma(initialPocket)
        lastSavedRef.current = data.last_position
        setLoading(false)
      })
      .catch((err: unknown) => {
        if (cancelled) return
        const notFound = err instanceof ApiError && err.status === 404
        setLoadError({
          notFound,
          message: err instanceof Error ? err.message : 'Не удалось открыть текст.',
        })
        setLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [id, retryTick])

  // Stop reading aloud when leaving the reader.
  useEffect(() => {
    return () => {
      stopSpeaking()
    }
  }, [])

  // Preferred Czech voice from Settings (falls back to the browser default).
  useEffect(() => {
    let cancelled = false
    getSettings()
      .then((settings) => {
        if (!cancelled) setVoiceURI(settings.tts_voice || undefined)
      })
      .catch(() => {
        // pronunciation falls back to the default Czech voice
      })
    return () => {
      cancelled = true
    }
  }, [])

  // Restore the saved reading position once the text is on screen.
  useEffect(() => {
    if (!detail) return
    const pct = detail.last_position
    const restore = pct > 5 && pct < 95 && detail.status !== 'new'
    const frame = window.requestAnimationFrame(() => {
      if (restore) {
        const max = document.documentElement.scrollHeight - window.innerHeight
        window.scrollTo({ top: max > 0 ? (max * pct) / 100 : 0 })
      } else {
        window.scrollTo(0, 0)
      }
    })
    return () => window.cancelAnimationFrame(frame)
    // Only when another text is opened; later status changes must not move the scroll.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [detail?.id])

  // Save reading progress (percent of scroll) while the text is not finished.
  useEffect(() => {
    if (!detail || detail.status === 'finished') return
    const textId = detail.id
    let timer: number | null = null
    const onScroll = () => {
      if (timer !== null) return
      timer = window.setTimeout(() => {
        timer = null
        const max = document.documentElement.scrollHeight - window.innerHeight
        const pct = max <= 0 ? 100 : Math.min(100, Math.max(0, Math.round((window.scrollY / max) * 100)))
        if (pct === lastSavedRef.current) return
        lastSavedRef.current = pct
        updateTextPosition(textId, pct).catch(() => {
          // progress saving is best-effort and must not interrupt reading
        })
      }, 700)
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => {
      window.removeEventListener('scroll', onScroll)
      if (timer !== null) window.clearTimeout(timer)
    }
  }, [detail?.id, detail?.status])

  // Close the phrase modal with Escape.
  useEffect(() => {
    if (!phraseResult) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        phraseRequestRef.current += 1
        setPhraseResult(null)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [phraseResult])

  const handleWordOpen = (token: Token) => {
    if (!detail) return
    setActiveTokenIndex(token.i)
    setSelection(null)
    setSelectionContext('')
    setSelectionError(null)
    setPhraseAdded(false)
    setLookedUp((prev) => {
      if (prev.has(token.lemma)) return prev
      const next = new Set(prev)
      next.add(token.lemma)
      return next
    })
    logWordLookup({ text_id: detail.id, lemma: token.lemma, form: token.form }).catch(() => {
      // event logging is best-effort
    })
  }

  const readSelection = () => {
    const sel = window.getSelection()
    const container = textRef.current
    if (!sel || sel.isCollapsed || !container || !sel.anchorNode || !sel.focusNode) return
    if (!container.contains(sel.anchorNode) || !container.contains(sel.focusNode)) return
    let text = sel.toString().replace(/\s+/g, ' ').trim()
    if (!text) return
    if (text.length > 400) text = `${text.slice(0, 400).trimEnd()}…`
    setSelection(text)
    setSelectionContext(paragraphContext(sel.anchorNode, container) || text)
    setPhraseAdded(false)
    setSelectionError(null)
    setActiveTokenIndex(null)
  }

  const dismissSelection = () => {
    setSelection(null)
    setSelectionContext('')
    setPhraseAdded(false)
    setSelectionError(null)
    window.getSelection()?.removeAllRanges()
  }

  const handlePocketAdd = async (payload: PocketCreatePayload): Promise<PocketItem> => {
    if (!detail) throw new Error('Текст ещё не загружен.')
    const item = await addPocketItem({ ...payload, source_text_id: detail.id })
    if (item.kind === 'word') {
      const key = (item.lemma || item.text).toLowerCase()
      setPocketByLemma((prev) => ({
        ...prev,
        [key]: { id: item.id, kind: item.kind, text: item.text, lemma: item.lemma, status: item.status },
      }))
    }
    return item
  }

  const handlePocketStatus = async (id: number, status: PocketStatus): Promise<PocketItem> => {
    const updated = await updatePocketItem(id, { status })
    setPocketByLemma((prev) => {
      const next: Record<string, PocketRef> = {}
      for (const [key, value] of Object.entries(prev)) {
        next[key] =
          value.id === updated.id
            ? { id: updated.id, kind: updated.kind, text: updated.text, lemma: updated.lemma, status: updated.status }
            : value
      }
      return next
    })
    return updated
  }

  const handleAddPhraseFromBar = async () => {
    if (!detail || !selection || phraseAddBusy || phraseAdded) return
    setPhraseAddBusy(true)
    setSelectionError(null)
    try {
      await handlePocketAdd({
        kind: 'phrase',
        text: selection,
        context: selectionContext || selection,
      })
      setPhraseAdded(true)
    } catch (err) {
      setSelectionError(err instanceof Error ? err.message : 'Не удалось добавить фразу в карман.')
    } finally {
      setPhraseAddBusy(false)
    }
  }

  const handleAddPhraseFromModal = async () => {
    if (!detail || !phraseResult || phrasePocketBusy || phrasePocketAdded) return
    setPhrasePocketBusy(true)
    setPhrasePocketError(null)
    const ready = phraseState.kind === 'ready' ? phraseState.data : null
    try {
      await handlePocketAdd({
        kind: 'phrase',
        text: phraseResult,
        context: selectionContext || phraseResult,
        ...(ready?.translation ? { translation: ready.translation } : {}),
        ...(ready?.note ? { note: ready.note } : {}),
      })
      setPhrasePocketAdded(true)
    } catch (err) {
      setPhrasePocketError(err instanceof Error ? err.message : 'Не удалось добавить фразу в карман.')
    } finally {
      setPhrasePocketBusy(false)
    }
  }

  const requestPhraseTranslation = async (text: string) => {
    const requestId = ++phraseRequestRef.current
    setPhraseState({ kind: 'loading' })
    try {
      const data = await translatePhraseLlm(text)
      if (phraseRequestRef.current === requestId) setPhraseState({ kind: 'ready', data })
    } catch (err) {
      if (phraseRequestRef.current === requestId) {
        setPhraseState({
          kind: 'error',
          message: err instanceof Error ? err.message : 'Не удалось перевести фразу.',
        })
      }
    }
  }

  const closePhraseModal = () => {
    phraseRequestRef.current += 1
    setPhraseResult(null)
    setPhraseState({ kind: 'loading' })
    setPhrasePocketAdded(false)
    setPhrasePocketError(null)
  }

  const handlePhraseTranslate = async () => {
    if (!detail || !selection || phraseBusy) return
    setPhraseBusy(true)
    setSelectionError(null)
    setPhrasePocketAdded(false)
    setPhrasePocketError(null)
    const phrase = selection
    try {
      await logPhraseTranslate({ text_id: detail.id, text: phrase })
      setPhraseResult(phrase)
      setSelection(null)
      window.getSelection()?.removeAllRanges()
      void requestPhraseTranslation(phrase)
    } catch (err) {
      setSelectionError(err instanceof Error ? err.message : 'Не удалось отправить фразу.')
    } finally {
      setPhraseBusy(false)
    }
  }

  const handleSpeakText = () => {
    if (!detail) return
    if (textSpeaking) {
      stopSpeaking()
      setTextSpeaking(false)
      return
    }
    const started = speakCzech(detail.content, voiceURI, () => setTextSpeaking(false))
    setTextSpeaking(started)
  }

  const handleFinish = async () => {
    if (!detail || finishing) return
    setFinishing(true)
    setFinishError(null)
    try {
      const updated = await finishText(detail.id)
      setDetail((prev) => (prev ? { ...prev, ...updated } : prev))
      lastSavedRef.current = 100
      setActiveTokenIndex(null)
    } catch (err) {
      setFinishError(err instanceof Error ? err.message : 'Не удалось отметить текст.')
    } finally {
      setFinishing(false)
    }
  }

  if (loading) {
    return (
      <>
        <BackToLibrary />
        <div className="rounded-2xl bg-white dark:bg-stone-900 p-10 text-center text-sm text-stone-500 dark:text-stone-400 shadow-sm ring-1 ring-stone-200/80 dark:ring-stone-800">
          <LoaderCircle className="mx-auto mb-3 size-5 animate-spin text-[#11457e] dark:text-sky-300" />
          Открываю текст и готовлю разбор…
        </div>
      </>
    )
  }

  if (loadError || !detail) {
    const notFound = loadError?.notFound ?? true
    return (
      <>
        <BackToLibrary />
        <div className="rounded-2xl bg-white dark:bg-stone-900 p-8 text-center shadow-sm ring-1 ring-stone-200/80 dark:ring-stone-800">
          <p className="text-base font-medium text-stone-900 dark:text-stone-100">
            {notFound ? 'Текст не найден' : 'Не удалось открыть текст'}
          </p>
          <p className="mt-1 text-sm leading-relaxed text-stone-500 dark:text-stone-400">
            {loadError?.message}
            {notFound ? ' Возможно, он удалён из библиотеки.' : ''}
          </p>
          <div className="mt-5 flex flex-wrap justify-center gap-2">
            {!notFound && (
              <button
                type="button"
                onClick={() => setRetryTick((n) => n + 1)}
                className="inline-flex items-center gap-2 rounded-xl border border-stone-200 dark:border-stone-700 bg-white dark:bg-stone-900 px-4 py-2 text-sm font-medium text-stone-700 dark:text-stone-300 transition-colors hover:bg-stone-50 dark:hover:bg-stone-800/60"
              >
                Повторить
              </button>
            )}
            <button
              type="button"
              onClick={() => navigate('library')}
              className="inline-flex items-center gap-2 rounded-xl bg-[#11457e] dark:bg-sky-700 px-4 py-2 text-sm font-medium text-white shadow-sm transition-colors hover:bg-[#0d3764] dark:hover:bg-sky-600"
            >
              К библиотеке
            </button>
          </div>
        </div>
      </>
    )
  }

  const finished = detail.status === 'finished'
  const paragraphs = detail.analysis.paragraphs ?? []

  return (
    <>
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <BackToLibrary />
        <StatusBadge status={detail.status} />
      </div>

      <header className="mb-6">
        <h1 className="text-2xl font-semibold tracking-tight text-stone-900 dark:text-stone-100 sm:text-3xl">{detail.title}</h1>
        <p className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-stone-500 dark:text-stone-400">
          <span>{formatWords(detail.word_count)}</span>
          {detail.source && (
            <>
              <span className="text-stone-300 dark:text-stone-600">·</span>
              <span>{detail.source}</span>
            </>
          )}
          {detail.url && (
            <>
              <span className="text-stone-300 dark:text-stone-600">·</span>
              <a
                href={detail.url}
                target="_blank"
                rel="noreferrer"
                className="text-[#11457e] dark:text-sky-300 hover:underline"
              >
                открыть источник
              </a>
            </>
          )}
          {finished && detail.finished_at && (
            <>
              <span className="text-stone-300 dark:text-stone-600">·</span>
              <span>дочитан {formatDate(detail.finished_at)}</span>
            </>
          )}
        </p>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={handleSpeakText}
            disabled={!canSpeak}
            title={
              canSpeak
                ? textSpeaking
                  ? 'Остановить чтение текста'
                  : 'Прочитать весь текст вслух'
                : 'Озвучка недоступна в этом браузере'
            }
            className={[
              'inline-flex items-center gap-2 rounded-xl border px-3.5 py-2 text-sm font-medium shadow-sm transition-colors disabled:cursor-not-allowed disabled:opacity-50',
              textSpeaking
                ? 'border-[#11457e]/30 dark:border-sky-500/40 bg-[#11457e]/10 dark:bg-sky-400/10 text-[#11457e] dark:text-sky-300 hover:bg-[#11457e]/15 dark:hover:bg-sky-500/15'
                : 'border-stone-200 dark:border-stone-700 bg-white dark:bg-stone-900 text-stone-700 dark:text-stone-300 hover:bg-stone-50 dark:hover:bg-stone-800/60',
            ].join(' ')}
          >
            {textSpeaking ? (
              <Square className="size-3.5 fill-current" />
            ) : (
              <Volume2 className="size-4" />
            )}
            {textSpeaking ? 'Остановить озвучку' : 'Озвучить текст'}
          </button>
          <span className="text-xs text-stone-500 dark:text-stone-400">Клик по слову — перевод, морфология и озвучка.</span>
        </div>
        <div className="mt-2.5 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-stone-500 dark:text-stone-400">
          <span className="inline-flex items-center gap-1.5">
            <span className="font-medium text-amber-700 underline decoration-amber-500 decoration-dotted decoration-2 underline-offset-[5px] dark:text-amber-300 dark:decoration-amber-400">
              смотрел
            </span>
            — уже открывал
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="font-medium text-[#11457e] underline decoration-[#11457e] decoration-2 underline-offset-[5px] dark:text-sky-300 dark:decoration-sky-400">
              в кармане
            </span>
            — учу
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="font-medium text-emerald-700 underline decoration-emerald-600 decoration-2 underline-offset-[5px] dark:text-emerald-300 dark:decoration-emerald-400">
              знаю
            </span>
            — отметил знакомым
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="font-medium text-stone-700 dark:text-stone-300">незнакомое</span>— ещё не открывал
          </span>
        </div>
      </header>

      <article className="rounded-2xl bg-white dark:bg-stone-900 px-5 py-7 shadow-sm ring-1 ring-stone-200/80 dark:ring-stone-800 sm:px-9 sm:py-10">
        <div
          ref={textRef}
          onMouseUp={() => window.setTimeout(readSelection, 0)}
          onKeyUp={() => window.setTimeout(readSelection, 0)}
          className="select-text font-serif text-[19px] leading-[1.85] text-stone-800 dark:text-stone-200 sm:text-[20px]"
        >
          {paragraphs.map((paragraph, pIndex) => (
            <p key={pIndex} className="mb-5 last:mb-0">
              {paragraph.map((token, tokenIndex) => (
                <Fragment key={token.i}>
                  {token.word ? (
                    <WordToken
                      token={token}
                      context={sentenceAround(paragraph, tokenIndex)}
                      open={activeTokenIndex === token.i}
                      lookedUp={lookedUp.has(token.lemma)}
                      pocketItem={pocketByLemma[token.lemma.toLowerCase()] ?? null}
                      voiceURI={voiceURI}
                      canSpeak={canSpeak}
                      onOpen={handleWordOpen}
                      onClose={() => setActiveTokenIndex(null)}
                      onAddToPocket={handlePocketAdd}
                      onChangePocketStatus={handlePocketStatus}
                    />
                  ) : (
                    <span className="text-stone-500 dark:text-stone-400">{token.form}</span>
                  )}
                  {token.space ? ' ' : null}
                </Fragment>
              ))}
            </p>
          ))}
        </div>
      </article>

      <section className="mt-8">
        {finished ? (
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-emerald-50 dark:bg-emerald-950/40 px-5 py-4 ring-1 ring-emerald-200 dark:ring-emerald-900/70">
            <div className="flex items-start gap-3">
              <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-emerald-600" />
              <div>
                <p className="text-sm font-semibold text-emerald-900 dark:text-emerald-200">Текст дочитан</p>
                <p className="mt-0.5 text-sm leading-relaxed text-emerald-800/80 dark:text-emerald-300/80">
                  {detail.finished_at ? `Отмечен ${formatDate(detail.finished_at)}. ` : ''}
                  Он уже в статистике и в библиотеке со статусом «прочитан».
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => navigate('library')}
              className="inline-flex items-center gap-2 rounded-xl bg-white dark:bg-stone-900 px-3.5 py-2 text-sm font-medium text-emerald-800 dark:text-emerald-300 ring-1 ring-emerald-200 dark:ring-emerald-900/70 transition-colors hover:bg-emerald-100 dark:hover:bg-emerald-900/50"
            >
              В библиотеку
            </button>
          </div>
        ) : (
          <div className="rounded-2xl bg-white dark:bg-stone-900 px-5 py-5 shadow-sm ring-1 ring-stone-200/80 dark:ring-stone-800 sm:px-6">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <h2 className="text-sm font-semibold text-stone-900 dark:text-stone-100">Дочитал до конца?</h2>
                <p className="mt-1 text-sm leading-relaxed text-stone-500 dark:text-stone-400">
                  Отметь текст — он попадёт в статистику и получит статус «прочитан». Понятность
                  посчитается по открытым словам: всё, что ты не смотрел и чего нет в кармане, считается
                  знакомым.
                </p>
              </div>
              <button
                type="button"
                onClick={handleFinish}
                disabled={finishing}
                className="inline-flex items-center gap-2 rounded-xl bg-[#11457e] dark:bg-sky-700 px-4 py-2.5 text-sm font-medium text-white shadow-sm transition-colors hover:bg-[#0d3764] dark:hover:bg-sky-600 disabled:cursor-default disabled:opacity-70"
              >
                {finishing ? (
                  <LoaderCircle className="size-4 animate-spin" />
                ) : (
                  <CheckCircle2 className="size-4" />
                )}
                Дочитал — в статистику
              </button>
            </div>
            {finishError && (
              <p role="alert" className="mt-3 text-sm text-red-600 dark:text-red-400">
                {finishError}
              </p>
            )}
          </div>
        )}
      </section>

      {selection && !phraseResult && (
        <div className="pointer-events-none fixed inset-x-0 bottom-5 z-40 flex justify-center px-4">
          <div className="pointer-events-auto flex max-w-full flex-wrap items-center justify-center gap-2 rounded-2xl bg-stone-900 px-4 py-3 text-sm text-white shadow-2xl dark:bg-stone-800 dark:ring-1 dark:ring-stone-700">
            <span className="hidden max-w-[16rem] truncate text-stone-300 sm:inline" title={selection}>
              «{selection}»
            </span>
            <button
              type="button"
              onClick={handlePhraseTranslate}
              disabled={phraseBusy}
              className="inline-flex items-center gap-1.5 rounded-xl bg-white px-3 py-1.5 font-medium text-stone-900 transition-colors hover:bg-stone-100 disabled:opacity-60"
            >
              {phraseBusy ? (
                <LoaderCircle className="size-4 animate-spin" />
              ) : (
                <Languages className="size-4" />
              )}
              Перевести фразу
            </button>
            <button
              type="button"
              onClick={() => speakCzech(selection, voiceURI)}
              disabled={!canSpeak}
              title={canSpeak ? 'Произнести выделенное' : 'Озвучка недоступна в этом браузере'}
              className="inline-flex items-center gap-1.5 rounded-xl bg-white/10 px-3 py-1.5 font-medium text-white transition-colors hover:bg-white/20 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Volume2 className="size-4" />
              Озвучить
            </button>
            <button
              type="button"
              onClick={() => void handleAddPhraseFromBar()}
              disabled={phraseAddBusy || phraseAdded}
              className={[
                'inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 font-medium transition-colors disabled:cursor-default',
                phraseAdded
                  ? 'bg-emerald-500/20 text-emerald-200'
                  : 'bg-white/10 text-white hover:bg-white/20 disabled:opacity-60',
              ].join(' ')}
            >
              {phraseAddBusy ? (
                <LoaderCircle className="size-4 animate-spin" />
              ) : phraseAdded ? (
                <CheckCircle2 className="size-4" />
              ) : (
                <Wallet className="size-4" />
              )}
              {phraseAdded ? 'В кармане' : 'В карман'}
            </button>
            <button
              type="button"
              aria-label="Скрыть"
              title="Скрыть"
              onClick={dismissSelection}
              className="grid size-8 place-items-center rounded-xl text-stone-400 transition-colors hover:bg-white/10 hover:text-white"
            >
              <X className="size-4" />
            </button>
            {selectionError && (
              <span role="alert" className="w-full text-center text-xs text-red-300 sm:w-auto">
                {selectionError}
              </span>
            )}
          </div>
        </div>
      )}

      {phraseResult && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Фраза"
          className="fixed inset-0 z-50 flex items-center justify-center bg-stone-900/40 p-4"
          onClick={closePhraseModal}
        >
          <div
            className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-2xl ring-1 ring-stone-200 dark:bg-stone-900 dark:ring-stone-700"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-4">
              <h2 className="text-base font-semibold text-stone-900 dark:text-stone-100">Фраза</h2>
              <button
                type="button"
                aria-label="Закрыть"
                onClick={closePhraseModal}
                className="grid size-8 shrink-0 place-items-center rounded-xl text-stone-400 dark:text-stone-500 transition-colors hover:bg-stone-100 dark:hover:bg-stone-800 hover:text-stone-700 dark:hover:text-stone-200"
              >
                <X className="size-[18px]" />
              </button>
            </div>
            <div className="mt-3 flex items-start justify-between gap-3">
              <p className="min-w-0 font-serif text-lg leading-relaxed text-stone-800 dark:text-stone-200">«{phraseResult}»</p>
              <button
                type="button"
                onClick={() => speakCzech(phraseResult, voiceURI)}
                disabled={!canSpeak}
                title={canSpeak ? 'Произнести фразу' : 'Озвучка недоступна в этом браузере'}
                aria-label="Произнести фразу"
                className="grid size-9 shrink-0 place-items-center rounded-xl bg-stone-100 dark:bg-stone-800 text-stone-700 dark:text-stone-300 transition-colors hover:bg-stone-200 dark:hover:bg-stone-700 disabled:cursor-not-allowed disabled:opacity-40"
              >
                <Volume2 className="size-[18px]" />
              </button>
            </div>

            <div className="mt-4">
              {phraseState.kind === 'loading' && (
                <div className="flex items-center gap-2 text-sm text-stone-500 dark:text-stone-400">
                  <LoaderCircle className="size-4 animate-spin" />
                  Перевожу фразу…
                </div>
              )}

              {phraseState.kind === 'ready' && (
                <div>
                  <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wide text-stone-400 dark:text-stone-500">
                    <Sparkles className="size-3.5" />
                    Перевод · LLM
                  </div>
                  <p className="mt-1.5 text-[15px] leading-relaxed text-stone-900 dark:text-stone-100">
                    {phraseState.data.translation}
                  </p>
                  {phraseState.data.note && (
                    <p className="mt-2 rounded-xl bg-stone-50 dark:bg-stone-800/60 px-3 py-2 text-sm leading-relaxed text-stone-600 dark:text-stone-300 ring-1 ring-stone-200/70 dark:ring-stone-800">
                      {phraseState.data.note}
                    </p>
                  )}
                </div>
              )}

              {phraseState.kind === 'error' && (
                <div className="rounded-xl border border-dashed border-stone-200 dark:border-stone-700 bg-stone-50/70 dark:bg-stone-800/50 px-4 py-3">
                  <p className="text-sm font-medium text-stone-700 dark:text-stone-300">Перевод недоступен</p>
                  <p className="mt-1 text-xs leading-relaxed text-stone-500 dark:text-stone-400">{phraseState.message}</p>
                  <button
                    type="button"
                    onClick={() => void requestPhraseTranslation(phraseResult)}
                    className="mt-2 inline-flex items-center gap-1.5 text-xs font-medium text-[#11457e] dark:text-sky-300 underline-offset-2 hover:underline"
                  >
                    <RefreshCw className="size-3.5" />
                    Повторить
                  </button>
                </div>
              )}
            </div>

            {phrasePocketError && (
              <p role="alert" className="mt-3 text-sm leading-relaxed text-red-600 dark:text-red-400">
                {phrasePocketError}
              </p>
            )}

            <div className="mt-4 flex flex-wrap justify-end gap-2">
              <button
                type="button"
                onClick={() => void handleAddPhraseFromModal()}
                disabled={phrasePocketBusy || phrasePocketAdded || phraseState.kind === 'loading'}
                className={[
                  'inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-sm font-medium transition-colors disabled:cursor-default disabled:opacity-60',
                  phrasePocketAdded
                    ? 'bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 ring-1 ring-emerald-200 dark:ring-emerald-900/70'
                    : 'border border-stone-200 dark:border-stone-700 bg-white dark:bg-stone-900 text-stone-700 dark:text-stone-300 hover:bg-stone-50 dark:hover:bg-stone-800/60',
                ].join(' ')}
              >
                {phrasePocketBusy ? (
                  <LoaderCircle className="size-4 animate-spin" />
                ) : phrasePocketAdded ? (
                  <CheckCircle2 className="size-4" />
                ) : (
                  <Wallet className="size-4" />
                )}
                {phrasePocketAdded ? 'В кармане' : 'В карман'}
              </button>
              <button
                type="button"
                onClick={closePhraseModal}
                className="inline-flex items-center rounded-xl bg-[#11457e] dark:bg-sky-700 px-4 py-2 text-sm font-medium text-white shadow-sm transition-colors hover:bg-[#0d3764] dark:hover:bg-sky-600"
              >
                Понятно
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}

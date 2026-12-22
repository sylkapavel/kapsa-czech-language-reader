import { useEffect, useState } from 'react'
import * as Popover from '@radix-ui/react-popover'
import { BookOpen, Lightbulb, LoaderCircle, RefreshCw, Sparkles, Volume2, Wallet } from 'lucide-react'
import {
  lookupDictionary,
  translateWordLlm,
  type DictionaryLookup,
  type PocketCreatePayload,
  type PocketItem,
  type PocketRef,
  type PocketStatus,
  type Token,
  type WordTranslation,
} from '../lib/api'
import { speakCzech } from '../lib/tts'

type DictState =
  | { kind: 'loading' }
  | { kind: 'ready'; data: DictionaryLookup }
  | { kind: 'error' }

type LlmState =
  | { kind: 'loading' }
  | { kind: 'ready'; data: WordTranslation }
  | { kind: 'error'; message: string }

type CardProps = {
  token: Token
  context: string
  lookedUp: boolean
  pocketItem: PocketRef | null
  voiceURI?: string
  canSpeak: boolean
  onAddToPocket: (payload: PocketCreatePayload) => Promise<PocketItem>
  onChangePocketStatus: (id: number, status: PocketStatus) => Promise<PocketItem>
}

type Props = CardProps & {
  open: boolean
  onOpen: (token: Token) => void
  onClose: () => void
}

function useWordTranslation(token: Token, context: string) {
  const [state, setState] = useState<LlmState>({ kind: 'loading' })
  const [retryTick, setRetryTick] = useState(0)

  useEffect(() => {
    let cancelled = false
    setState({ kind: 'loading' })
    translateWordLlm({
      lemma: token.lemma,
      form: token.form,
      context,
      pos_ru: token.pos_ru,
      labels: token.labels,
    })
      .then((data) => {
        if (!cancelled) setState({ kind: 'ready', data })
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setState({
            kind: 'error',
            message: err instanceof Error ? err.message : 'Не удалось перевести слово.',
          })
        }
      })
    return () => {
      cancelled = true
    }
  }, [token.lemma, token.form, token.pos_ru, token.labels, context, retryTick])

  return { state, retry: () => setRetryTick((n) => n + 1) }
}

function useDictionaryLookup(lemma: string) {
  const [state, setState] = useState<DictState>({ kind: 'loading' })
  const [retryTick, setRetryTick] = useState(0)

  useEffect(() => {
    let cancelled = false
    setState({ kind: 'loading' })
    lookupDictionary(lemma)
      .then((data) => {
        if (!cancelled) setState({ kind: 'ready', data })
      })
      .catch(() => {
        if (!cancelled) setState({ kind: 'error' })
      })
    return () => {
      cancelled = true
    }
  }, [lemma, retryTick])

  return { state, retry: () => setRetryTick((n) => n + 1) }
}

function ContextTranslationView({ state, onRetry }: { state: LlmState; onRetry: () => void }) {
  if (state.kind === 'loading') {
    return (
      <div className="flex items-center gap-2 text-xs text-stone-500 dark:text-stone-400">
        <LoaderCircle className="size-3.5 animate-spin" />
        Перевожу по контексту…
      </div>
    )
  }

  if (state.kind === 'error') {
    return (
      <div className="rounded-xl border border-dashed border-stone-200 bg-stone-50/70 px-3 py-2.5 dark:border-stone-700 dark:bg-stone-800/50">
        <p className="text-xs font-medium text-stone-700 dark:text-stone-300">
          Перевод по контексту недоступен
        </p>
        <p className="mt-1 text-xs leading-relaxed text-stone-500 dark:text-stone-400">{state.message}</p>
        <button
          type="button"
          onClick={onRetry}
          className="mt-2 inline-flex items-center gap-1.5 text-xs font-medium text-[#11457e] underline-offset-2 hover:underline dark:text-sky-400"
        >
          <RefreshCw className="size-3.5" />
          Повторить
        </button>
      </div>
    )
  }

  const { data } = state
  return (
    <div>
      <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wide text-stone-400 dark:text-stone-500">
        <Sparkles className="size-3.5" />
        Перевод по контексту · LLM
      </div>
      <p className="mt-1.5 text-[15px] font-medium leading-snug text-stone-900 dark:text-stone-100">
        {data.translation}
      </p>
      {data.other_meanings.length > 0 && (
        <p className="mt-1.5 text-xs leading-relaxed text-stone-500 dark:text-stone-400">
          <span className="font-medium text-stone-600 dark:text-stone-300">Другие значения:</span>{' '}
          {data.other_meanings.join(', ')}
        </p>
      )}
      {data.note && (
        <div className="mt-2 flex gap-1.5 rounded-xl bg-amber-50/70 px-2.5 py-2 text-xs leading-relaxed text-stone-700 ring-1 ring-amber-100 dark:bg-amber-950/30 dark:text-stone-200 dark:ring-amber-900/60">
          <Lightbulb className="mt-0.5 size-3.5 shrink-0 text-amber-600 dark:text-amber-400" />
          <span>{data.note}</span>
        </div>
      )}
      {data.cached && (
        <p className="mt-1.5 text-[11px] text-stone-400 dark:text-stone-500">
          Из кэша — запрос к LLM не понадобился.
        </p>
      )}
    </div>
  )
}

function DictionaryView({
  state,
  lemma,
  onRetry,
}: {
  state: DictState
  lemma: string
  onRetry: () => void
}) {
  if (state.kind === 'loading') {
    return (
      <div className="flex items-center gap-2 text-xs text-stone-500 dark:text-stone-400">
        <LoaderCircle className="size-3.5 animate-spin" />
        Ищу перевод в словаре…
      </div>
    )
  }

  if (state.kind === 'error') {
    return (
      <p className="text-xs leading-relaxed text-red-600 dark:text-red-400">
        Не удалось заглянуть в словарь.{' '}
        <button
          type="button"
          onClick={onRetry}
          className="font-medium underline underline-offset-2 hover:text-red-700 dark:hover:text-red-300"
        >
          Повторить
        </button>
      </p>
    )
  }

  const { data } = state
  if (!data.found || data.entries.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-stone-200 bg-stone-50/70 px-3 py-2 text-xs leading-relaxed text-stone-500 dark:border-stone-700 dark:bg-stone-800/50 dark:text-stone-400">
        В офлайн-словаре этого слова нет.
      </div>
    )
  }

  return (
    <div>
      <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wide text-stone-400 dark:text-stone-500">
        <BookOpen className="size-3.5" />
        Перевод · офлайн-словарь
      </div>
      <div className="mt-2 space-y-3">
        {data.entries.map((entry) => (
          <div key={`${entry.headword}-${entry.pos}`}>
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="rounded-md bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-300">
                {entry.pos_ru || 'слово'}
              </span>
              {entry.headword.toLowerCase() !== lemma.toLowerCase() && (
                <span className="text-xs text-stone-500 dark:text-stone-400">
                  найдено как{' '}
                  <span className="font-medium text-stone-700 dark:text-stone-200">«{entry.headword}»</span>
                </span>
              )}
            </div>
            <ul className="mt-1.5 space-y-1">
              {entry.senses.map((variants, senseIndex) => (
                <li key={senseIndex} className="text-[15px] leading-snug text-stone-900 dark:text-stone-100">
                  {entry.senses.length > 1 && (
                    <span className="mr-1.5 text-xs tabular-nums text-stone-400 dark:text-stone-500">
                      {senseIndex + 1}.
                    </span>
                  )}
                  {variants.join(', ')}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <p className="mt-2 text-[11px] leading-relaxed text-stone-400 dark:text-stone-500">
        Источник: FreeDict ces-rus.
      </p>
    </div>
  )
}

function PocketStatusSwitch({
  status,
  busy,
  onChange,
}: {
  status: PocketStatus
  busy: boolean
  onChange: (status: PocketStatus) => void
}) {
  const base = 'rounded-lg px-2.5 py-1 text-xs font-medium transition-colors disabled:opacity-60'
  return (
    <div
      className="inline-flex items-center rounded-xl bg-stone-100 p-0.5 dark:bg-stone-800"
      role="group"
      aria-label="Статус слова"
    >
      <button
        type="button"
        aria-pressed={status === 'learning'}
        disabled={busy}
        onClick={() => onChange('learning')}
        className={`${base} ${
          status === 'learning'
            ? 'bg-white text-[#11457e] shadow-sm dark:bg-stone-900 dark:text-sky-300'
            : 'text-stone-500 hover:text-stone-800 dark:text-stone-400 dark:hover:text-stone-200'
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
          status === 'known'
            ? 'bg-white text-emerald-700 shadow-sm dark:bg-stone-900 dark:text-emerald-300'
            : 'text-stone-500 hover:text-stone-800 dark:text-stone-400 dark:hover:text-stone-200'
        }`}
      >
        знаю
      </button>
    </div>
  )
}

/** Content is mounted only while the popover is open, so translations load on demand. */
function WordCard({
  token,
  context,
  lookedUp,
  pocketItem,
  voiceURI,
  canSpeak,
  onAddToPocket,
  onChangePocketStatus,
}: CardProps) {
  const llm = useWordTranslation(token, context)
  const dictionary = useDictionaryLookup(token.lemma)
  const [pocketBusy, setPocketBusy] = useState<'add' | 'status' | null>(null)
  const [pocketError, setPocketError] = useState<string | null>(null)

  const llmData = llm.state.kind === 'ready' ? llm.state.data : null
  const firstDictionaryEntry =
    dictionary.state.kind === 'ready' && dictionary.state.data.found
      ? dictionary.state.data.entries[0]
      : undefined
  const dictionaryTranslation =
    firstDictionaryEntry && firstDictionaryEntry.senses.length > 0
      ? firstDictionaryEntry.senses[0].join(', ')
      : ''

  const handleAddToPocket = async () => {
    if (pocketBusy) return
    setPocketBusy('add')
    setPocketError(null)
    const translation = llmData?.translation || dictionaryTranslation
    try {
      await onAddToPocket({
        kind: 'word',
        text: token.form,
        lemma: token.lemma,
        context,
        ...(translation ? { translation } : {}),
        ...(llmData?.note ? { note: llmData.note } : {}),
      })
    } catch (err) {
      setPocketError(err instanceof Error ? err.message : 'Не удалось добавить слово в карман.')
    } finally {
      setPocketBusy(null)
    }
  }

  const handleChangeStatus = async (status: PocketStatus) => {
    if (!pocketItem || pocketBusy || pocketItem.status === status) return
    setPocketBusy('status')
    setPocketError(null)
    try {
      await onChangePocketStatus(pocketItem.id, status)
    } catch (err) {
      setPocketError(err instanceof Error ? err.message : 'Не удалось изменить статус слова.')
    } finally {
      setPocketBusy(null)
    }
  }

  return (
    <>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="text-lg font-semibold leading-tight text-stone-900 dark:text-stone-100">
            {token.form}
          </div>
          <div className="mt-1 text-sm text-stone-500 dark:text-stone-400">
            Начальная форма:{' '}
            <span className="font-medium text-[#11457e] dark:text-sky-300">{token.lemma}</span>
          </div>
        </div>
        <button
          type="button"
          onClick={() => speakCzech(token.form, voiceURI)}
          disabled={!canSpeak}
          title={canSpeak ? 'Произнести' : 'Озвучка недоступна в этом браузере'}
          aria-label="Произнести"
          className="grid size-9 shrink-0 place-items-center rounded-xl bg-stone-100 text-stone-700 transition-colors hover:bg-stone-200 disabled:cursor-not-allowed disabled:opacity-40 dark:bg-stone-800 dark:text-stone-300 dark:hover:bg-stone-700"
        >
          <Volume2 className="size-[18px]" />
        </button>
      </div>

      <div className="mt-3">
        <span className="inline-flex items-center rounded-full bg-[#11457e]/10 px-2.5 py-1 text-xs font-medium text-[#11457e] dark:bg-sky-400/10 dark:text-sky-300">
          {token.pos_ru}
        </span>
        {token.labels.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1.5">
            {token.labels.map((label) => (
              <span
                key={label}
                className="rounded-lg bg-stone-100 px-2 py-0.5 text-xs text-stone-700 dark:bg-stone-800 dark:text-stone-300"
              >
                {label}
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="mt-3 border-t border-stone-100 pt-3 dark:border-stone-800">
        <ContextTranslationView state={llm.state} onRetry={llm.retry} />
      </div>

      <div className="mt-3 border-t border-stone-100 pt-3 dark:border-stone-800">
        <DictionaryView state={dictionary.state} lemma={token.lemma} onRetry={dictionary.retry} />
      </div>

      <div className="mt-3 border-t border-stone-100 pt-3 dark:border-stone-800">
        <div className="flex flex-wrap items-center justify-between gap-2">
          {pocketItem ? (
            <>
              <span className="inline-flex items-center gap-1 text-xs font-medium text-stone-500 dark:text-stone-400">
                <Wallet className="size-3.5" />
                В кармане
              </span>
              <PocketStatusSwitch
                status={pocketItem.status}
                busy={pocketBusy !== null}
                onChange={(status) => void handleChangeStatus(status)}
              />
            </>
          ) : (
            <button
              type="button"
              onClick={() => void handleAddToPocket()}
              disabled={pocketBusy !== null}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#11457e] px-3 py-1.5 text-sm font-medium text-white shadow-sm transition-colors hover:bg-[#0d3764] disabled:cursor-default disabled:opacity-70 dark:bg-sky-700 dark:hover:bg-sky-600"
            >
              {pocketBusy === 'add' ? (
                <LoaderCircle className="size-4 animate-spin" />
              ) : (
                <Wallet className="size-4" />
              )}
              В карман
            </button>
          )}
          {lookedUp && <span className="text-xs text-amber-700 dark:text-amber-400">смотрел</span>}
        </div>
        {pocketError && (
          <p role="alert" className="mt-2 text-xs leading-relaxed text-red-600 dark:text-red-400">
            {pocketError}
          </p>
        )}
      </div>
    </>
  )
}

export function WordToken({
  token,
  context,
  open,
  lookedUp,
  pocketItem,
  voiceURI,
  canSpeak,
  onOpen,
  onClose,
  onAddToPocket,
  onChangePocketStatus,
}: Props) {
  const handleClick = () => {
    // A drag-selection ending on the same word must not open the word card.
    const selection = window.getSelection()?.toString().trim()
    if (selection) return
    if (open) onClose()
    else onOpen(token)
  }

  const statusClass =
    pocketItem?.status === 'known'
      ? 'underline decoration-emerald-600 decoration-2 underline-offset-[5px] hover:bg-emerald-50 dark:decoration-emerald-400 dark:hover:bg-emerald-950/40'
      : pocketItem?.status === 'learning'
        ? 'underline decoration-[#11457e] decoration-2 underline-offset-[5px] hover:bg-sky-50 dark:decoration-sky-400 dark:hover:bg-sky-950/40'
        : lookedUp
          ? 'underline decoration-amber-500 decoration-dotted decoration-2 underline-offset-[5px] hover:bg-amber-50 dark:decoration-amber-400 dark:hover:bg-amber-950/30'
          : 'hover:bg-sky-50 dark:hover:bg-sky-950/40'

  const className = [
    'cursor-pointer rounded-[3px] px-[1px] outline-none transition-colors focus-visible:ring-2 focus-visible:ring-sky-400',
    open ? 'bg-sky-100 dark:bg-sky-900/50' : '',
    statusClass,
  ].join(' ')

  return (
    <Popover.Root
      open={open}
      onOpenChange={(next) => {
        if (!next) onClose()
      }}
    >
      <Popover.Anchor asChild>
        {/* A span (not <button>) keeps drag-selection of phrases working in every browser. */}
        <span
          role="button"
          tabIndex={0}
          onClick={handleClick}
          onKeyDown={(event) => {
            if (event.key === 'Enter' || event.key === ' ') {
              event.preventDefault()
              handleClick()
            }
          }}
          className={className}
          aria-haspopup="dialog"
          aria-expanded={open}
        >
          {token.form}
        </span>
      </Popover.Anchor>
      {open && (
        <Popover.Portal>
          <Popover.Content
            side="bottom"
            align="center"
            sideOffset={8}
            collisionPadding={12}
            className="z-50 max-h-[min(var(--radix-popover-content-available-height),560px)] w-[22rem] max-w-[calc(100vw-24px)] overflow-y-auto rounded-2xl border border-stone-200 bg-white p-4 font-sans text-base text-stone-900 shadow-xl outline-none dark:border-stone-700 dark:bg-stone-900 dark:text-stone-100"
          >
            <WordCard
              token={token}
              context={context}
              lookedUp={lookedUp}
              pocketItem={pocketItem}
              voiceURI={voiceURI}
              canSpeak={canSpeak}
              onAddToPocket={onAddToPocket}
              onChangePocketStatus={onChangePocketStatus}
            />
          </Popover.Content>
        </Popover.Portal>
      )}
    </Popover.Root>
  )
}

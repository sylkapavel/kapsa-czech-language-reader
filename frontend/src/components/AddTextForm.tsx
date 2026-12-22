import { useRef, useState, type ChangeEvent, type FormEvent } from 'react'
import { ClipboardPaste, FileText, Link2, LoaderCircle, Plus, X } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { ApiError, createText, type CreateTextPayload, type TextSummary } from '../lib/api'

type Mode = 'paste' | 'file' | 'url'

const MODES: { key: Mode; label: string; icon: LucideIcon }[] = [
  { key: 'paste', label: 'Вставить текст', icon: ClipboardPaste },
  { key: 'file', label: 'Файл .txt', icon: FileText },
  { key: 'url', label: 'Ссылка', icon: Link2 },
]

const MAX_CHARS = 200_000

const FIELD_CLASS =
  'w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-900 placeholder:text-stone-400 outline-none transition-colors focus:border-[#11457e] focus:ring-2 focus:ring-[#11457e]/15 dark:border-stone-700 dark:bg-stone-950/60 dark:text-stone-100 dark:placeholder:text-stone-500 dark:focus:border-sky-500 dark:focus:ring-sky-500/20'

type Props = {
  onAdded: (text: TextSummary) => void
  onCancel: () => void
}

export function AddTextForm({ onAdded, onCancel }: Props) {
  const [mode, setMode] = useState<Mode>('paste')
  const [title, setTitle] = useState('')
  const [content, setContent] = useState('')
  const [url, setUrl] = useState('')
  const [fileName, setFileName] = useState<string | null>(null)
  const [fileError, setFileError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const switchMode = (next: Mode) => {
    if (submitting || next === mode) return
    setMode(next)
    setError(null)
    setFileError(null)
  }

  const onFileChange = async (event: ChangeEvent<HTMLInputElement>) => {
    setFileError(null)
    setError(null)
    const file = event.target.files?.[0]
    if (!file) return
    try {
      const text = await file.text()
      if (text.length > MAX_CHARS) {
        setFileError(
          `Файл слишком большой: ${text.length.toLocaleString('ru-RU')} знаков (максимум ${MAX_CHARS.toLocaleString('ru-RU')}).`,
        )
        setContent('')
        setFileName(null)
        return
      }
      setContent(text)
      setFileName(file.name)
      if (!title.trim()) setTitle(file.name.replace(/\.(txt|text)$/i, ''))
    } catch {
      setFileError('Не удалось прочитать файл. Попробуй ещё раз или вставь текст вручную.')
    }
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (submitting) return
    setError(null)

    const trimmedTitle = title.trim()
    const trimmedContent = content.trim()
    const trimmedUrl = url.trim()
    let payload: CreateTextPayload

    if (mode === 'url') {
      if (!trimmedUrl) {
        setError('Вставь ссылку на статью.')
        return
      }
      payload = { url: trimmedUrl }
    } else {
      if (mode === 'file' && !trimmedContent) {
        setError('Выбери файл .txt с чешским текстом.')
        return
      }
      if (!trimmedContent) {
        setError('Вставь чешский текст или выбери файл .txt.')
        return
      }
      if (trimmedContent.length > MAX_CHARS) {
        setError(`Текст слишком большой (максимум ${MAX_CHARS.toLocaleString('ru-RU')} знаков).`)
        return
      }
      payload = { title: trimmedTitle || undefined, content: trimmedContent }
    }

    setSubmitting(true)
    try {
      const created = await createText(payload)
      onAdded(created)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не получилось добавить текст. Попробуй ещё раз.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <form
      onSubmit={submit}
      className="mb-6 rounded-2xl bg-white p-5 shadow-sm ring-1 ring-stone-200/80 sm:p-6 dark:bg-stone-900 dark:ring-stone-800"
      aria-label="Добавить текст"
    >
      <div className="flex items-start justify-between gap-4">
        <div className="inline-flex flex-wrap gap-1 rounded-xl bg-stone-100 p-1 dark:bg-stone-800">
          {MODES.map((item) => {
            const Icon = item.icon
            const active = mode === item.key
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => switchMode(item.key)}
                disabled={submitting}
                className={[
                  'inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors disabled:opacity-60',
                  active
                    ? 'bg-white text-stone-900 shadow-sm dark:bg-stone-900 dark:text-stone-100'
                    : 'text-stone-500 hover:text-stone-800 dark:text-stone-400 dark:hover:text-stone-200',
                ].join(' ')}
              >
                <Icon className="size-4" />
                {item.label}
              </button>
            )
          })}
        </div>
        <button
          type="button"
          onClick={onCancel}
          disabled={submitting}
          aria-label="Закрыть форму"
          className="grid size-8 shrink-0 place-items-center rounded-xl text-stone-400 transition-colors hover:bg-stone-100 hover:text-stone-700 disabled:opacity-50 dark:text-stone-500 dark:hover:bg-stone-800 dark:hover:text-stone-200"
        >
          <X className="size-[18px]" />
        </button>
      </div>

      <div className="mt-5 space-y-4">
        {mode === 'url' ? (
          <div>
            <label htmlFor="add-url" className="mb-1.5 block text-sm font-medium text-stone-700 dark:text-stone-300">
              Ссылка на статью
            </label>
            <input
              id="add-url"
              type="text"
              inputMode="url"
              value={url}
              onChange={(event) => setUrl(event.target.value)}
              placeholder="https://example.com/clanek"
              disabled={submitting}
              className={FIELD_CLASS}
              autoFocus
            />
            <p className="mt-2 text-xs leading-relaxed text-stone-500 dark:text-stone-400">
              Kapsa скачает страницу и сама выделит текст статьи (заголовок возьмёт со страницы). Иногда
              сайт отвечает медленно — это может занять до 30 секунд.
            </p>
          </div>
        ) : (
          <>
            <div>
              <label htmlFor="add-title" className="mb-1.5 block text-sm font-medium text-stone-700 dark:text-stone-300">
                Заголовок <span className="font-normal text-stone-400 dark:text-stone-500">— необязательно</span>
              </label>
              <input
                id="add-title"
                type="text"
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                placeholder="Например, «Článek o Praze»"
                disabled={submitting}
                className={FIELD_CLASS}
              />
            </div>

            {mode === 'paste' ? (
              <div>
                <label htmlFor="add-content" className="mb-1.5 block text-sm font-medium text-stone-700 dark:text-stone-300">
                  Чешский текст
                </label>
                <textarea
                  id="add-content"
                  value={content}
                  onChange={(event) => setContent(event.target.value)}
                  placeholder="Вставь сюда чешский текст или статью…"
                  rows={8}
                  disabled={submitting}
                  className={`${FIELD_CLASS} resize-y leading-relaxed`}
                  autoFocus
                />
                <p className="mt-2 text-xs text-stone-500 dark:text-stone-400">
                  Абзацы сохранятся. Если оставить заголовок пустым, возьмём первую строку текста.
                </p>
              </div>
            ) : (
              <div>
                <span className="mb-1.5 block text-sm font-medium text-stone-700 dark:text-stone-300">Файл .txt</span>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".txt,text/plain"
                  onChange={onFileChange}
                  disabled={submitting}
                  className="sr-only"
                />
                <div className="flex flex-wrap items-center gap-3">
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    disabled={submitting}
                    className="inline-flex items-center gap-2 rounded-xl border border-stone-200 bg-white px-3.5 py-2 text-sm font-medium text-stone-700 transition-colors hover:bg-stone-50 disabled:opacity-60 dark:border-stone-700 dark:bg-stone-800 dark:text-stone-200 dark:hover:bg-stone-700"
                  >
                    <FileText className="size-4" />
                    Выбрать файл
                  </button>
                  <span className="min-w-0 truncate text-sm text-stone-500 dark:text-stone-400">
                    {fileName ? `${fileName} · ${content.length.toLocaleString('ru-RU')} знаков` : 'Файл ещё не выбран'}
                  </span>
                </div>
                <p className="mt-2 text-xs text-stone-500 dark:text-stone-400">
                  Подойдёт обычный текстовый файл в UTF-8. Заголовок подставится из имени файла — его можно
                  изменить выше.
                </p>
              </div>
            )}
          </>
        )}

        {(error || fileError) && (
          <p role="alert" className="rounded-xl bg-red-50 px-3.5 py-2.5 text-sm leading-relaxed text-red-700 ring-1 ring-red-100 dark:bg-red-950/40 dark:text-red-300 dark:ring-red-900/70">
            {error || fileError}
          </p>
        )}

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-xl bg-[#11457e] px-4 py-2.5 text-sm font-medium text-white shadow-sm transition-colors hover:bg-[#0d3764] disabled:cursor-default disabled:opacity-70 dark:bg-sky-700 dark:hover:bg-sky-600"
          >
            {submitting ? <LoaderCircle className="size-4 animate-spin" /> : <Plus className="size-4" />}
            {submitting
              ? mode === 'url'
                ? 'Загружаю статью…'
                : 'Разбираю текст…'
              : mode === 'url'
                ? 'Загрузить и открыть'
                : 'Добавить и открыть'}
          </button>
          {submitting && (
            <span className="text-xs text-stone-500 dark:text-stone-400">
              {mode === 'url'
                ? 'Скачиваю страницу и выделяю текст статьи.'
                : 'UDPipe разбирает слова: леммы, падежи, род и вид.'}
            </span>
          )}
        </div>
      </div>
    </form>
  )
}

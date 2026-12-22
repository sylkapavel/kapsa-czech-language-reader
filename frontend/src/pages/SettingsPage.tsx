import { useEffect, useState } from 'react'
import {
  Eye,
  EyeOff,
  LoaderCircle,
  RefreshCw,
  Save,
  Server,
  Sparkles,
  Trash2,
  Volume2,
} from 'lucide-react'
import { PageHeader } from '../components/PageHeader'
import {
  clearLlmKey,
  getLlmSettings,
  getSettings,
  putSetting,
  saveLlmSettings,
  testLlmConnection,
  type LlmProviderInfo,
  type LlmSettings,
} from '../lib/api'
import { speakCzech, ttsSupported, useCzechVoices } from '../lib/tts'
import type { HealthState } from '../lib/useHealth'

type Props = {
  health: HealthState
  onRecheck: () => void
}

const SELECT_CLASS =
  'w-full rounded-xl border border-stone-200 dark:border-stone-700 bg-white dark:bg-stone-900 px-3.5 py-2.5 text-sm text-stone-900 dark:text-stone-100 outline-none transition-colors focus:border-[#11457e] dark:focus:border-sky-500 focus:ring-2 focus:ring-[#11457e]/15 dark:focus:ring-sky-500/20 disabled:bg-stone-50 dark:disabled:bg-stone-800 disabled:text-stone-400'

const INPUT_CLASS =
  'w-full rounded-xl border border-stone-200 dark:border-stone-700 bg-white dark:bg-stone-900 px-3.5 py-2.5 text-sm text-stone-900 dark:text-stone-100 outline-none transition-colors placeholder:text-stone-400 dark:placeholder:text-stone-500 focus:border-[#11457e] dark:focus:border-sky-500 focus:ring-2 focus:ring-[#11457e]/15 dark:focus:ring-sky-500/20 disabled:bg-stone-50 dark:disabled:bg-stone-800 disabled:text-stone-400'

const LABEL_CLASS = 'mb-1.5 block text-sm font-medium text-stone-700 dark:text-stone-300'

function VoiceCard() {
  const supported = ttsSupported()
  const { voices, ready } = useCzechVoices()
  const [voiceURI, setVoiceURI] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    let cancelled = false
    getSettings()
      .then((settings) => {
        if (!cancelled) setVoiceURI(settings.tts_voice || '')
      })
      .catch(() => {
        // the default browser voice will be used
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  const chooseVoice = async (next: string) => {
    const previous = voiceURI
    setVoiceURI(next)
    setSaving(true)
    setError(null)
    setSaved(false)
    try {
      await putSetting('tts_voice', next)
      setSaved(true)
      window.setTimeout(() => setSaved(false), 1800)
      if (next) speakCzech('Dobrý den, jak se máte?', next)
    } catch (err) {
      setVoiceURI(previous)
      setError(err instanceof Error ? err.message : 'Не удалось сохранить голос.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="rounded-2xl bg-white dark:bg-stone-900 p-5 shadow-sm ring-1 ring-stone-200/80 dark:ring-stone-800 sm:p-6">
      <div className="flex items-start gap-3">
        <div className="grid size-10 shrink-0 place-items-center rounded-xl bg-stone-100 dark:bg-stone-800 text-stone-700 dark:text-stone-300">
          <Volume2 className="size-5" strokeWidth={1.8} />
        </div>
        <div className="min-w-0 flex-1">
          <h2 className="text-sm font-semibold text-stone-900 dark:text-stone-100">Озвучка</h2>
          <p className="mt-0.5 text-sm leading-relaxed text-stone-500 dark:text-stone-400">
            Произношение слов и фраз через чешский голос браузера (Web Speech API, cs-CZ). Интернет и
            дополнительный софт не нужны.
          </p>
        </div>
      </div>

      <div className="mt-5">
        {!supported ? (
          <p className="rounded-xl bg-amber-50 dark:bg-amber-950/40 px-4 py-3 text-sm leading-relaxed text-amber-800 dark:text-amber-300 ring-1 ring-amber-100 dark:ring-amber-900/60">
            Этот браузер не умеет озвучивать текст (нет Web Speech API). Открой Kapsa в Chrome или Edge —
            там чешский голос обычно уже есть.
          </p>
        ) : loading || !ready ? (
          <p className="flex items-center gap-2 text-sm text-stone-500 dark:text-stone-400">
            <LoaderCircle className="size-4 animate-spin" />
            Ищу чешские голоса…
          </p>
        ) : voices.length === 0 ? (
          <p className="rounded-xl bg-amber-50 dark:bg-amber-950/40 px-4 py-3 text-sm leading-relaxed text-amber-800 dark:text-amber-300 ring-1 ring-amber-100 dark:ring-amber-900/60">
            В браузере не нашлось чешского голоса. Если ты только что установил чешский голос в Windows,
            полностью закрой и снова открой браузер (все окна) — список голосов читается при запуске.
            Лучше всего открывать Kapsa в Microsoft Edge: он подхватывает системный голос Microsoft Jakub
            из Windows. В Chrome этот голос может не появиться без доп. настройки (см. подсказку в чате).
            Пока озвучка недоступна, чтение и карточки работают как обычно.
          </p>
        ) : (
          <>
            <label htmlFor="tts-voice" className={LABEL_CLASS}>
              Голос
            </label>
            <div className="flex flex-col gap-2 sm:flex-row">
              <select
                id="tts-voice"
                value={voiceURI}
                onChange={(event) => chooseVoice(event.target.value)}
                disabled={saving}
                className={SELECT_CLASS}
              >
                <option value="">По умолчанию (первый чешский голос)</option>
                {voices.map((voice) => (
                  <option key={voice.voiceURI} value={voice.voiceURI}>
                    {voice.name} {voice.localService ? '· локальный' : '· сетевой'}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => speakCzech('Dobrý den, jak se máte?', voiceURI || undefined)}
                disabled={saving}
                className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl border border-stone-200 dark:border-stone-700 bg-white dark:bg-stone-900 px-3.5 py-2.5 text-sm font-medium text-stone-700 dark:text-stone-300 transition-colors hover:bg-stone-50 dark:hover:bg-stone-800/60 disabled:opacity-60"
              >
                <Volume2 className="size-4" />
                Проверить
              </button>
            </div>
            <p className="mt-2 text-xs text-stone-500 dark:text-stone-400">
              При выборе голос сохраняется и сразу произносит пробную фразу «Dobrý den, jak se máte?».
              {saving && ' Сохраняю…'}
              {saved && ' Сохранено.'}
            </p>
            {error && (
              <p role="alert" className="mt-2 text-sm text-red-600 dark:text-red-400">
                {error}
              </p>
            )}
          </>
        )}
      </div>
    </section>
  )
}

function providerLabel(providers: LlmProviderInfo[], id: string): string {
  return providers.find((item) => item.id === id)?.label ?? id
}

function providerHint(provider: string): string {
  if (provider === 'gemini') {
    return 'Бесплатный API-ключ можно получить в Google AI Studio. Модель по умолчанию — gemini-2.5-flash.'
  }
  if (provider === 'deepseek') {
    return 'DeepSeek API (OpenAI-совместимый). Ключ создаётся в личном кабинете platform.deepseek.com; модель по умолчанию — deepseek-chat. Название модели можно вписать любое — например, когда понадобится 4.1 Flash.'
  }
  return 'OpenAI-совместимый API (по умолчанию OpenRouter). Для бесплатного тарифа выбирай модель с суффиксом :free — актуальный список есть на openrouter.ai/models.'
}

function LlmCard() {
  const [settings, setSettings] = useState<LlmSettings | null>(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [retryTick, setRetryTick] = useState(0)

  const [provider, setProvider] = useState('gemini')
  const [model, setModel] = useState('')
  const [apiKey, setApiKey] = useState('')
  const [showKey, setShowKey] = useState(false)
  const [busy, setBusy] = useState<'save' | 'test' | 'clear' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setLoadError(null)
    getLlmSettings()
      .then((data) => {
        if (cancelled) return
        setSettings(data)
        setProvider(data.provider)
        setModel(data.model)
        setApiKey('')
        setLoading(false)
      })
      .catch((err: unknown) => {
        if (cancelled) return
        setLoadError(err instanceof Error ? err.message : 'Не удалось загрузить настройки LLM.')
        setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [retryTick])

  const applySettings = (next: LlmSettings) => {
    setSettings(next)
    setProvider(next.provider)
    setModel(next.model)
    setApiKey('')
    setShowKey(false)
  }

  const changeProvider = (next: string) => {
    setProvider(next)
    const info = settings?.providers.find((item) => item.id === next)
    setModel(info?.default_model ?? '')
    setError(null)
    setStatus(null)
  }

  const persist = async (mode: 'save' | 'test') => {
    if (!settings || busy) return
    setBusy(mode)
    setError(null)
    setStatus(null)
    try {
      const payload: { provider: string; model: string; api_key?: string } = { provider, model }
      const trimmedKey = apiKey.trim()
      if (trimmedKey) payload.api_key = trimmedKey
      const next = await saveLlmSettings(payload)
      applySettings(next)
      if (mode === 'save') {
        setStatus('Настройки LLM сохранены.')
        return
      }
      const result = await testLlmConnection()
      const tokens =
        result.tokens_in || result.tokens_out
          ? ` · токенов: ${result.tokens_in} вх. / ${result.tokens_out} исх.`
          : ''
      setStatus(
        `Связь есть: ${providerLabel(next.providers, result.provider)} · ${result.model} · ${result.latency_ms} мс${tokens}`,
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не удалось выполнить запрос к LLM.')
    } finally {
      setBusy(null)
    }
  }

  const clearKey = async () => {
    if (!settings || busy) return
    setBusy('clear')
    setError(null)
    setStatus(null)
    try {
      const next = await clearLlmKey(provider)
      // Keep the form's selected provider/model so clearing a key doesn't discard unsaved choices.
      setSettings(next)
      setStatus('API-ключ удалён из .env.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не удалось удалить API-ключ.')
    } finally {
      setBusy(null)
    }
  }

  const hasKey = settings?.keys[provider] ?? false
  const currentProvider = settings?.providers.find((item) => item.id === provider)

  return (
    <section className="rounded-2xl bg-white dark:bg-stone-900 p-5 shadow-sm ring-1 ring-stone-200/80 dark:ring-stone-800 sm:p-6">
      <div className="flex items-start gap-3">
        <div className="grid size-10 shrink-0 place-items-center rounded-xl bg-stone-100 dark:bg-stone-800 text-stone-700 dark:text-stone-300">
          <Sparkles className="size-5" strokeWidth={1.8} />
        </div>
        <div className="min-w-0 flex-1">
          <h2 className="text-sm font-semibold text-stone-900 dark:text-stone-100">Перевод и объяснения (LLM)</h2>
          <p className="mt-0.5 text-sm leading-relaxed text-stone-500 dark:text-stone-400">
            Перевод слова по контексту, заметка об употреблении и перевод фраз. Без ключа работают
            морфология и офлайн-словарь.
          </p>
        </div>
      </div>

      <div className="mt-5">
        {loading ? (
          <p className="flex items-center gap-2 text-sm text-stone-500 dark:text-stone-400">
            <LoaderCircle className="size-4 animate-spin" />
            Загружаю настройки LLM…
          </p>
        ) : loadError || !settings ? (
          <div className="rounded-xl bg-red-50 dark:bg-red-950/40 px-4 py-3 text-sm text-red-700 dark:text-red-300 ring-1 ring-red-100 dark:ring-red-900/70">
            <p className="font-medium">Не удалось загрузить настройки LLM</p>
            <p className="mt-1 leading-relaxed">{loadError}</p>
            <button
              type="button"
              onClick={() => setRetryTick((n) => n + 1)}
              className="mt-2 inline-flex items-center gap-2 rounded-xl bg-white dark:bg-stone-900 px-3 py-1.5 text-sm font-medium text-red-700 dark:text-red-300 ring-1 ring-red-200 dark:ring-red-900/70 transition-colors hover:bg-red-100 dark:hover:bg-red-950/60"
            >
              <RefreshCw className="size-4" />
              Повторить
            </button>
          </div>
        ) : (
          <>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="llm-provider" className={LABEL_CLASS}>
                  Провайдер
                </label>
                <select
                  id="llm-provider"
                  value={provider}
                  onChange={(event) => changeProvider(event.target.value)}
                  disabled={busy !== null}
                  className={SELECT_CLASS}
                >
                  {settings.providers.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="llm-model" className={LABEL_CLASS}>
                  Модель
                </label>
                <input
                  id="llm-model"
                  type="text"
                  value={model}
                  onChange={(event) => setModel(event.target.value)}
                  disabled={busy !== null}
                  placeholder={currentProvider?.default_model ?? ''}
                  autoComplete="off"
                  spellCheck={false}
                  className={INPUT_CLASS}
                />
              </div>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-stone-500 dark:text-stone-400">{providerHint(provider)}</p>

            <div className="mt-4">
              <label htmlFor="llm-key" className={LABEL_CLASS}>
                API-ключ
              </label>
              <div className="flex flex-col gap-2 sm:flex-row">
                <div className="relative min-w-0 flex-1">
                  <input
                    id="llm-key"
                    type={showKey ? 'text' : 'password'}
                    value={apiKey}
                    onChange={(event) => setApiKey(event.target.value)}
                    disabled={busy !== null}
                    placeholder={
                      hasKey ? 'Ключ сохранён — введи новый, чтобы заменить' : 'Вставь API-ключ'
                    }
                    autoComplete="off"
                    spellCheck={false}
                    className={`${INPUT_CLASS} pr-11`}
                  />
                  <button
                    type="button"
                    onClick={() => setShowKey((value) => !value)}
                    aria-label={showKey ? 'Скрыть ключ' : 'Показать ключ'}
                    title={showKey ? 'Скрыть ключ' : 'Показать ключ'}
                    className="absolute right-2 top-1/2 grid size-8 -translate-y-1/2 place-items-center rounded-lg text-stone-400 dark:text-stone-500 transition-colors hover:bg-stone-100 dark:hover:bg-stone-800 hover:text-stone-700 dark:hover:text-stone-200"
                  >
                    {showKey ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                  </button>
                </div>
                {hasKey && (
                  <button
                    type="button"
                    onClick={() => void clearKey()}
                    disabled={busy !== null}
                    className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-xl border border-stone-200 dark:border-stone-700 bg-white dark:bg-stone-900 px-3.5 py-2.5 text-sm font-medium text-stone-600 dark:text-stone-300 transition-colors hover:bg-red-50 dark:hover:bg-red-950/40 hover:text-red-700 dark:hover:text-red-300 disabled:opacity-60"
                  >
                    {busy === 'clear' ? (
                      <LoaderCircle className="size-4 animate-spin" />
                    ) : (
                      <Trash2 className="size-4" />
                    )}
                    Удалить ключ
                  </button>
                )}
              </div>
              <p className="mt-2 text-xs leading-relaxed text-stone-500 dark:text-stone-400">
                Ключ хранится только локально в файле <span className="font-mono">.env</span> этого
                проекта и в ответах сервера не показывается. Поле можно оставить пустым — сохранённый
                ключ не изменится.
              </p>
            </div>

            <div className="mt-4 flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => void persist('save')}
                disabled={busy !== null}
                className="inline-flex items-center justify-center gap-2 rounded-xl border border-stone-200 dark:border-stone-700 bg-white dark:bg-stone-900 px-4 py-2.5 text-sm font-medium text-stone-700 dark:text-stone-300 transition-colors hover:bg-stone-50 dark:hover:bg-stone-800/60 disabled:cursor-default disabled:opacity-60"
              >
                {busy === 'save' ? (
                  <LoaderCircle className="size-4 animate-spin" />
                ) : (
                  <Save className="size-4" />
                )}
                Сохранить
              </button>
              <button
                type="button"
                onClick={() => void persist('test')}
                disabled={busy !== null}
                className="inline-flex items-center justify-center gap-2 rounded-xl bg-[#11457e] dark:bg-sky-700 px-4 py-2.5 text-sm font-medium text-white shadow-sm transition-colors hover:bg-[#0d3764] dark:hover:bg-sky-600 disabled:cursor-default disabled:opacity-70"
              >
                {busy === 'test' ? (
                  <LoaderCircle className="size-4 animate-spin" />
                ) : (
                  <Sparkles className="size-4" />
                )}
                Проверить связь
              </button>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-stone-500 dark:text-stone-400">
              «Проверить связь» сначала сохраняет введённые настройки, затем отправляет короткий
              тестовый запрос к LLM.
            </p>

            {error && (
              <p
                role="alert"
                className="mt-3 rounded-xl bg-red-50 dark:bg-red-950/40 px-4 py-3 text-sm leading-relaxed text-red-700 dark:text-red-300 ring-1 ring-red-100 dark:ring-red-900/70"
              >
                {error}
              </p>
            )}
            {status && (
              <p
                role="status"
                className="mt-3 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 px-4 py-3 text-sm leading-relaxed text-emerald-800 dark:text-emerald-300 ring-1 ring-emerald-100 dark:ring-emerald-900/60"
              >
                {status}
              </p>
            )}

            <div className="mt-5 rounded-xl bg-stone-50 dark:bg-stone-800/60 px-4 py-3 text-sm ring-1 ring-stone-200/70 dark:ring-stone-800">
              <p className="font-medium text-stone-700 dark:text-stone-300">Счётчик запросов и токенов</p>
              <p className="mt-1 text-stone-600 dark:text-stone-300">
                Запросов к LLM: <span className="font-medium tabular-nums">{settings.usage.requests}</span>
                {' · '}токенов:{' '}
                <span className="font-medium tabular-nums">{settings.usage.tokens_in}</span> вх. /{' '}
                <span className="font-medium tabular-nums">{settings.usage.tokens_out}</span> исх.
              </p>
              <p className="mt-1 text-xs leading-relaxed text-stone-500 dark:text-stone-400">
                Учитываются только реальные обращения к LLM. Повторный перевод того же слова в том же
                предложении или той же фразы берётся из кэша и счётчик не увеличивает.
              </p>
            </div>
          </>
        )}
      </div>
    </section>
  )
}

export function SettingsPage({ health, onRecheck }: Props) {
  const checking = health.kind === 'checking'

  return (
    <>
      <PageHeader
        title="Настройки"
        description="Состояние приложения, перевод по API (LLM) и голос озвучки."
      />

      <div className="space-y-4">
        <section className="rounded-2xl bg-white dark:bg-stone-900 p-5 shadow-sm ring-1 ring-stone-200/80 dark:ring-stone-800 sm:p-6">
          <div className="flex items-start justify-between gap-4">
            <div className="flex items-start gap-3">
              <div className="grid size-10 shrink-0 place-items-center rounded-xl bg-stone-100 dark:bg-stone-800 text-stone-700 dark:text-stone-300">
                <Server className="size-5" strokeWidth={1.8} />
              </div>
              <div>
                <h2 className="text-sm font-semibold text-stone-900 dark:text-stone-100">Сервер и база данных</h2>
                <p className="mt-0.5 text-sm text-stone-500 dark:text-stone-400">Локальный бэкенд Kapsa и SQLite.</p>
              </div>
            </div>
            <button
              type="button"
              onClick={onRecheck}
              disabled={checking}
              className="inline-flex shrink-0 items-center gap-2 rounded-xl border border-stone-200 dark:border-stone-700 bg-white dark:bg-stone-900 px-3 py-1.5 text-sm font-medium text-stone-700 dark:text-stone-300 transition-colors hover:bg-stone-50 dark:hover:bg-stone-800/60 disabled:cursor-default disabled:opacity-60"
            >
              <RefreshCw className={`size-4 ${checking ? 'animate-spin' : ''}`} />
              Проверить
            </button>
          </div>

          <div className="mt-5 rounded-xl bg-stone-50 dark:bg-stone-800/60 px-4 py-3 text-sm">
            {health.kind === 'ok' && (
              <div className="space-y-1.5">
                <p className="flex items-center gap-2 font-medium text-emerald-700 dark:text-emerald-300">
                  <span className="size-2 rounded-full bg-emerald-500" />
                  Сервер на связи · {health.health.app} {health.health.version}
                </p>
                <p className="text-stone-500 dark:text-stone-400">
                  База данных: {health.health.db === 'ok' ? 'подключена' : 'ошибка'} · таблиц:{' '}
                  {health.health.tables?.length ?? 0}
                </p>
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {(health.health.tables ?? []).map((table) => (
                    <span
                      key={table}
                      className="rounded-md bg-white dark:bg-stone-900 px-2 py-0.5 font-mono text-xs text-stone-600 dark:text-stone-300 ring-1 ring-stone-200 dark:ring-stone-700"
                    >
                      {table}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {health.kind === 'checking' && <p className="text-stone-500 dark:text-stone-400">Проверяю соединение…</p>}

            {health.kind === 'error' && (
              <div className="space-y-1">
                <p className="flex items-center gap-2 font-medium text-red-700 dark:text-red-300">
                  <span className="size-2 rounded-full bg-red-500" />
                  Сервер недоступен
                </p>
                <p className="leading-relaxed text-stone-500 dark:text-stone-400">
                  {health.message}. Убедись, что окно start.bat ещё открыто, и нажми «Проверить».
                </p>
              </div>
            )}
          </div>
        </section>

        <LlmCard />

        <VoiceCard />
      </div>
    </>
  )
}

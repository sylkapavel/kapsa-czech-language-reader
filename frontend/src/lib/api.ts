export type Health = {
  status: 'ok' | 'error'
  app: string
  version: string
  db: 'ok' | 'error'
  tables?: string[]
  detail?: string
}

export type TextStatus = 'new' | 'reading' | 'finished'

export type TextSummary = {
  id: number
  title: string
  source: string | null
  url: string | null
  published_at: string | null
  added_at: string
  status: TextStatus
  finished_at: string | null
  last_position: number
  comprehension: number | null
  word_count: number | null
  unknown_count: number | null
}

export type Token = {
  i: number
  form: string
  lemma: string
  upos: string
  pos_ru: string
  feats: Record<string, string>
  labels: string[]
  word: boolean
  space: boolean
}

export type Analysis = {
  version: number
  paragraphs: Token[][]
  word_count: number
  token_count: number
}

export type PocketKind = 'word' | 'phrase'
export type PocketStatus = 'learning' | 'known'

export type PocketRef = {
  id: number
  kind: PocketKind
  text: string
  lemma: string | null
  status: PocketStatus
}

export type PocketItem = PocketRef & {
  translation: string | null
  context: string | null
  source_text_id: number | null
  source_title: string | null
  created_at: string
  known_at: string | null
  note: string | null
}

export type PocketCreatePayload = {
  kind: PocketKind
  text: string
  lemma?: string
  translation?: string
  context?: string
  note?: string
  source_text_id?: number
}

export type PocketUpdatePayload = {
  translation?: string
  note?: string
  status?: PocketStatus
}

export type TextDetail = TextSummary & {
  content: string
  analysis: Analysis
  looked_up: string[]
  pocket: PocketRef[]
}

export class ApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

type RequestOptions = {
  method?: string
  body?: unknown
}

async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body } = options
  let res: Response
  try {
    res = await fetch(path, {
      method,
      headers: {
        Accept: 'application/json',
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError('Нет связи с сервером. Проверь, что окно start.bat ещё открыто.', 0)
  }
  if (!res.ok) {
    let detail = `Сервер ответил ошибкой ${res.status}.`
    try {
      const data = (await res.json()) as { detail?: unknown }
      if (typeof data.detail === 'string') detail = data.detail
    } catch {
      // response body is not JSON; keep the generic message
    }
    throw new ApiError(detail, res.status)
  }
  return (await res.json()) as T
}

export function getHealth(): Promise<Health> {
  return apiRequest<Health>('/api/health')
}

export function listTexts(): Promise<TextSummary[]> {
  return apiRequest<TextSummary[]>('/api/texts')
}

export type CreateTextPayload = {
  title?: string
  content?: string
  url?: string
}

export function createText(payload: CreateTextPayload): Promise<TextSummary> {
  return apiRequest<TextSummary>('/api/texts', { method: 'POST', body: payload })
}

export function getText(id: number): Promise<TextDetail> {
  return apiRequest<TextDetail>(`/api/texts/${id}`)
}

export function openText(id: number): Promise<TextDetail> {
  return apiRequest<TextDetail>(`/api/texts/${id}/open`, { method: 'POST' })
}

export function updateTextPosition(id: number, lastPosition: number): Promise<TextSummary> {
  return apiRequest<TextSummary>(`/api/texts/${id}`, {
    method: 'PATCH',
    body: { last_position: lastPosition },
  })
}

export function finishText(id: number): Promise<TextSummary> {
  return apiRequest<TextSummary>(`/api/texts/${id}/finish`, { method: 'POST' })
}

export function deleteText(id: number): Promise<{ ok: boolean }> {
  return apiRequest<{ ok: boolean }>(`/api/texts/${id}`, { method: 'DELETE' })
}

export function logWordLookup(payload: { text_id: number; lemma: string; form: string }): Promise<{ ok: boolean }> {
  return apiRequest<{ ok: boolean }>('/api/events/word-lookup', { method: 'POST', body: payload })
}

export function logPhraseTranslate(payload: { text_id: number; text: string }): Promise<{ ok: boolean }> {
  return apiRequest<{ ok: boolean }>('/api/events/phrase-translate', { method: 'POST', body: payload })
}

export type DiscoverTopic = {
  id: string
  label: string
}

export type DiscoverArticle = {
  url: string
  title: string
  excerpt: string
  source: string
  published_at: string | null
  word_count: number
  unknown_count: number
}

export type DiscoverBatch = {
  topic: string
  articles: DiscoverArticle[]
  exhausted: boolean
}

export function getDiscoverTopics(): Promise<DiscoverTopic[]> {
  return apiRequest<DiscoverTopic[]>('/api/discover/topics')
}

export function getDiscoverArticles(topic: string): Promise<DiscoverBatch> {
  return apiRequest<DiscoverBatch>(`/api/discover?topic=${encodeURIComponent(topic)}`)
}

export function openDiscoverArticle(payload: { url: string; topic: string }): Promise<TextSummary> {
  return apiRequest<TextSummary>('/api/discover/open', { method: 'POST', body: payload })
}

export type ProgressSummary = {
  texts_finished_total: number
  texts_finished_week: number
  pocket_words: number
  pocket_known: number
  unique_words_looked_up: number
  streak_days: number
  best_streak_days: number
  study_days_total: number
}

export type ProgressDay = {
  date: string
  count: number
}

export type ProgressActivity = {
  start: string
  end: string
  today: string
  days: ProgressDay[]
}

export type ProgressComprehension = {
  average_percent: number | null
  texts_count: number
}

export type ProgressVocabularyPoint = {
  date: string
  added: number
  known: number
}

export type ProgressVocabulary = {
  series: ProgressVocabularyPoint[]
  total_added: number
  total_known_ever: number
}

export type ProgressHistoryItem = {
  id: number
  title: string
  source: string | null
  status: TextStatus
  finished_at: string | null
  comprehension: number | null
  word_count: number | null
  unknown_count: number | null
  added_at: string
}

export type ProgressStickyWord = {
  lemma: string
  lookups: number
  last_day: string
}

export type ProgressData = {
  summary: ProgressSummary
  activity: ProgressActivity
  comprehension: ProgressComprehension
  vocabulary: ProgressVocabulary
  history: ProgressHistoryItem[]
  sticky_words: ProgressStickyWord[]
}

export function getProgress(): Promise<ProgressData> {
  return apiRequest<ProgressData>('/api/progress')
}

export function listPocketItems(params?: {
  q?: string
  status?: PocketStatus | 'all'
  kind?: PocketKind | 'all'
}): Promise<PocketItem[]> {
  const search = new URLSearchParams()
  if (params?.q) search.set('q', params.q)
  if (params?.status && params.status !== 'all') search.set('status', params.status)
  if (params?.kind && params.kind !== 'all') search.set('kind', params.kind)
  const query = search.toString()
  return apiRequest<PocketItem[]>(query ? `/api/pocket?${query}` : '/api/pocket')
}

export function addPocketItem(payload: PocketCreatePayload): Promise<PocketItem & { created: boolean }> {
  return apiRequest<PocketItem & { created: boolean }>('/api/pocket', { method: 'POST', body: payload })
}

export function updatePocketItem(id: number, payload: PocketUpdatePayload): Promise<PocketItem> {
  return apiRequest<PocketItem>(`/api/pocket/${id}`, { method: 'PATCH', body: payload })
}

export function deletePocketItem(id: number): Promise<{ ok: boolean; id: number }> {
  return apiRequest<{ ok: boolean; id: number }>(`/api/pocket/${id}`, { method: 'DELETE' })
}

export type DictionaryEntry = {
  headword: string
  pos: string
  pos_ru: string
  senses: string[][]
}

export type DictionaryLookup = {
  lemma: string
  matched: string | null
  found: boolean
  entries: DictionaryEntry[]
}

export function lookupDictionary(lemma: string): Promise<DictionaryLookup> {
  return apiRequest<DictionaryLookup>(`/api/dictionary/lookup?lemma=${encodeURIComponent(lemma)}`)
}

export type LlmProviderInfo = {
  id: string
  label: string
  default_model: string
}

export type LlmUsage = {
  requests: number
  tokens_in: number
  tokens_out: number
}

export type LlmSettings = {
  provider: string
  model: string
  default_model: string
  has_key: boolean
  keys: Record<string, boolean>
  usage: LlmUsage
  providers: LlmProviderInfo[]
}

export type LlmTestResult = {
  ok: boolean
  provider: string
  model: string
  latency_ms: number
  tokens_in: number
  tokens_out: number
}

export type LlmTranslationBase = {
  translation: string
  note: string
  cached: boolean
  provider: string
  model: string
}

export type WordTranslation = LlmTranslationBase & {
  other_meanings: string[]
}

export type PhraseTranslation = LlmTranslationBase

export function getLlmSettings(): Promise<LlmSettings> {
  return apiRequest<LlmSettings>('/api/llm/settings')
}

export function saveLlmSettings(payload: {
  provider: string
  model: string
  api_key?: string
}): Promise<LlmSettings> {
  return apiRequest<LlmSettings>('/api/llm/settings', { method: 'PUT', body: payload })
}

export function clearLlmKey(provider: string): Promise<LlmSettings> {
  return apiRequest<LlmSettings>(`/api/llm/key?provider=${encodeURIComponent(provider)}`, {
    method: 'DELETE',
  })
}

export function testLlmConnection(): Promise<LlmTestResult> {
  return apiRequest<LlmTestResult>('/api/llm/test', { method: 'POST' })
}

export type WordTranslatePayload = {
  lemma: string
  form?: string
  context?: string
  pos_ru?: string
  labels?: string[]
}

export function translateWordLlm(payload: WordTranslatePayload): Promise<WordTranslation> {
  return apiRequest<WordTranslation>('/api/llm/translate-word', { method: 'POST', body: payload })
}

export function translatePhraseLlm(text: string): Promise<PhraseTranslation> {
  return apiRequest<PhraseTranslation>('/api/llm/translate-phrase', { method: 'POST', body: { text } })
}

export function getSettings(): Promise<Record<string, string>> {
  return apiRequest<Record<string, string>>('/api/settings')
}

export function putSetting(key: string, value: string): Promise<{ key: string; value: string }> {
  return apiRequest<{ key: string; value: string }>(`/api/settings/${encodeURIComponent(key)}`, {
    method: 'PUT',
    body: { value },
  })
}

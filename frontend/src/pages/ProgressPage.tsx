import { useEffect, useState } from 'react'
import { BookOpen, Flame, Languages, RefreshCw, Wallet } from 'lucide-react'
import { PageHeader } from '../components/PageHeader'
import {
  getProgress,
  type ProgressActivity,
  type ProgressData,
  type ProgressDay,
  type ProgressVocabulary,
} from '../lib/api'
import { formatDate, formatWords, pluralRu } from '../lib/format'
import { navigate } from '../lib/router'

function shortDate(iso: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso)
  return match ? `${match[3]}.${match[2]}` : iso
}

function SummaryCard({
  icon: Icon,
  label,
  value,
  hint,
}: {
  icon: typeof BookOpen
  label: string
  value: number
  hint: string
}) {
  return (
    <div className="rounded-2xl bg-white dark:bg-stone-900 p-4 shadow-sm ring-1 ring-stone-200/80 dark:ring-stone-800 sm:p-5">
      <div className="flex items-center gap-2 text-xs font-medium text-stone-500 dark:text-stone-400">
        <Icon className="size-4 shrink-0 text-[#11457e] dark:text-sky-300" strokeWidth={1.9} />
        <span>{label}</span>
      </div>
      <p className="mt-2.5 text-3xl font-semibold tabular-nums tracking-tight text-stone-900 dark:text-stone-100">{value}</p>
      <p className="mt-1 text-xs leading-relaxed text-stone-500 dark:text-stone-400">{hint}</p>
    </div>
  )
}

function heatColor(count: number, future: boolean): string {
  if (future) return 'bg-stone-50 dark:bg-stone-800/40'
  if (count <= 0) return 'bg-stone-100 dark:bg-stone-800'
  if (count === 1) return 'bg-emerald-200 dark:bg-emerald-900'
  if (count <= 3) return 'bg-emerald-400 dark:bg-emerald-700'
  if (count <= 6) return 'bg-emerald-500 dark:bg-emerald-500'
  return 'bg-emerald-700 dark:bg-emerald-300'
}

function dayTooltip(day: ProgressDay, future: boolean): string {
  if (future) return formatDate(day.date)
  if (day.count === 0) return `${formatDate(day.date)} — без занятий`
  return `${formatDate(day.date)} — событий: ${day.count}`
}

function ActivityHeatmap({ activity }: { activity: ProgressActivity }) {
  const weekdayLabels = ['Пн', '', 'Ср', '', 'Пт', '', 'Вс']
  return (
    <div>
      <div className="flex items-start gap-2 overflow-x-auto pb-1">
        <div className="grid shrink-0 grid-rows-7 gap-1" aria-hidden="true">
          {weekdayLabels.map((label, index) => (
            <span
              key={index}
              className="flex h-3.5 w-5 items-center text-[10px] leading-none text-stone-400 dark:text-stone-500 sm:h-4"
            >
              {label}
            </span>
          ))}
        </div>
        <div
          className="grid shrink-0 grid-flow-col grid-rows-7 gap-1"
          role="img"
          aria-label="Тепловая карта активности за 12 недель"
        >
          {activity.days.map((day) => {
            const future = day.date > activity.today
            return (
              <div
                key={day.date}
                title={dayTooltip(day, future)}
                className={`size-3.5 rounded-[3px] sm:size-4 ${heatColor(day.count, future)}`}
              />
            )
          })}
        </div>
      </div>
      <div className="mt-4 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 text-xs text-stone-500 dark:text-stone-400">
        <span>
          12 недель · {formatDate(activity.start)} — {formatDate(activity.today)}
        </span>
        <span className="inline-flex items-center gap-1.5">
          меньше
          {[0, 1, 2, 5, 8].map((level) => (
            <span
              key={level}
              className={`size-3 rounded-[3px] ${heatColor(level === 0 ? 0 : level, false)}`}
            />
          ))}
          больше
        </span>
      </div>
      <p className="mt-3 text-xs leading-relaxed text-stone-500 dark:text-stone-400">
        Учебный день — есть перевод слова или фразы, добавление слова в карман, отметка «знаю» или
        дочитанный текст. Открытие текста и снятие отметки «знаю» активность не увеличивают.
      </p>
    </div>
  )
}

function VocabularyChart({ vocabulary }: { vocabulary: ProgressVocabulary }) {
  const points = vocabulary.series
  if (points.length === 0) {
    return (
      <div className="mt-4 rounded-xl border border-dashed border-stone-200 dark:border-stone-700 bg-stone-50/70 dark:bg-stone-800/50 px-4 py-5 text-sm leading-relaxed text-stone-500 dark:text-stone-400">
        Добавь первое слово в карман — здесь появится кривая роста словаря: сколько слов когда-либо
        попало в карман и сколько из них ты отмечал знакомыми.
      </div>
    )
  }

  const width = 640
  const height = 230
  const left = 38
  const right = 16
  const top = 16
  const bottom = 30
  const plotWidth = width - left - right
  const plotHeight = height - top - bottom
  const maxY = Math.max(1, vocabulary.total_added, vocabulary.total_known_ever)
  const ticks = Array.from(new Set([0, Math.round(maxY / 2), maxY]))

  const xAt = (index: number) =>
    points.length === 1 ? left + plotWidth / 2 : left + (index / (points.length - 1)) * plotWidth
  const yAt = (value: number) => top + plotHeight - (value / maxY) * plotHeight
  const linePath = (key: 'added' | 'known') =>
    points.map((point, index) => `${index === 0 ? 'M' : 'L'}${xAt(index).toFixed(1)},${yAt(point[key]).toFixed(1)}`).join(' ')
  const addedPath = linePath('added')
  const knownPath = linePath('known')
  const baseY = top + plotHeight
  const areaPath =
    points.length > 1
      ? `${addedPath} L${xAt(points.length - 1).toFixed(1)},${baseY} L${xAt(0).toFixed(1)},${baseY} Z`
      : ''
  const last = points[points.length - 1]

  return (
    <>
      <div className="mt-4 flex flex-wrap gap-x-5 gap-y-1.5 text-xs text-stone-600 dark:text-stone-300">
        <span className="inline-flex items-center gap-2">
          <span className="h-0.5 w-4 rounded bg-[#11457e] dark:bg-sky-400" />
          Добавлено в карман: <span className="font-semibold tabular-nums text-stone-900 dark:text-stone-100">{vocabulary.total_added}</span>
        </span>
        <span className="inline-flex items-center gap-2">
          <span className="h-0.5 w-4 rounded bg-emerald-600 dark:bg-emerald-400" />
          Когда-либо отмечено «знаю»:{' '}
          <span className="font-semibold tabular-nums text-stone-900 dark:text-stone-100">{vocabulary.total_known_ever}</span>
        </span>
      </div>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="mt-2 h-auto w-full"
        role="img"
        aria-label="Накопительная кривая роста словаря"
      >
        {ticks.map((tick) => (
          <g key={tick}>
            <line
              x1={left}
              y1={yAt(tick)}
              x2={width - right}
              y2={yAt(tick)}
              strokeWidth="1"
              className="stroke-stone-200 dark:stroke-stone-700"
            />
            <text
              x={left - 8}
              y={yAt(tick) + 3.5}
              textAnchor="end"
              fontSize="10"
              className="fill-stone-400 dark:fill-stone-500"
            >
              {tick}
            </text>
          </g>
        ))}
        {areaPath && (
          <path d={areaPath} className="fill-[#11457e] opacity-[0.06] dark:fill-sky-400 dark:opacity-10" />
        )}
        <path
          d={addedPath}
          fill="none"
          strokeWidth="2.5"
          strokeLinejoin="round"
          strokeLinecap="round"
          className="stroke-[#11457e] dark:stroke-sky-400"
        />
        <path
          d={knownPath}
          fill="none"
          strokeWidth="2.5"
          strokeLinejoin="round"
          strokeLinecap="round"
          className="stroke-emerald-600 dark:stroke-emerald-400"
        />
        <circle
          cx={xAt(points.length - 1)}
          cy={yAt(last.added)}
          r="4"
          strokeWidth="2.5"
          className="fill-white stroke-[#11457e] dark:fill-stone-900 dark:stroke-sky-400"
        />
        <circle
          cx={xAt(points.length - 1)}
          cy={yAt(last.known)}
          r="4"
          strokeWidth="2.5"
          className="fill-white stroke-emerald-600 dark:fill-stone-900 dark:stroke-emerald-400"
        />
        <text
          x={xAt(0)}
          y={height - 8}
          textAnchor={points.length === 1 ? 'middle' : 'start'}
          fontSize="10"
          className="fill-stone-400 dark:fill-stone-500"
        >
          {shortDate(points[0].date)}
        </text>
        {points.length > 1 && (
          <text
            x={xAt(points.length - 1)}
            y={height - 8}
            textAnchor="end"
            fontSize="10"
            className="fill-stone-400 dark:fill-stone-500"
          >
            {shortDate(points[points.length - 1].date)}
          </text>
        )}
      </svg>
      <p className="mt-2 text-xs leading-relaxed text-stone-500 dark:text-stone-400">
        Кривая накопительная: каждое слово учитывается один раз. Если снять отметку «знаю», слово
        пропадёт из текущего счётчика «знаю», но останется на зелёной кривой — она показывает слова,
        которые ты когда-либо отмечал знакомыми.
      </p>
    </>
  )
}

function CardHeader({ title, subtitle }: { title: string; subtitle: string }) {
  return (
    <div>
      <h2 className="text-sm font-semibold text-stone-900 dark:text-stone-100">{title}</h2>
      <p className="mt-0.5 text-xs leading-relaxed text-stone-500 dark:text-stone-400">{subtitle}</p>
    </div>
  )
}

export function ProgressPage() {
  const [data, setData] = useState<ProgressData | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [reloadTick, setReloadTick] = useState(0)

  useEffect(() => {
    let cancelled = false
    setLoadError(null)
    getProgress()
      .then((result) => {
        if (!cancelled) setData(result)
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setLoadError(err instanceof Error ? err.message : 'Не удалось загрузить прогресс.')
        }
      })
    return () => {
      cancelled = true
    }
  }, [reloadTick])

  const retry = () => {
    setData(null)
    setReloadTick((n) => n + 1)
  }

  return (
    <>
      <PageHeader
        title="Прогресс"
        description="Сводка, активность, понятность текстов и рост словаря — всё считается локально."
      />

      {loadError ? (
        <section className="rounded-2xl bg-red-50 dark:bg-red-950/40 px-5 py-5 ring-1 ring-red-100 dark:ring-red-900/70">
          <p className="text-sm font-medium text-red-800 dark:text-red-300">Не удалось загрузить прогресс</p>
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
      ) : data === null ? (
        <div className="space-y-4" aria-hidden="true">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {[0, 1, 2, 3].map((n) => (
              <div key={n} className="h-[112px] animate-pulse rounded-2xl bg-white dark:bg-stone-900 ring-1 ring-stone-200/80 dark:ring-stone-800" />
            ))}
          </div>
          <div className="h-[220px] animate-pulse rounded-2xl bg-white dark:bg-stone-900 ring-1 ring-stone-200/80 dark:ring-stone-800" />
          <div className="h-[320px] animate-pulse rounded-2xl bg-white dark:bg-stone-900 ring-1 ring-stone-200/80 dark:ring-stone-800" />
        </div>
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <SummaryCard
              icon={BookOpen}
              label="Дочитано текстов"
              value={data.summary.texts_finished_total}
              hint={`за неделю: ${data.summary.texts_finished_week}`}
            />
            <SummaryCard
              icon={Wallet}
              label="Слов в кармане"
              value={data.summary.pocket_words}
              hint={`из них «знаю»: ${data.summary.pocket_known}`}
            />
            <SummaryCard
              icon={Languages}
              label="Уникальных слов переведено"
              value={data.summary.unique_words_looked_up}
              hint="по кликам в читалке"
            />
            <SummaryCard
              icon={Flame}
              label="Серия дней"
              value={data.summary.streak_days}
              hint={`лучшая: ${data.summary.best_streak_days} · учебных дней: ${data.summary.study_days_total}`}
            />
          </div>

          <section className="rounded-2xl bg-white dark:bg-stone-900 p-5 shadow-sm ring-1 ring-stone-200/80 dark:ring-stone-800 sm:p-6">
            <CardHeader
              title="Активность за 12 недель"
              subtitle="Каждая клетка — день; цвет тем насыщеннее, чем больше учебных событий."
            />
            <div className="mt-4">
              <ActivityHeatmap activity={data.activity} />
            </div>
          </section>

          <section className="rounded-2xl bg-white dark:bg-stone-900 p-5 shadow-sm ring-1 ring-stone-200/80 dark:ring-stone-800 sm:p-6">
            <CardHeader title="Рост словаря" subtitle="Уникальные слова за всё время — накопительно." />
            <VocabularyChart vocabulary={data.vocabulary} />
          </section>

          <div className="grid gap-4 md:grid-cols-2">
            <section className="rounded-2xl bg-white dark:bg-stone-900 p-5 shadow-sm ring-1 ring-stone-200/80 dark:ring-stone-800 sm:p-6">
              <CardHeader
                title="Понятность текстов"
                subtitle="Средняя доля знакомых слов в последних 10 дочитанных текстах с оценкой."
              />
              {data.comprehension.average_percent === null ? (
                <p className="mt-4 rounded-xl border border-dashed border-stone-200 dark:border-stone-700 bg-stone-50/70 dark:bg-stone-800/50 px-4 py-4 text-sm leading-relaxed text-stone-500 dark:text-stone-400">
                  Пока нет дочитанных текстов с оценкой понятности. Дочитай текст, когда в кармане уже есть
                  слова, — Kapsa посчитает долю знакомых слов.
                </p>
              ) : (
                <>
                  <p className="mt-4 text-4xl font-semibold tabular-nums tracking-tight text-stone-900 dark:text-stone-100">
                    {Math.round(data.comprehension.average_percent)}%
                  </p>
                  <p className="mt-1 text-sm text-stone-500 dark:text-stone-400">
                    по {data.comprehension.texts_count}{' '}
                    {pluralRu(
                      data.comprehension.texts_count,
                      'дочитанному тексту',
                      'дочитанным текстам',
                      'дочитанным текстам',
                    )}
                  </p>
                  <div className="mt-3 h-2 overflow-hidden rounded-full bg-stone-100 dark:bg-stone-800">
                    <div
                      className="h-full rounded-full bg-emerald-500"
                      style={{
                        width: `${Math.min(100, Math.max(0, data.comprehension.average_percent))}%`,
                      }}
                    />
                  </div>
                  <p className="mt-3 text-xs leading-relaxed text-stone-500 dark:text-stone-400">
                    Знакомыми считаются слова из кармана и все слова, которые ты не открывал в этом
                    тексте; незнакомые — только открытые слова, которых нет в кармане.
                  </p>
                </>
              )}
            </section>

            <section className="rounded-2xl bg-white dark:bg-stone-900 p-5 shadow-sm ring-1 ring-stone-200/80 dark:ring-stone-800 sm:p-6">
              <CardHeader
                title="Слова-прилипалы"
                subtitle="Переводились 3+ раза, но так и не попали в карман."
              />
              {data.sticky_words.length === 0 ? (
                <p className="mt-4 rounded-xl border border-dashed border-stone-200 dark:border-stone-700 bg-stone-50/70 dark:bg-stone-800/50 px-4 py-4 text-sm leading-relaxed text-stone-500 dark:text-stone-400">
                  Таких слов пока нет. Слова, которые переводятся трижды и чаще, но не добавлены в карман,
                  появятся здесь.
                </p>
              ) : (
                <ul className="mt-3 divide-y divide-stone-100 dark:divide-stone-800">
                  {data.sticky_words.map((word) => (
                    <li key={word.lemma} className="flex items-center justify-between gap-3 py-2.5">
                      <span className="min-w-0 break-words text-[15px] font-medium text-stone-900 dark:text-stone-100">
                        {word.lemma}
                      </span>
                      <span className="shrink-0 text-right text-xs leading-relaxed text-stone-500 dark:text-stone-400">
                        {word.lookups} {pluralRu(word.lookups, 'раз', 'раза', 'раз')}
                        <br />
                        последний: {formatDate(word.last_day)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>

          <section className="rounded-2xl bg-white dark:bg-stone-900 p-5 shadow-sm ring-1 ring-stone-200/80 dark:ring-stone-800 sm:p-6">
            <CardHeader
              title="История текстов"
              subtitle="Дочитанные тексты и их понятность. Нажми на текст, чтобы открыть его снова."
            />
            {data.history.length === 0 ? (
              <p className="mt-4 rounded-xl border border-dashed border-stone-200 dark:border-stone-700 bg-stone-50/70 dark:bg-stone-800/50 px-4 py-4 text-sm leading-relaxed text-stone-500 dark:text-stone-400">
                Пока нет дочитанных текстов. Открой текст в читалке и нажми «Дочитал — в статистику» —
                он появится здесь.
              </p>
            ) : (
              <ul className="mt-2 divide-y divide-stone-100 dark:divide-stone-800">
                {data.history.map((item) => (
                  <li key={item.id}>
                    <button
                      type="button"
                      onClick={() => navigate(`reader/${item.id}`)}
                      className="flex w-full flex-wrap items-center justify-between gap-x-3 gap-y-1.5 rounded-xl px-2 py-3 text-left transition-colors hover:bg-stone-50 dark:hover:bg-stone-800/60"
                    >
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-medium text-stone-900 dark:text-stone-100">{item.title}</span>
                        <span className="mt-0.5 block text-xs text-stone-500 dark:text-stone-400">
                          {item.finished_at ? `дочитан ${formatDate(item.finished_at)}` : 'дочитан'}
                          {item.source ? ` · ${item.source}` : ''}
                          {item.word_count ? ` · ${formatWords(item.word_count)}` : ''}
                        </span>
                      </span>
                      <span className="shrink-0">
                        {item.comprehension != null ? (
                          <span className="rounded-full bg-emerald-50 dark:bg-emerald-950/40 px-2.5 py-1 text-xs font-medium text-emerald-700 dark:text-emerald-300">
                            {Math.round(item.comprehension * 100)}% знакомых
                          </span>
                        ) : (
                          <span className="text-xs text-stone-400 dark:text-stone-500">без оценки</span>
                        )}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}
    </>
  )
}

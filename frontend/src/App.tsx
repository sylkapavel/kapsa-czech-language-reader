import type { LucideIcon } from 'lucide-react'
import { ChartColumn, Compass, Library, LoaderCircle, Settings, Wallet } from 'lucide-react'
import { navigate, useRoute, type Route, type TabKey } from './lib/router'
import { useHealth, type HealthState } from './lib/useHealth'
import { DiscoverPage } from './pages/DiscoverPage'
import { LibraryPage } from './pages/LibraryPage'
import { PocketPage } from './pages/PocketPage'
import { ProgressPage } from './pages/ProgressPage'
import { ReaderPage } from './pages/ReaderPage'
import { SettingsPage } from './pages/SettingsPage'

type NavItem = {
  key: TabKey
  label: string
  icon: LucideIcon
}

const MAIN_NAV: NavItem[] = [
  { key: 'library', label: 'Библиотека', icon: Library },
  { key: 'discover', label: 'Что почитать', icon: Compass },
  { key: 'pocket', label: 'Карман', icon: Wallet },
  { key: 'progress', label: 'Прогресс', icon: ChartColumn },
]

const SETTINGS_NAV: NavItem = { key: 'settings', label: 'Настройки', icon: Settings }

function tabForRoute(route: Route): TabKey | null {
  switch (route.name) {
    case 'library':
    case 'discover':
    case 'pocket':
    case 'progress':
    case 'settings':
      return route.name
    default:
      return null
  }
}

function Brand() {
  return (
    <button type="button" onClick={() => navigate('library')} className="flex items-center gap-3 text-left">
      <span className="relative grid size-9 shrink-0 place-items-center rounded-xl bg-[#11457e] text-base font-bold text-white shadow-sm">
        K
        <span className="absolute -right-0.5 -top-0.5 size-2.5 rounded-full bg-[#d7141a] ring-2 ring-white" />
      </span>
      <span className="leading-tight">
        <span className="block text-[15px] font-semibold tracking-tight text-stone-900">Kapsa</span>
        <span className="block text-xs text-stone-500">чешский под рукой</span>
      </span>
    </button>
  )
}

type NavLinkProps = {
  item: NavItem
  active: boolean
  mobile?: boolean
}

function NavLink({ item, active, mobile = false }: NavLinkProps) {
  const Icon = item.icon
  return (
    <button
      type="button"
      onClick={() => navigate(item.key)}
      className={[
        'flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-colors',
        mobile ? 'shrink-0 whitespace-nowrap' : 'w-full',
        active
          ? 'bg-stone-900 text-stone-50 shadow-sm'
          : 'text-stone-600 hover:bg-stone-100 hover:text-stone-900',
      ].join(' ')}
    >
      <Icon className="size-[18px] shrink-0" strokeWidth={2} />
      <span>{item.label}</span>
    </button>
  )
}

function ServerStatus({ state }: { state: HealthState }) {
  if (state.kind === 'checking') {
    return (
      <div className="flex items-center gap-2 px-3 py-1.5 text-xs text-stone-500">
        <LoaderCircle className="size-3.5 animate-spin" />
        <span>Проверяю сервер…</span>
      </div>
    )
  }

  if (state.kind === 'ok') {
    return (
      <div className="flex items-center gap-2 px-3 py-1.5 text-xs text-stone-500">
        <span className="size-2 shrink-0 rounded-full bg-emerald-500 ring-[3px] ring-emerald-500/15" />
        <span>Сервер на связи</span>
        <span className="ml-auto text-stone-400">v{state.health.version}</span>
      </div>
    )
  }

  return (
    <div className="flex items-center gap-2 px-3 py-1.5 text-xs text-stone-500">
      <span className="size-2 shrink-0 rounded-full bg-red-500 ring-[3px] ring-red-500/15" />
      <span>Сервер недоступен</span>
    </div>
  )
}

function ServerDot({ state }: { state: HealthState }) {
  const color =
    state.kind === 'ok' ? 'bg-emerald-500' : state.kind === 'error' ? 'bg-red-500' : 'bg-stone-300'
  const title =
    state.kind === 'ok'
      ? 'Сервер на связи'
      : state.kind === 'error'
        ? 'Сервер недоступен'
        : 'Проверяю сервер…'
  return <span title={title} className={`size-2.5 shrink-0 rounded-full ${color}`} />
}

function NotFound({ raw }: { raw: string }) {
  return (
    <div className="rounded-2xl bg-white p-8 text-center shadow-sm ring-1 ring-stone-200/80">
      <p className="text-sm text-stone-500">
        Страница <span className="font-mono text-stone-700">#{raw}</span> не найдена.
      </p>
      <button
        type="button"
        onClick={() => navigate('library')}
        className="mt-4 inline-flex items-center rounded-xl bg-stone-900 px-4 py-2 text-sm font-medium text-stone-50 transition-colors hover:bg-stone-800"
      >
        В библиотеку
      </button>
    </div>
  )
}

function renderPage(route: Route, health: HealthState, onRecheck: () => void) {
  switch (route.name) {
    case 'library':
      return <LibraryPage />
    case 'discover':
      return <DiscoverPage />
    case 'pocket':
      return <PocketPage />
    case 'progress':
      return <ProgressPage />
    case 'settings':
      return <SettingsPage health={health} onRecheck={onRecheck} />
    case 'reader':
      return <ReaderPage id={route.id} />
    case 'unknown':
      return <NotFound raw={route.raw} />
  }
}

export default function App() {
  const route = useRoute()
  const { state: health, check } = useHealth()
  const activeTab = tabForRoute(route)

  return (
    <div className="min-h-screen bg-stone-100 text-stone-900 antialiased">
      <aside className="fixed inset-y-0 left-0 z-20 hidden w-64 flex-col border-r border-stone-200/80 bg-white md:flex">
        <div className="px-5 pb-6 pt-6">
          <Brand />
        </div>
        <nav className="flex-1 space-y-1 px-3">
          {MAIN_NAV.map((item) => (
            <NavLink key={item.key} item={item} active={activeTab === item.key} />
          ))}
        </nav>
        <div className="space-y-1 border-t border-stone-200/80 px-3 py-4">
          <ServerStatus state={health} />
          <NavLink item={SETTINGS_NAV} active={activeTab === 'settings'} />
        </div>
      </aside>

      <div className="md:pl-64">
        <header className="sticky top-0 z-10 border-b border-stone-200/80 bg-white/90 backdrop-blur md:hidden">
          <div className="flex items-center justify-between px-4 pb-3 pt-3">
            <Brand />
            <ServerDot state={health} />
          </div>
          <nav className="flex gap-1 overflow-x-auto px-2 pb-2">
            {[...MAIN_NAV, SETTINGS_NAV].map((item) => (
              <NavLink key={item.key} item={item} active={activeTab === item.key} mobile />
            ))}
          </nav>
        </header>

        <main className="mx-auto w-full max-w-3xl px-4 py-8 sm:px-6 md:px-10 md:py-12">
          {renderPage(route, health, check)}
        </main>
      </div>
    </div>
  )
}

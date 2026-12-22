import { Component, type ErrorInfo, type ReactNode } from 'react'
import { RefreshCw } from 'lucide-react'

type Props = { children: ReactNode }
type State = { hasError: boolean }

export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false }

  static getDerivedStateFromError(): State {
    return { hasError: true }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('Kapsa UI error:', error, info)
  }

  render() {
    if (!this.state.hasError) return this.props.children
    return (
      <div className="grid min-h-screen place-items-center bg-stone-100 px-4 text-stone-900 dark:bg-stone-950 dark:text-stone-100">
        <div className="w-full max-w-md rounded-2xl bg-white p-7 text-center shadow-sm ring-1 ring-stone-200/80 dark:bg-stone-900 dark:ring-stone-800">
          <h1 className="text-lg font-semibold">Что-то пошло не так</h1>
          <p className="mt-2 text-sm leading-relaxed text-stone-500 dark:text-stone-400">
            Интерфейс столкнулся с неожиданной ошибкой. Библиотека, карман и прогресс сохранены в
            локальной базе — просто перезагрузи страницу.
          </p>
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="mt-5 inline-flex items-center gap-2 rounded-xl bg-[#11457e] px-4 py-2.5 text-sm font-medium text-white shadow-sm transition-colors hover:bg-[#0d3764] dark:bg-sky-700 dark:hover:bg-sky-600"
          >
            <RefreshCw className="size-4" />
            Перезагрузить
          </button>
        </div>
      </div>
    )
  }
}

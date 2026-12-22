import { useCallback, useEffect, useState } from 'react'
import { getHealth, type Health } from './api'

export type HealthState =
  | { kind: 'checking' }
  | { kind: 'ok'; health: Health }
  | { kind: 'error'; message: string }

export function useHealth() {
  const [state, setState] = useState<HealthState>({ kind: 'checking' })

  const check = useCallback(() => {
    let cancelled = false
    setState({ kind: 'checking' })

    getHealth()
      .then((health) => {
        if (!cancelled) setState({ kind: 'ok', health })
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setState({
            kind: 'error',
            message: err instanceof Error ? err.message : 'неизвестная ошибка',
          })
        }
      })

    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => check(), [check])

  return { state, check }
}

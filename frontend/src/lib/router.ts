import { useEffect, useState } from 'react'

export type TabKey = 'library' | 'discover' | 'pocket' | 'progress' | 'settings'

export type Route =
  | { name: TabKey }
  | { name: 'reader'; id: string }
  | { name: 'unknown'; raw: string }

export function parseHash(hash: string): Route {
  const raw = hash.replace(/^#\/?/, '').replace(/\/+$/, '')
  const [head, ...rest] = raw.split('/')
  switch (head) {
    case '':
    case 'library':
      return { name: 'library' }
    case 'discover':
      return { name: 'discover' }
    case 'pocket':
      return { name: 'pocket' }
    case 'progress':
      return { name: 'progress' }
    case 'settings':
      return { name: 'settings' }
    case 'reader':
      return rest[0] ? { name: 'reader', id: rest[0] } : { name: 'library' }
    default:
      return { name: 'unknown', raw }
  }
}

export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(() => parseHash(window.location.hash))

  useEffect(() => {
    const onHashChange = () => setRoute(parseHash(window.location.hash))
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  return route
}

export function navigate(path: string): void {
  const next = path.startsWith('#') ? path : `#/${path.replace(/^\/+/, '')}`
  if (window.location.hash === next) return
  window.location.hash = next
}

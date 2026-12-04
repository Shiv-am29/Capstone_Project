// The only module that calls fetch. It
//  - keeps the access token in memory (a module variable): never in localStorage,
//    sessionStorage, a cookie or the URL, so a page refresh signs the user out;
//  - sends the token only to the configured API origin;
//  - cancels every in-flight request of a session when that session ends;
//  - tells the app when the API rejects the token (HTTP 401).

// Empty (the default) means "same origin": in development Vite proxies /auth, /devices and
// /analytics to FastAPI (vite.config.ts). Set VITE_API_BASE_URL, for example
// http://127.0.0.1:8001, to call the API on another origin directly; FastAPI must then list
// this app's origin in CORS_ORIGINS. It is a public setting, never a place for a secret.
const configuredBase = String(import.meta.env.VITE_API_BASE_URL ?? '')
  .trim()
  .replace(/\/+$/, '')

function resolveApiOrigin(): string {
  if (!configuredBase) return window.location.origin
  try {
    const url = new URL(configuredBase)
    if (url.protocol === 'http:' || url.protocol === 'https:') return url.origin
  } catch {
    // Reported below with the other invalid values.
  }
  throw new Error('VITE_API_BASE_URL must be an absolute http(s) URL, for example http://127.0.0.1:8001')
}

const API_ORIGIN = resolveApiOrigin()

// Accepts only API paths such as /devices. A full URL, a protocol-relative one (//host)
// or a backslash could make the request, and the token with it, go to another site.
export function apiUrl(path: string): string {
  if (!path.startsWith('/') || path.startsWith('//') || path.includes('\\')) {
    throw new Error('API paths must start with a single "/"')
  }
  const target = `${configuredBase}${path}`
  // Resolve exactly as fetch will (the URL parser also drops tabs and line breaks).
  if (new URL(target, window.location.origin).origin !== API_ORIGIN) {
    throw new Error('Refusing to send a request to an origin other than the NetPulse API')
  }
  return target
}

interface Session {
  token: string
  // Aborted when the session ends, which cancels the requests still in flight.
  controller: AbortController
}

let session: Session | null = null
let onUnauthorized: (() => void) | null = null

export function startSession(token: string): void {
  endSession()
  session = { token, controller: new AbortController() }
}

export function endSession(): void {
  session?.controller.abort()
  session = null
}

// Called when an authenticated request is answered with 401: the token has expired or
// the account was disabled.
export function setUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorized = handler
}

export interface ApiRequestInit extends Omit<RequestInit, 'credentials' | 'cache'> {
  // True for the sign-in request, which carries no token and whose 401 means
  // "wrong password", not "session ended".
  anonymous?: boolean
}

export async function apiRequest(path: string, init: ApiRequestInit = {}): Promise<Response> {
  const { anonymous = false, signal, headers, ...rest } = init
  const current = anonymous ? null : session
  if (!anonymous && current === null) {
    // Signed out in the meantime (for example a request queued before the sign-out).
    throw new DOMException('Not signed in', 'AbortError')
  }

  const requestHeaders = new Headers(headers)
  requestHeaders.set('Accept', 'application/json')
  if (current) requestHeaders.set('Authorization', `Bearer ${current.token}`)

  const signals = [signal, current?.controller.signal].filter(
    (candidate): candidate is AbortSignal => candidate != null,
  )
  const response = await fetch(apiUrl(path), {
    ...rest,
    headers: requestHeaders,
    signal: signals.length > 0 ? AbortSignal.any(signals) : undefined,
    credentials: 'omit', // never send cookies
    cache: 'no-store', // authenticated answers are not kept by the browser cache
  })

  // Ignore a late 401 that belongs to a session that has already ended.
  if (response.status === 401 && current !== null && session === current) onUnauthorized?.()
  return response
}

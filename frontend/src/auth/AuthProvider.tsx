import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { endSession, setUnauthorizedHandler, startSession } from '../apiClient'
import { describeLoginError } from '../errors'
import { AuthContext } from './AuthContext'
import { fetchProfile, requestToken } from './authApi'
import type { AuthContextValue, Credentials, LoginOutcome, UserProfile } from './types'

const SESSION_ENDED = 'Your session has ended. Please sign in again.'
const SESSION_EXPIRED = 'Your session has expired. Please sign in again.'

// Holds who is signed in. The profile lives in React state and the access token inside
// the API client, both in memory only: nothing is written to localStorage, sessionStorage
// or a cookie, so reloading the page returns to the sign-in form.
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null)
  // When the access token stops working, in epoch milliseconds.
  const [expiresAt, setExpiresAt] = useState<number | null>(null)
  const [sessionNotice, setSessionNotice] = useState<string | null>(null)

  // Ends the session, which cancels the requests still in flight and drops the profile.
  // The dashboard disappears with the user, so its data goes with it.
  const closeSession = useCallback((notice: string | null) => {
    endSession()
    setUser(null)
    setExpiresAt(null)
    setSessionNotice(notice)
  }, [])

  // The API answered 401 to an authenticated request: the token expired or the account
  // was disabled.
  useEffect(() => {
    setUnauthorizedHandler(() => closeSession(SESSION_ENDED))
    return () => setUnauthorizedHandler(null)
  }, [closeSession])

  // Return to the sign-in form when the token expires, even if the user is idle.
  useEffect(() => {
    if (expiresAt === null) return
    const timer = setTimeout(() => closeSession(SESSION_EXPIRED), Math.max(expiresAt - Date.now(), 0))
    return () => clearTimeout(timer)
  }, [expiresAt, closeSession])

  const login = useCallback(async (credentials: Credentials): Promise<LoginOutcome> => {
    try {
      const token = await requestToken(credentials)
      startSession(token.access_token)
      const profile = await fetchProfile()
      setSessionNotice(null)
      setUser(profile)
      setExpiresAt(Date.now() + token.expires_in * 1000)
      return { ok: true }
    } catch (error: unknown) {
      endSession()
      return { ok: false, message: describeLoginError(error) }
    }
  }, [])

  const logout = useCallback(() => closeSession(null), [closeSession])

  const refreshProfile = useCallback(async () => {
    try {
      setUser(await fetchProfile())
    } catch {
      // A 401 has already ended the session; any other failure keeps the profile we have.
    }
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({ user, sessionNotice, login, logout, refreshProfile }),
    [user, sessionNotice, login, logout, refreshProfile],
  )

  return <AuthContext value={value}>{children}</AuthContext>
}

import { useRef, useState, type FormEvent } from 'react'
import { LuActivity, LuCircleAlert, LuEye, LuEyeOff, LuInfo, LuLock, LuLogIn, LuUser } from 'react-icons/lu'
import { useAuth } from '../auth/useAuth'
import { Spinner } from './ui/Spinner'
import { FIELD_CLASSES, LABEL_CLASSES, buttonClasses } from './ui/styles'

const MAX_USERNAME_LENGTH = 64 // the API's limits for a sign-in request
const MAX_PASSWORD_LENGTH = 128

export function LoginPage() {
  const { login, sessionNotice } = useAuth()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const usernameRef = useRef<HTMLInputElement>(null)
  const passwordRef = useRef<HTMLInputElement>(null)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) return

    const name = username.trim()
    if (!name || !password) {
      setError('Enter your username and password.')
      if (!name) usernameRef.current?.focus()
      else passwordRef.current?.focus()
      return
    }

    setSubmitting(true)
    setError(null)
    const outcome = await login({ username: name, password })
    // On success the user is set and this page is replaced by the dashboard.
    if (!outcome.ok) {
      setError(outcome.message)
      setPassword('') // never keep a rejected password in the field
      setSubmitting(false)
      // The fields are read-only (not disabled) while a request runs, so they can take
      // focus right away.
      passwordRef.current?.focus()
    }
  }

  return (
    <main className="grid min-h-dvh place-items-center px-4 py-10">
      {/* The 1px gradient padding is the card's glowing border. */}
      <div className="w-full max-w-md animate-fade-up rounded-3xl bg-linear-to-br from-cyan-300/45 via-indigo-300/15 to-fuchsia-300/45 p-px shadow-2xl shadow-indigo-950/70">
        <section
          aria-labelledby="login-title"
          className="rounded-[calc(1.5rem-1px)] bg-ink-900/90 p-6 backdrop-blur-xl sm:p-8"
        >
          <div className="mb-8 flex items-center gap-3">
            <div
              aria-hidden="true"
              className="grid size-12 shrink-0 place-items-center rounded-2xl bg-linear-to-br from-cyan-400 via-indigo-500 to-fuchsia-500 text-white shadow-lg shadow-indigo-500/40"
            >
              <LuActivity className="size-6" />
            </div>
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-white">NetPulse</h1>
              <p className="text-sm text-slate-300">Network Monitoring Dashboard</p>
            </div>
          </div>

          <h2 id="login-title" className="text-xl font-semibold text-white">
            Sign in
          </h2>
          <p className="mt-1 text-sm text-slate-300">Sign in with your NetPulse account to view the network.</p>

          {/* The live region stays mounted so a new message is announced when it appears. */}
          <div role="status">
            {sessionNotice && (
              <p className="mt-4 flex animate-slide-down items-start gap-2.5 rounded-xl border border-sky-300/30 bg-sky-400/10 px-3.5 py-3 text-sm text-sky-100">
                <LuInfo className="mt-0.5 size-4 shrink-0 text-sky-300" />
                {sessionNotice}
              </p>
            )}
          </div>

          <form className="mt-6 space-y-5" noValidate aria-busy={submitting} onSubmit={handleSubmit}>
            {error && (
              <div
                className="flex animate-slide-down items-start gap-2.5 rounded-xl border border-rose-400/30 bg-rose-500/10 px-3.5 py-3 text-sm text-rose-100"
                role="alert"
              >
                <LuCircleAlert className="mt-0.5 size-4 shrink-0 text-rose-300" />
                {error}
              </div>
            )}

            <div className="space-y-1.5">
              <label htmlFor="login-username" className={LABEL_CLASSES}>
                Username
              </label>
              <div className="relative">
                <LuUser className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
                <input
                  id="login-username"
                  ref={usernameRef}
                  name="username"
                  type="text"
                  autoComplete="username"
                  autoCapitalize="none"
                  spellCheck={false}
                  maxLength={MAX_USERNAME_LENGTH}
                  value={username}
                  readOnly={submitting}
                  aria-required="true"
                  className={`${FIELD_CLASSES} pl-10`}
                  onChange={(event) => setUsername(event.target.value)}
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="login-password" className={LABEL_CLASSES}>
                Password
              </label>
              <div className="relative">
                <LuLock className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
                <input
                  id="login-password"
                  ref={passwordRef}
                  name="password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  autoCapitalize="none"
                  spellCheck={false}
                  maxLength={MAX_PASSWORD_LENGTH}
                  value={password}
                  readOnly={submitting}
                  aria-required="true"
                  className={`${FIELD_CLASSES} pl-10 pr-12`}
                  onChange={(event) => setPassword(event.target.value)}
                />
                <button
                  type="button"
                  className="absolute right-1.5 top-1/2 grid size-9 -translate-y-1/2 place-items-center rounded-lg text-slate-300 transition duration-200 hover:bg-white/10 hover:text-white disabled:opacity-50"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  aria-pressed={showPassword}
                  disabled={submitting}
                  onClick={() => setShowPassword((shown) => !shown)}
                >
                  {showPassword ? <LuEyeOff className="size-4" /> : <LuEye className="size-4" />}
                </button>
              </div>
            </div>

            <button type="submit" className={`${buttonClasses('primary')} w-full py-3`} disabled={submitting}>
              {submitting ? <Spinner /> : <LuLogIn className="size-4" />}
              {submitting ? 'Signing in…' : 'Sign in'}
            </button>
          </form>
        </section>
      </div>
    </main>
  )
}

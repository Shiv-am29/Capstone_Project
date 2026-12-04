import { useRef, useState, type FormEvent } from 'react'
import { useAuth } from '../auth/useAuth'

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
    <main className="login">
      <section className="login__card" aria-labelledby="login-title">
        <div className="brand login__brand">
          <div className="brand__logo" aria-hidden="true">
            NP
          </div>
          <div>
            <h1>NetPulse</h1>
            <p className="brand__tagline">Network Monitoring Dashboard</p>
          </div>
        </div>

        <h2 id="login-title" className="login__title">
          Sign in
        </h2>
        <p className="login__intro">Sign in with your NetPulse account to view the network.</p>

        {/* The live region stays mounted so a new message is announced when it appears. */}
        <div role="status">
          {sessionNotice && <p className="login__notice">{sessionNotice}</p>}
        </div>

        <form className="form" noValidate aria-busy={submitting} onSubmit={handleSubmit}>
          {error && (
            <div className="form__alert" role="alert">
              {error}
            </div>
          )}

          <div className="field">
            <label htmlFor="login-username">Username</label>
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
              onChange={(event) => setUsername(event.target.value)}
            />
          </div>

          <div className="field">
            <label htmlFor="login-password">Password</label>
            <div className="password-field">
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
                onChange={(event) => setPassword(event.target.value)}
              />
              <button
                type="button"
                className="password-field__toggle"
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                aria-pressed={showPassword}
                disabled={submitting}
                onClick={() => setShowPassword((shown) => !shown)}
              >
                {showPassword ? 'Hide' : 'Show'}
              </button>
            </div>
          </div>

          <button type="submit" className="button button--primary login__submit" disabled={submitting}>
            {submitting ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
      </section>
    </main>
  )
}

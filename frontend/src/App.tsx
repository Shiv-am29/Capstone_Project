import { IconContext } from 'react-icons'
import { useAuth } from './auth/useAuth'
import { LoginPage } from './components/LoginPage'
import { AuroraBackground } from './components/ui/AuroraBackground'
import Dashboard from './Dashboard'

// Every icon is decoration next to a text label, so none is announced or focusable.
const ICON_DEFAULTS = { attr: { 'aria-hidden': 'true', focusable: 'false' } } as const

export default function App() {
  const { user } = useAuth()
  // The dashboard, and every protected request it makes, exists only while a user is
  // signed in. Signing out (or a rejected token) replaces it with the sign-in form.
  return (
    <IconContext.Provider value={ICON_DEFAULTS}>
      <div className="relative isolate min-h-dvh">
        <AuroraBackground />
        {user ? <Dashboard user={user} /> : <LoginPage />}
      </div>
    </IconContext.Provider>
  )
}

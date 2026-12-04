import './App.css'
import { useAuth } from './auth/useAuth'
import { LoginPage } from './components/LoginPage'
import Dashboard from './Dashboard'

export default function App() {
  const { user } = useAuth()
  // The dashboard, and every protected request it makes, exists only while a user is
  // signed in. Signing out (or a rejected token) replaces it with the sign-in form.
  return user ? <Dashboard user={user} /> : <LoginPage />
}

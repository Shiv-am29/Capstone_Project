import { createContext } from 'react'
import type { AuthContextValue } from './types'

// Null outside <AuthProvider>; useAuth() turns that into a clear error.
export const AuthContext = createContext<AuthContextValue | null>(null)

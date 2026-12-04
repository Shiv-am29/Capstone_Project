export const USER_ROLES = ['admin', 'viewer'] as const
export type UserRole = (typeof USER_ROLES)[number]

// Mirrors the FastAPI UserResponse. It never contains a password or a password hash.
export interface UserProfile {
  id: number
  username: string
  role: UserRole
  is_active: boolean
  created_at: string
}

// What the sign-in form submits. The password lives only in this object and in the
// form field until the request has been sent.
export interface Credentials {
  username: string
  password: string
}

// Mirrors the FastAPI TokenResponse.
export interface LoginToken {
  access_token: string
  token_type: 'bearer'
  expires_in: number
}

// The result of a sign-in attempt. `message` is safe to show to the user.
export type LoginOutcome = { ok: true } | { ok: false; message: string }

export interface AuthContextValue {
  // The signed-in user, or null. The access token is not exposed here: it stays inside
  // the API client, in memory.
  user: UserProfile | null
  // Why the user was returned to the sign-in page (session ended or expired), if they were.
  sessionNotice: string | null
  login: (credentials: Credentials) => Promise<LoginOutcome>
  logout: () => void
  // Asks the API who the token belongs to now, e.g. after a 403 shows the role changed.
  refreshProfile: () => Promise<void>
}

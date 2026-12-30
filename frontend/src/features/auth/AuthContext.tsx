import { useQueryClient } from '@tanstack/react-query'
import { createContext, type ReactNode, useContext, useEffect, useState } from 'react'
import { authApi } from '../../api/auth'
import { setSessionEndHandler } from '../../api/client'
import type { RegisterRequest, Role, Session, User } from '../../types'

interface Auth {
  user: User | null
  ready: boolean
  login: (email: string, password: string) => Promise<User>
  register: (input: RegisterRequest) => Promise<User>
  logout: () => Promise<void>
}
const AuthContext = createContext<Auth | null>(null)

export function useAuth(): Auth {
  const auth = useContext(AuthContext)
  if (!auth) throw new Error('useAuth needs an AuthProvider')
  return auth
}

export const homeFor: Record<Role, string> = {
  consumer: '/',
  merchant: '/merchant',
  catalogue_manager: '/merchant',
  supplier: '/supplier',
  requester: '/business',
  approver: '/business',
  operator: '/operations',
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queries = useQueryClient()
  const [user, setUser] = useState<User | null>(null)
  const [ready, setReady] = useState(false)

  // After a page reload the cookie is still there, so the session continues.
  useEffect(() => {
    authApi
      .me()
      .then(setUser)
      .catch(() => {})
      .finally(() => {
        setReady(true)
        setSessionEndHandler(() => {
          setUser(null)
          queries.clear()
        })
      })
  }, [queries])

  function begin(session: Session) {
    queries.clear() // never show the previous person's data
    setUser(session.user)
    return session.user
  }
  const value: Auth = {
    user,
    ready,
    login: async (email, password) => begin(await authApi.login(email, password)),
    register: async (input) => begin(await authApi.register(input)),
    logout: async () => {
      await authApi.logout().catch(() => {})
      setUser(null)
      queries.clear()
    },
  }
  return <AuthContext value={value}>{children}</AuthContext>
}

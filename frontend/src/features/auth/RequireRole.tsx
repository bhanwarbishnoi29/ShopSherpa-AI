import { Navigate, Outlet, useLocation } from 'react-router'
import { Loading } from '../../components/ui'
import type { Role } from '../../types'
import { homeFor, useAuth } from './AuthContext'

/** Hides screens from the wrong role. The real protection is on the server, which checks every request. */
export function RequireRole({ roles }: { roles: Role[] }) {
  const { user, ready } = useAuth()
  const location = useLocation()
  if (!ready) return <Loading />
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  if (!roles.includes(user.role)) return <Navigate to={homeFor[user.role]} replace />
  return <Outlet />
}

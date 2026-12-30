import { useAuth } from '../features/auth/AuthContext'
import { ShopLayout } from './ShopLayout'
import { WorkLayout } from './WorkLayout'

/** Screens such as Activity and AI agents are shared by several roles, each inside its own menu. */
export function AnyLayout() {
  const { user } = useAuth()
  return !user || user.role === 'consumer' ? <ShopLayout /> : <WorkLayout />
}

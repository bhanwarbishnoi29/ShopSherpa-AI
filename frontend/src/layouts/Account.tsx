import { Link, useNavigate } from 'react-router'
import { Button } from '../components/ui'
import { useAuth } from '../features/auth/AuthContext'
import { Bell } from './Bell'

export function Account() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  if (!user) return null
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
      <Bell />
      <Link to="/account" className="min-w-0 leading-tight hover:underline">
        <span className="block truncate font-medium">{user.full_name}</span>
        {user.organization_name !== user.full_name && (
          <span className="block truncate text-sm text-muted">{user.organization_name}</span>
        )}
      </Link>
      <Button
        look="plain"
        className="shrink-0 whitespace-nowrap"
        onClick={async () => {
          await logout()
          navigate('/login')
        }}
      >
        Sign out
      </Button>
    </div>
  )
}

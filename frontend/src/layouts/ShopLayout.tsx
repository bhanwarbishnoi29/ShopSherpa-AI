import { Link, NavLink, Outlet } from 'react-router'
import { useAuth } from '../features/auth/AuthContext'
import { Account } from './Account'
import { DemoBar } from './DemoBar'
import { Logo } from './Logo'

const LINKS = [
  ['/', 'Shop'],
  ['/cart', 'Cart'],
  ['/quotes', 'Approvals'],
  ['/orders', 'Orders'],
  ['/agents', 'My agents'],
]

export function ShopLayout() {
  const { user, ready } = useAuth()
  const links = user?.role === 'consumer' ? LINKS : LINKS.slice(0, 1)
  return (
    <>
      <a href="#main" className="sr-only focus:not-sr-only">
        Skip to content
      </a>
      <DemoBar />
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-8 gap-y-1 px-4 py-2">
          <Logo />
          <nav
            aria-label="Main"
            className="order-last flex w-full gap-1 overflow-x-auto md:order-none md:w-auto md:flex-1"
          >
            {links.map(([to, label]) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                className={({ isActive }) =>
                  `flex min-h-11 items-center whitespace-nowrap border-b-2 px-3 ${isActive ? 'border-indigo font-medium text-indigo' : 'border-transparent hover:border-line'}`
                }
              >
                {label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto">
            {user ? (
              <Account />
            ) : (
              ready && (
                <Link className="flex min-h-11 items-center font-medium text-indigo underline" to="/login">
                  Sign in
                </Link>
              )
            )}
          </div>
        </div>
      </header>
      <main id="main" className="mx-auto max-w-6xl px-4 py-8">
        <Outlet />
      </main>
    </>
  )
}

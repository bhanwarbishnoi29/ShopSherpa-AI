import { NavLink, Outlet } from 'react-router'
import { useAuth } from '../features/auth/AuthContext'
import type { Role } from '../types'
import { Account } from './Account'
import { DemoBar } from './DemoBar'
import { Logo } from './Logo'

type LinkItem = [to: string, label: string]
const DAILY: LinkItem[] = [
  ['/merchant/orders', 'Orders'],
  ['/merchant/returns', 'Returns'],
  ['/merchant/products', 'Products'],
  ['/merchant/offers', 'Offers and stock'],
  ['/merchant/feeds', 'Feeds'],
]
const SELLING: LinkItem[] = [...DAILY, ['/merchant/profile', 'Settings'], ['/team', 'Users']]
const BUYING: LinkItem[] = [
  ['/business', 'Dashboard'],
  ['/business/rfqs', 'Requests'],
  ['/business/orders', 'Purchase orders'],
  ['/business/reports', 'Reports and budgets'],
  ['/team', 'Team'],
]
const HISTORY: LinkItem = ['/activity', 'History']
const MENU: Record<Role, LinkItem[]> = {
  consumer: [],
  merchant: [['/merchant', 'Tasks'], ...SELLING, HISTORY],
  catalogue_manager: [['/merchant', 'Tasks'], ...DAILY, HISTORY],
  supplier: [
    ['/supplier', 'Quotation requests'],
    ['/supplier/orders', 'Purchase orders'],
    ['/merchant', 'Shop tasks'],
    ...SELLING,
    HISTORY,
  ],
  requester: [...BUYING, ['/shop', 'Search offers'], ['/agents', 'My agents'], HISTORY],
  approver: [...BUYING, HISTORY],
  operator: [
    ['/operations', 'Overview'],
    ['/operations/merchants', 'Merchants'],
    ['/operations/joins', 'Product joins'],
    ['/operations/agents', 'Agents'],
    ['/operations/cases', 'Disputes'],
    ['/operations/audit', 'History'],
  ],
}
const EXACT = ['/merchant', '/supplier', '/business', '/operations']

export function WorkLayout() {
  const { user } = useAuth()
  if (!user) return null
  return (
    <>
      <a href="#main" className="sr-only focus:not-sr-only">
        Skip to content
      </a>
      <DemoBar />
      <div className="lg:grid lg:min-h-[calc(100dvh-1.75rem)] lg:grid-cols-[15.5rem_minmax(0,1fr)]">
        <aside className="border-b border-line bg-white lg:border-b-0 lg:border-r">
          <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 lg:sticky lg:top-0 lg:block">
            <Logo />
            <nav aria-label="Main" className="order-last flex w-full gap-1 overflow-x-auto lg:mt-6 lg:block">
              {MENU[user.role].map(([to, label]) => (
                <NavLink
                  key={to}
                  to={to}
                  end={EXACT.includes(to)}
                  className={({ isActive }) =>
                    `flex min-h-11 items-center whitespace-nowrap rounded px-3 ${isActive ? 'bg-indigo-soft font-medium text-indigo' : 'hover:bg-paper'}`
                  }
                >
                  {label}
                </NavLink>
              ))}
            </nav>
            <div className="lg:mt-6 lg:border-t lg:border-line lg:pt-4">
              <Account />
            </div>
          </div>
        </aside>
        <main id="main" className="min-w-0 max-w-6xl px-4 py-8 lg:px-10">
          <Outlet />
        </main>
      </div>
    </>
  )
}

import { createBrowserRouter, type RouteObject } from 'react-router'
import { LinkButton, Notice, PageHeader } from '../components/ui'
import { LoginPage } from '../features/auth/LoginPage'
import { RegisterPage } from '../features/auth/RegisterPage'
import { RequireRole } from '../features/auth/RequireRole'
import { AnyLayout } from '../layouts/AnyLayout'
import { ShopLayout } from '../layouts/ShopLayout'
import { WorkLayout } from '../layouts/WorkLayout'
import type { Role } from '../types'

/** Each screen is loaded only when it is opened. */
const page = (
  path: string,
  load: () => Promise<Record<string, React.ComponentType>>,
  name: string,
): RouteObject => ({ path, lazy: async () => ({ Component: (await load())[name] }) })
const only = (roles: Role[], children: RouteObject[]): RouteObject => ({
  element: <RequireRole roles={roles} />,
  children,
})

const EVERYBODY: Role[] = [
  'consumer',
  'merchant',
  'catalogue_manager',
  'supplier',
  'requester',
  'approver',
  'operator',
]

const NotFound = () => (
  <>
    <PageHeader title="Page not found">Check the address, or go back to the start.</PageHeader>
    <LinkButton to="/">Go to the start</LinkButton>
  </>
)
const Crash = () => (
  <div className="p-8">
    <Notice tone="bad" title="This page stopped working">
      Reload the page. If it happens again, check the browser console.
    </Notice>
  </div>
)

export const router = createBrowserRouter([
  {
    errorElement: <Crash />,
    children: [
      { path: '/login', element: <LoginPage /> },
      { path: '/register', element: <RegisterPage /> },
      {
        element: <ShopLayout />,
        children: [
          page('/', () => import('../features/search/HomePage'), 'HomePage'),
          page('/search', () => import('../features/search/SearchPage'), 'SearchPage'),
          page('/products/:id', () => import('../features/catalogue/ProductPage'), 'ProductPage'),
          only(
            ['consumer'],
            [
              page('/cart', () => import('../features/quotes/CartPage'), 'CartPage'),
              page('/pay/:id', () => import('../features/checkout/PayPage'), 'PayPage'),
              page('/quotes', () => import('../features/quotes/QuotesPage'), 'QuotesPage'),
              page('/approve/:id', () => import('../features/quotes/ApprovalPage'), 'ApprovalPage'),
              page('/orders', () => import('../features/orders/OrdersPage'), 'OrdersPage'),
              page('/orders/:id', () => import('../features/orders/OrderPage'), 'OrderPage'),
            ],
          ),
        ],
      },
      {
        element: <AnyLayout />,
        children: [
          only(
            ['consumer', 'requester'],
            [
              page('/connect', () => import('../features/agents/ConnectPage'), 'ConnectPage'),
              page('/agents', () => import('../features/agents/AgentsPage'), 'AgentsPage'),
              page('/agents/:id', () => import('../features/agents/AgentPage'), 'AgentPage'),
            ],
          ),
          only(['requester'], [page('/shop', () => import('../features/search/HomePage'), 'HomePage')]),
          only(
            ['merchant', 'supplier', 'requester', 'approver'],
            [page('/team', () => import('../features/account/TeamPage'), 'TeamPage')],
          ),
          only(EVERYBODY, [
            page('/activity', () => import('../features/operations/ActivityPage'), 'ActivityPage'),
            page(
              '/notifications',
              () => import('../features/account/NotificationsPage'),
              'NotificationsPage',
            ),
            page('/account', () => import('../features/account/AccountPage'), 'AccountPage'),
          ]),
        ],
      },
      only(
        ['merchant', 'catalogue_manager', 'supplier'],
        [
          {
            element: <WorkLayout />,
            children: [
              page('/merchant', () => import('../features/merchant/DashboardPage'), 'DashboardPage'),
              page('/merchant/products', () => import('../features/merchant/ProductsPage'), 'ProductsPage'),
              page('/merchant/offers', () => import('../features/merchant/OffersPage'), 'OffersPage'),
              page('/merchant/profile', () => import('../features/merchant/ProfilePage'), 'ProfilePage'),
              page(
                '/merchant/orders',
                () => import('../features/merchant/MerchantOrdersPage'),
                'MerchantOrdersPage',
              ),
              page('/merchant/returns', () => import('../features/merchant/ReturnsPage'), 'ReturnsPage'),
              page('/merchant/feeds', () => import('../features/feeds/FeedsPage'), 'FeedsPage'),
              page('/merchant/feeds/:id', () => import('../features/feeds/FeedPage'), 'FeedPage'),
              only(
                ['supplier'],
                [
                  page('/supplier', () => import('../features/b2b/SupplierInboxPage'), 'SupplierInboxPage'),
                  page(
                    '/supplier/rfqs/:id',
                    () => import('../features/b2b/SupplierRfqPage'),
                    'SupplierRfqPage',
                  ),
                  page(
                    '/supplier/orders',
                    () => import('../features/b2b/SupplierOrdersPage'),
                    'SupplierOrdersPage',
                  ),
                ],
              ),
            ],
          },
        ],
      ),
      only(
        ['requester', 'approver'],
        [
          {
            element: <WorkLayout />,
            children: [
              page(
                '/business',
                () => import('../features/b2b/BusinessDashboardPage'),
                'BusinessDashboardPage',
              ),
              page('/business/rfqs', () => import('../features/b2b/RfqsPage'), 'RfqsPage'),
              page('/business/rfqs/new', () => import('../features/b2b/RfqFormPage'), 'RfqFormPage'),
              page('/business/rfqs/:id', () => import('../features/b2b/RfqPage'), 'RfqPage'),
              page('/business/rfqs/:id/edit', () => import('../features/b2b/RfqFormPage'), 'RfqFormPage'),
              page(
                '/business/orders',
                () => import('../features/b2b/PurchaseOrdersPage'),
                'PurchaseOrdersPage',
              ),
              page(
                '/business/orders/:id',
                () => import('../features/b2b/PurchaseOrderPage'),
                'PurchaseOrderPage',
              ),
              page('/business/reports', () => import('../features/b2b/ReportsPage'), 'ReportsPage'),
            ],
          },
        ],
      ),
      only(
        ['operator'],
        [
          {
            element: <WorkLayout />,
            children: [
              page('/operations', () => import('../features/operations/OverviewPage'), 'OverviewPage'),
              page(
                '/operations/merchants',
                () => import('../features/operations/MerchantsPage'),
                'MerchantsPage',
              ),
              page(
                '/operations/agents',
                () => import('../features/operations/AgentsReviewPage'),
                'AgentsReviewPage',
              ),
              page('/operations/joins', () => import('../features/operations/JoinsPage'), 'JoinsPage'),
              page('/operations/cases', () => import('../features/operations/CasesPage'), 'CasesPage'),
              page('/operations/audit', () => import('../features/operations/AuditPage'), 'AuditPage'),
            ],
          },
        ],
      ),
      { path: '*', element: <ShopLayout />, children: [{ path: '*', element: <NotFound /> }] },
    ],
  },
])

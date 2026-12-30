# Frontend architecture

React 19 with TypeScript, built with Vite. All paths start in `frontend/`.

## 1. Folder structure
```text
frontend/
├── index.html               the only HTML page; React fills it
├── vite.config.ts           development server, passes /api and /agent/v1 to port 8000
├── src/
│   ├── app/main.tsx         start: providers and router
│   ├── app/router.tsx       every address and who may open it
│   ├── layouts/             ShopLayout (buyers), WorkLayout (side menu for work), AnyLayout (picks one of them)
│   ├── features/            the screens, one folder for each topic
│   ├── components/          building blocks without business knowledge
│   ├── hooks/               useAction, useForm, useCategories
│   ├── api/                 every request to the backend
│   ├── types/               data types, generated from the backend
│   ├── utils/               money, dates, form rules
│   └── styles/index.css     colours, fonts, basic rules
└── e2e/                     browser tests with Playwright
```

## 2. Pages
| Folder | Screens | Addresses |
|---|---|---|
| `auth` | Sign in, create account | `/login`, `/register` |
| `search` | Home, results, compare | `/`, `/search` |
| `catalogue` | Product page with offers and price history | `/products/:id` |
| `quotes` | Cart, approval list, approval page | `/cart`, `/quotes`, `/approve/:id` |
| `checkout` | Simulated payment page | `/pay/:id` |
| `orders` | Order list, order with tracking and returns | `/orders`, `/orders/:id` |
| `agents` | My agents, activity, consent page | `/agents`, `/agents/:id`, `/connect` |
| `account` | Account, messages, team | `/account`, `/notifications`, `/team` |
| `merchant` | Tasks, orders, returns, products, offers, settings | `/merchant`, `/merchant/orders`, … |
| `feeds` | Feed list, mapping, run report | `/merchant/feeds`, `/merchant/feeds/:id` |
| `b2b` | Company dashboard, requests, comparison, purchase orders, reports, supplier pages | `/business`, `/business/rfqs/:id`, `/supplier`, … |
| `operations` | Overview, merchants, joins, agents, cases, history | `/operations`, … |

## 3. Important components
| File | Purpose |
|---|---|
| `components/ui.tsx` | Button, Input, Select, Panel, Notice, Empty, Loading: the same look everywhere |
| `components/Query.tsx` | One place for the loading and error state of every screen |
| `components/Table.tsx` | Tables that scroll inside themselves on a phone, and page buttons |
| `components/LandedCost.tsx` | The bar that shows goods, delivery and GST |
| `components/CodeField.tsx` | One-time code with the simulated SMS |
| `components/Toast.tsx` | Short messages after an action |
| `layouts/DemoBar.tsx` | The yellow line: "payments, text messages and delivery are simulated" |

## 4. Routing
`app/router.tsx` holds one list of addresses.
- `page(path, load, name)` loads a screen only when it is opened (lazy loading). The first page is therefore smaller.
- `only(roles, children)` puts screens behind `RequireRole`. A user with another role is sent to the own start page. A
  visitor goes to the sign-in page and returns afterwards.
- Search filters are part of the address (`/search?f=…`), so a search survives a reload and can be shared.

`RequireRole` is only for comfort. A person could change the program in the browser. Therefore the server checks each request again.

## 5. State management
| Kind of state | Where | Example |
|---|---|---|
| Data from the server | TanStack Query | Orders, offers, requests. Kept for 10 seconds, then loaded again when needed |
| Who is signed in | `AuthContext` (React context) | Name and role |
| Search | The address of the page | Category, budget, PIN code |
| A form while typing | `useForm` | Fields and their error texts |
| Small things of one screen | `useState` | Is a dialog open? |

No Redux. Almost all important data lives on the server, and TanStack Query is made for that.

`useAction` is used for every change: it sends the request, loads the visible data again, and shows a message. So no screen can forget it.

## 6. API communication
```mermaid
sequenceDiagram
  participant S as Screen
  participant H as useQuery or useAction
  participant A as src/api
  participant C as api/client.ts (Axios)
  participant B as Backend
  S->>H: I need the orders
  H->>A: checkoutApi.orders(page)
  A->>C: GET /orders
  C->>B: /api/v1/orders with the session cookie
  B-->>C: JSON, or an error with code and message
  C-->>H: data, or one kind of problem
  H-->>S: loading, error, or data
```
- `withCredentials: true` lets the browser send the cookie. The program itself cannot read it.
- If the server answers `NOT_AUTHENTICATED`, the client clears the data and the user goes to the sign-in page.
- Requests are repeated only when the server could not be reached. A refusal is not repeated.
- The files in `types/` are **generated** from the Pydantic schemas (`python -m scripts.make_types`). A backend test fails when they are old.

## 7. Form validation
`utils/validation.ts` holds Zod rules for PIN codes, e-mail, passwords, whole numbers and rupees. `useForm` checks them when the user sends the
form and shows the text next to the field. `rupees()` also changes "3,499" to 349900 paise.

The backend checks everything again with Pydantic. The check in the browser is quick help; the check on the server is the protection.

## 8. Authentication handling
1. At the start `AuthProvider` asks `GET /me`. If the cookie is still valid, the user stays signed in after a reload.
2. After sign-in, `homeFor` opens the start page of the role.
3. At sign-in and sign-out all stored data is deleted, so that nobody sees the data of the person before.
4. No password and no token is saved in the browser storage.

## 9. Role-based screens
| Role | Start page | Menu |
|---|---|---|
| Consumer | `/` | Shop, Cart, Approvals, Orders, My agents |
| Merchant owner | `/merchant` | Tasks, Orders, Returns, Products, Offers and stock, Feeds, Settings, Users, History |
| Catalogue manager | `/merchant` | The same without Settings and Users |
| Supplier | `/supplier` | Quotation requests, Purchase orders, and the merchant menu |
| Requester | `/business` | Dashboard, Requests, Purchase orders, Reports and budgets, Team, Search offers, My agents, History |
| Approver | `/business` | Dashboard, Requests, Purchase orders, Reports and budgets, Team, History |
| Operator | `/operations` | Overview, Merchants, Product joins, Agents, Disputes, History |

## 10. Responsive design
- Tailwind classes such as `md:` and `lg:` change the layout when there is more room. On a phone the side menu becomes a row on top.
- Wide tables scroll inside their own frame, not the whole page.
- Main buttons are at least 44 px high, so that they are easy to touch.
- A Playwright test opens the screens of five roles at 390, 768 and 1440 px and fails if a page is wider than the window or writes an error.
- Focus is visible, there is a "Skip to content" link, and animations stop when the user asks for less motion. A test with a screen reader
  was not done.

## 11. Design
Indigo for structure, marigold yellow only for delivery cost, green for good, red for problems. So the colour of the cost bar has a meaning.

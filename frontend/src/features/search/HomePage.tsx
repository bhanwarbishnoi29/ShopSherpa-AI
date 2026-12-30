import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { catalogueApi } from '../../api/catalogue'
import { Query } from '../../components/Query'
import { Pager } from '../../components/Table'
import { Section } from '../../components/ui'
import { useCategories } from '../../hooks/useCategories'
import type { SearchFilters } from '../../types'
import { AssistantBox } from '../assistant/AssistantBox'
import { useAuth } from '../auth/AuthContext'
import { ProductTile } from '../catalogue/ProductTile'
import { EMPTY, toQuery } from './filters'

export function HomePage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [page, setPage] = useState(1)
  const { top, leaves } = useCategories()
  const products = useQuery({
    queryKey: ['products', page],
    queryFn: () => catalogueApi.products({ page, page_size: 12 }),
  })
  const open = (filters: SearchFilters, text = '') =>
    navigate(
      `/search?${toQuery({ ...EMPTY, ...filters, deliver_to: filters.deliver_to ?? user?.pincode ?? null }, text)}`,
    )

  return (
    <>
      <section className="mb-12 pt-4 md:pt-8">
        <h1 className="mb-2 max-w-[18ch] text-4xl md:text-6xl" style={{ fontStretch: '78%' }}>
          What do you want to buy?
        </h1>
        <p className="mb-6 max-w-[60ch] text-lg text-muted">
          Write it the way you would say it, in English or Hindi. ShopSherpa compares sellers by the full cost
          at your door.
        </p>
        <AssistantBox examples onParsed={(text, parsed) => open(parsed.filters, text)} />
      </section>
      <Section title="Browse a category">
        <dl className="grid gap-x-8 gap-y-4 sm:grid-cols-2 lg:grid-cols-4">
          {top.map((t) => (
            <div key={t.slug}>
              <dt className="mb-1 text-muted">{t.name}</dt>
              {leaves
                .filter((c) => c.parent_slug === t.slug)
                .map((c) => (
                  <dd key={c.slug}>
                    <button
                      type="button"
                      onClick={() => open({ ...EMPTY, category: c.slug })}
                      className="min-h-11 font-display text-xl font-semibold text-indigo hover:underline"
                    >
                      {c.name}
                    </button>
                  </dd>
                ))}
            </div>
          ))}
        </dl>
      </Section>
      <Section title="All products">
        <Query query={products}>
          {(data) => (
            <>
              <ul className="grid gap-px overflow-hidden rounded border border-line bg-line sm:grid-cols-2 lg:grid-cols-3">
                {data.items.map((p) => (
                  <li key={p.id} className="bg-white">
                    <ProductTile product={p} />
                  </li>
                ))}
              </ul>
              <Pager data={data} onPage={setPage} />
            </>
          )}
        </Query>
      </Section>
      {!user && (
        <p>
          Selling something?{' '}
          <Link to="/register" className="text-indigo underline">
            Open a merchant account
          </Link>
        </p>
      )}
    </>
  )
}

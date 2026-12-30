import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { catalogueApi } from '../../api/catalogue'
import { fileUrl } from '../../api/client'
import { CostLegend } from '../../components/LandedCost'
import { Query } from '../../components/Query'
import { ReasonDialog } from '../../components/ReasonDialog'
import { Badge, Button, Empty, Input, Notice, PageHeader, Section, Select } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import { useCategories } from '../../hooks/useCategories'
import type { ProductDetail } from '../../types'
import { fullTitle, words } from '../../utils/format'
import { useAuth } from '../auth/AuthContext'
import { QuoteButton } from '../quotes/QuoteButton'
import { OfferRow } from '../search/OfferRow'
import { PriceHistoryChart } from './PriceHistoryChart'
import { ProductTile } from './ProductTile'

export function ProductPage() {
  const { id = '' } = useParams()
  const { user, ready } = useAuth()
  const [typed, setTyped] = useState<string | null>(null)
  const [asked, setAsked] = useState<{ pin: string; quantity: number } | null>(null)
  const [quantity, setQuantity] = useState('1')
  const pin = typed ?? user?.pincode ?? ''
  const used = asked ?? { pin: user?.pincode ?? '', quantity: 1 }
  const product = useQuery({
    queryKey: ['product', id, used.pin, used.quantity],
    queryFn: () => catalogueApi.product(id, used.pin, used.quantity),
    enabled: ready,
    placeholderData: (old) => (old?.id === id ? old : undefined),
  })
  const substitutes = useQuery({ queryKey: ['substitutes', id], queryFn: () => catalogueApi.substitutes(id) })
  const valid = /^[1-9]\d{5}$/.test(pin) && Number(quantity) >= 1

  return (
    <Query query={product}>
      {(p) => (
        <>
          <PageHeader title={fullTitle(p)}>{p.description}</PageHeader>
          {p.is_demo && (
            <p className="-mt-4 mb-6">
              <Badge>Sample data</Badge>
            </p>
          )}
          <form
            className="mb-6 flex flex-wrap items-end gap-3"
            onSubmit={(e) => {
              e.preventDefault()
              if (valid) setAsked({ pin, quantity: Number(quantity) })
            }}
          >
            <div className="w-36">
              <Input
                label="PIN code"
                inputMode="numeric"
                maxLength={6}
                value={pin}
                onChange={(e) => setTyped(e.target.value)}
              />
            </div>
            <div className="w-28">
              <Input
                label="Quantity"
                type="number"
                min={1}
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
              />
            </div>
            <Button type="submit" look="secondary" disabled={!valid}>
              Update prices
            </Button>
          </form>
          {p.image_file_id && <ProductImage product={p} />}
          <Offers product={p} pincode={used.pin || null} />
          <Section title="Facts and where they come from">
            <Specifications product={p} />
          </Section>
          <PriceHistory product={p} />
          {!!substitutes.data?.length && (
            <Section title="Similar products">
              <ul className="grid gap-px overflow-hidden rounded border border-line bg-line sm:grid-cols-2 lg:grid-cols-4">
                {substitutes.data.map((s) => (
                  <li key={s.id} className="bg-white">
                    <ProductTile product={s} />
                  </li>
                ))}
              </ul>
            </Section>
          )}
        </>
      )}
    </Query>
  )
}

function Offers({ product, pincode }: { product: ProductDetail; pincode: string | null }) {
  const { user } = useAuth()
  const cannotBuy = !!user && user.role !== 'consumer' // the same rule as in QuoteButton
  const [params, setParams] = useSearchParams()
  const variant = params.get('variant') ?? ''
  const offers = product.offers.filter((o) => !variant || o.variant_id === variant)
  const max = Math.max(...offers.map((o) => o.landed_cost_paise), 1)
  return (
    <Section
      title={`Compare ${offers.length} ${offers.length === 1 ? 'offer' : 'offers'}`}
      actions={<CostLegend gst={offers.some((o) => o.gst_added_paise > 0)} />}
    >
      {product.variants.length > 1 && (
        <div className="mb-3 w-56">
          <Select
            label="Variant"
            value={variant}
            onChange={(e) => setParams(e.target.value ? { variant: e.target.value } : {}, { replace: true })}
          >
            <option value="">All variants</option>
            {product.variants.map((v) => (
              <option key={v.id} value={v.id}>
                {v.name}
              </option>
            ))}
          </Select>
        </div>
      )}
      {!pincode && (
        <div className="mb-3">
          <Notice>
            Enter your PIN code to see delivery cost and date{cannotBuy ? '.' : ', and to get a quote.'}
          </Notice>
        </div>
      )}
      {cannotBuy && offers.length > 0 && (
        <div className="mb-3">
          <Notice>
            {user.role === 'requester' ? (
              <>
                Your account buys through a request for quotation.{' '}
                <Link className="font-medium underline" to="/business/rfqs/new">
                  Create a new request
                </Link>
              </>
            ) : (
              'Only shopper accounts can buy here. Sign in with a shopper account to choose an offer.'
            )}
          </Notice>
        </div>
      )}
      {offers.length ? (
        <ol className="overflow-hidden rounded border border-line">
          {offers.map((o) => (
            <OfferRow
              key={o.offer_id}
              offer={o}
              max={max}
              showProduct={false}
              action={
                <>
                  <QuoteButton offer={o} pincode={pincode} />
                  {o.quantity < o.moq && <span className="text-sm text-muted">Minimum {o.moq} units</span>}
                </>
              }
            />
          ))}
        </ol>
      ) : (
        <Empty title="Nobody sells this now">Look at the similar products below.</Empty>
      )}
    </Section>
  )
}

const SOURCES: Record<string, string> = {
  feed: 'from the seller’s product file',
  merchant: 'from the seller',
  operator: 'checked by ShopSherpa',
  suggestion: 'read from the text',
}

/** Every fact shows where it came from. */
function Specifications({ product }: { product: ProductDetail }) {
  const { leaves } = useCategories()
  const spec = leaves.find((c) => c.slug === product.category)?.attribute_schema ?? {}
  return (
    <div className="space-y-6">
      <dl className="grid max-w-2xl grid-cols-[auto_minmax(0,1fr)] gap-x-8 gap-y-1">
        <dt className="text-muted">Brand</dt>
        <dd>{product.brand}</dd>
        {product.model && (
          <>
            <dt className="text-muted">Model</dt>
            <dd>{product.model}</dd>
          </>
        )}
        <dt className="text-muted">Made in</dt>
        <dd>{product.country_of_origin}</dd>
      </dl>
      {product.variants.map((v) => (
        <div key={v.id} className="max-w-2xl">
          <h3 className="mb-1">{v.name}</h3>
          <ul className="divide-y divide-line border-y border-line">
            {v.facts.map((f) => (
              <li key={f.name} className="flex flex-wrap items-baseline justify-between gap-x-6 py-2">
                <span>
                  {spec[f.name]?.label ?? words(f.name)}: <b>{f.value}</b> {spec[f.name]?.unit}
                </span>
                {f.status === 'suggested' ? (
                  <Badge tone="warn">Not confirmed by seller</Badge>
                ) : (
                  <span className="text-sm text-muted">{SOURCES[f.source]}</span>
                )}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  )
}

function ProductImage({ product }: { product: ProductDetail }) {
  const { user } = useAuth()
  const [reporting, setReporting] = useState(false)
  const report = useAction((note: string) => catalogueApi.reportImage(product.id, note), {
    success: 'Thank you. The picture is hidden until we have checked it',
    onSuccess: () => setReporting(false),
  })
  return (
    <figure className="mb-6 w-fit">
      <img
        src={fileUrl(`/product-images/${product.image_file_id}`)}
        alt={fullTitle(product)}
        className="max-h-72 max-w-full rounded border border-line bg-white"
      />
      {user && (
        <Button look="plain" onClick={() => setReporting(true)}>
          Report this picture
        </Button>
      )}
      {reporting && (
        <ReasonDialog
          title="Report this picture"
          text="For example: it belongs to you, or it shows a different product."
          label="What is wrong with it?"
          confirm="Report picture"
          busy={report.isPending}
          onConfirm={report.mutate}
          onClose={() => setReporting(false)}
        />
      )}
    </figure>
  )
}

function PriceHistory({ product }: { product: ProductDetail }) {
  const [chosen, setChosen] = useState('')
  const offer = product.offers.find((o) => o.offer_id === chosen) ?? product.offers[0]
  const history = useQuery({
    queryKey: ['history', offer?.offer_id],
    queryFn: () => catalogueApi.priceHistory(offer.offer_id),
    enabled: !!offer,
  })
  if (!offer) return null
  return (
    <Section title="Price history">
      <div className="max-w-2xl">
        {product.offers.length > 1 && (
          <div className="mb-4 max-w-sm">
            <Select label="Seller" value={offer.offer_id} onChange={(e) => setChosen(e.target.value)}>
              {product.offers.map((o) => (
                <option key={o.offer_id} value={o.offer_id}>
                  {o.merchant_name}, {o.variant_name}
                </option>
              ))}
            </Select>
          </div>
        )}
        <Query query={history}>
          {(points) => <PriceHistoryChart points={points} seller={offer.merchant_name} />}
        </Query>
      </div>
    </Section>
  )
}

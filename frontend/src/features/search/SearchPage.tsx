import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { catalogueApi } from '../../api/catalogue'
import { CostLegend } from '../../components/LandedCost'
import { Query } from '../../components/Query'
import { Button, Checkbox, Empty, Notice } from '../../components/ui'
import { useCategories } from '../../hooks/useCategories'
import type { OfferResult, Question, SearchResponse } from '../../types'
import { day, money, plural } from '../../utils/format'
import { AssistantBox } from '../assistant/AssistantBox'
import { useAuth } from '../auth/AuthContext'
import { QuoteButton } from '../quotes/QuoteButton'
import { CompareDialog } from './CompareDialog'
import { FilterPanel } from './FilterPanel'
import { chipsFor, EMPTY, type Filters, fromQuery, toQuery } from './filters'
import { OfferRow } from './OfferRow'

const MAX_COMPARE = 3

export function SearchPage() {
  const { user } = useAuth()
  const [params, setParams] = useSearchParams()
  const filters = fromQuery(params)
  const text = params.get('q') ?? ''
  const [editing, setEditing] = useState(false)
  const [note, setNote] = useState<string | null>(null)
  const [question, setQuestion] = useState<Question | null>(null)
  const { leaves } = useCategories()
  const results = useQuery({ queryKey: ['search', filters], queryFn: () => catalogueApi.search(filters) })
  const apply = (f: Filters, q = '') => {
    setEditing(false)
    setQuestion(null)
    setParams(toQuery(f, q))
  }
  return (
    <>
      <h1 className="sr-only">Search offers</h1>
      <AssistantBox
        key={text}
        initial={text}
        onParsed={(q, parsed) => {
          const found = { ...EMPTY, ...parsed.filters } as Filters
          const pin = found.deliver_to ?? user?.pincode ?? null
          apply({ ...found, deliver_to: pin }, q)
          setNote(parsed.note)
          setQuestion(parsed.question?.field === 'deliver_to' && pin ? null : parsed.question)
        }}
      />
      <div className="my-5 flex flex-wrap items-center gap-2" aria-label="Filters in use">
        {chipsFor(filters, leaves).map((chip) => (
          <span key={chip.key} className="inline-flex items-center rounded bg-indigo-soft pl-3 text-indigo">
            {chip.label}
            <button
              type="button"
              aria-label={`Remove filter ${chip.label}`}
              onClick={() => apply(chip.remove(filters))}
              className="min-h-10 px-3 text-lg leading-none hover:text-brick"
            >
              ×
            </button>
          </span>
        ))}
        <Button look="plain" aria-expanded={editing} onClick={() => setEditing(!editing)}>
          {editing ? 'Close filters' : 'Change filters'}
        </Button>
      </div>
      {editing && (
        <div className="mb-6">
          <FilterPanel key={params.toString()} filters={filters} categories={leaves} onApply={apply} />
        </div>
      )}
      <div className="mb-4 space-y-2">
        {note && <Notice tone="warn">{note}</Notice>}
        {question && (
          <Notice title={question.text}>
            <div className="mt-2 flex flex-wrap gap-2">
              {question.choices.map((c) => (
                <Button
                  key={c.value}
                  look="secondary"
                  onClick={() => apply({ ...filters, category: c.value })}
                >
                  {c.label}
                </Button>
              ))}
              {!question.choices.length && (
                <Button look="secondary" onClick={() => setEditing(true)}>
                  Add it
                </Button>
              )}
            </div>
          </Notice>
        )}
        {filters.unclear.length > 0 && (
          <Notice tone="warn">
            Not used, because no filter fits: “{filters.unclear.join('”, “')}”. You can set filters by hand.
          </Notice>
        )}
      </div>
      <Query query={results}>{(data) => <Results data={data} filters={filters} apply={apply} />}</Query>
    </>
  )
}

function Results({
  data,
  filters,
  apply,
}: {
  data: SearchResponse
  filters: Filters
  apply: (f: Filters) => void
}) {
  const [chosen, setChosen] = useState<OfferResult[]>([])
  const [comparing, setComparing] = useState(false)
  const budget = filters.max_landed_cost ? filters.max_landed_cost * 100 : null
  if (!data.results.length)
    return (
      <Empty title="Nothing fits">
        <p>{data.message}.</p>
        <div className="mt-4 flex flex-wrap gap-2">
          {filters.deliver_by && (
            <Button look="secondary" onClick={() => apply({ ...filters, deliver_by: null })}>
              Search without the date
            </Button>
          )}
          {budget && (
            <Button look="secondary" onClick={() => apply({ ...filters, max_landed_cost: null })}>
              Search without the price limit
            </Button>
          )}
        </div>
      </Empty>
    )
  const max = Math.max(...data.results.map((r) => r.landed_cost_paise), budget ?? 0)
  const toggle = (o: OfferResult, on: boolean) =>
    setChosen(on ? [...chosen, o] : chosen.filter((x) => x.offer_id !== o.offer_id))
  return (
    <>
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <h2 aria-live="polite">{data.message}</h2>
        <CostLegend budget={!!budget} gst={data.results.some((r) => r.gst_added_paise > 0)} />
      </div>
      <ol className="overflow-hidden rounded border border-line">
        {data.results.map((offer) => {
          const on = chosen.some((c) => c.offer_id === offer.offer_id)
          return (
            <OfferRow
              key={offer.offer_id}
              offer={offer}
              max={max}
              budget={budget}
              action={
                <>
                  <QuoteButton
                    offer={offer}
                    pincode={filters.deliver_to ?? null}
                    searchId={data.session_id}
                  />
                  <Checkbox
                    label="Compare"
                    checked={on}
                    disabled={!on && chosen.length >= MAX_COMPARE}
                    onChange={(v) => toggle(offer, v)}
                  />
                </>
              }
            />
          )
        })}
      </ol>
      {data.left_out.length > 0 && (
        <details className="mt-4">
          <summary className="min-h-11 cursor-pointer font-medium text-indigo">
            {plural(data.left_out_count, 'more offer does', 'more offers do')} not fit your conditions
          </summary>
          <ul className="mt-2 space-y-1">
            {data.left_out.map((o) => (
              <li key={o.offer_id}>
                {o.title}, {o.merchant_name}
                {o.landed_cost_paise != null && `, ${money(o.landed_cost_paise)}`}
                {o.promised_date && `, ${day(o.promised_date)}`}:{' '}
                <span className="text-brick">{o.reasons.join(', ')}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
      <p className="mt-6 max-w-[75ch] text-sm text-muted">
        The order is calculated with fixed points for every seller: fit 40, full cost 25, fresh stock 15,
        reliability 10, arrival date 10. Nobody can pay for a better place.
      </p>
      {chosen.length > 0 && (
        <div className="sticky bottom-0 mt-4 flex flex-wrap items-center justify-between gap-3 border-t-2 border-indigo bg-white p-4">
          <span>
            {chosen.length} of {MAX_COMPARE} chosen
          </span>
          <span className="flex gap-2">
            <Button look="plain" onClick={() => setChosen([])}>
              Clear
            </Button>
            <Button disabled={chosen.length < 2} onClick={() => setComparing(true)}>
              Compare side by side
            </Button>
          </span>
        </div>
      )}
      {comparing && (
        <CompareDialog
          offers={chosen}
          pincode={filters.deliver_to ?? null}
          onClose={() => setComparing(false)}
        />
      )}
    </>
  )
}

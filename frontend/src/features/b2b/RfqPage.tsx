import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useParams } from 'react-router'
import { buyingApi } from '../../api/b2b'
import { Query } from '../../components/Query'
import { StatusBadge } from '../../components/StatusBadge'
import { Badge, Button, Input, LinkButton, Notice, PageHeader, Panel, Section } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { Rfq } from '../../types'
import { dateTime, day, inDays, localTime, plural } from '../../utils/format'
import { useAuth } from '../auth/AuthContext'
import { ComparisonSection } from './ComparisonSection'
import { DecisionSection } from './DecisionSection'
import { Questions } from './Questions'

export function RfqPage() {
  const { id = '' } = useParams()
  const query = useQuery({ queryKey: ['rfq', id], queryFn: () => buyingApi.rfq(id), refetchInterval: 15_000 })
  return <Query query={query}>{(rfq) => <RfqView rfq={rfq} />}</Query>
}

function RfqView({ rfq }: { rfq: Rfq }) {
  const requester = useAuth().user?.role === 'requester'
  const send = useAction(() => buyingApi.send(rfq.id), { success: 'Sent to the suppliers' })
  const answer = useAction(
    (v: { id: string; text: string }) => buyingApi.answerSupplier(rfq.id, v.id, v.text),
    {
      success: 'All suppliers can read your answer',
    },
  )
  return (
    <>
      <PageHeader title={rfq.title} actions={<StatusBadge status={rfq.status} />}>
        {rfq.rfq_no}, created by {rfq.created_by}
        {rfq.round_no > 1 && ', round of revised offers'} {rfq.is_demo && <Badge>Sample data</Badge>}{' '}
        {rfq.drafted_by_agent && <Badge tone="info">Drafted by an AI agent</Badge>}
      </PageHeader>
      {rfq.award && <DecisionSection rfq={rfq} award={rfq.award} />}
      {rfq.sealed && (
        <div className="mb-8">
          <Notice title={`Quotations open at ${dateTime(rfq.deadline_at)}`}>
            {rfq.quotes_received} of {plural(rfq.suppliers.length, 'supplier')} answered. Until the deadline
            nobody in your company can see a price, so nobody can tell a supplier what to beat.
          </Notice>
        </div>
      )}
      {!rfq.sealed && rfq.status !== 'draft' && <ComparisonSection rfq={rfq} />}
      <div className="mb-8 grid items-start gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Panel>
          <h2>
            {rfq.quantity.toLocaleString('en-IN')} × {rfq.description}
          </h2>
          <ul className="mt-1 list-disc pl-5">
            {rfq.specifications.map((f) => (
              <li key={f}>{f}</li>
            ))}
            {rfq.min_warranty_months > 0 && <li>Warranty of at least {rfq.min_warranty_months} months</li>}
          </ul>
          <p className="mt-3">
            Needed by {day(rfq.required_by)}, {plural(rfq.required_days, 'day')} after the deadline.
            {rfq.budget_category && ` Budget: ${rfq.budget_category}.`}
          </p>
          <ul className="mt-3 divide-y divide-line border-y border-line">
            {rfq.deliveries.map((d) => (
              <li key={d.label} className="amount flex justify-between gap-4 py-1.5">
                <span>
                  {d.label}, {d.pincode}
                </span>
                {d.quantity}
              </li>
            ))}
          </ul>
        </Panel>
        <Suppliers rfq={rfq} />
      </div>
      <Questions
        questions={rfq.questions}
        busy={answer.isPending}
        onAnswer={requester ? (id, text) => answer.mutate({ id, text }) : undefined}
      />
      {rfq.status === 'draft' && requester && (
        <div className="flex flex-wrap gap-3">
          <LinkButton look="secondary" to={`/business/rfqs/${rfq.id}/edit`}>
            Edit draft
          </LinkButton>
          <Button busy={send.isPending} disabled={rfq.suppliers.length < 2} onClick={() => send.mutate()}>
            Send to suppliers
          </Button>
        </div>
      )}
      {rfq.status === 'closed' && requester && <Reopen rfq={rfq} />}
    </>
  )
}

function Suppliers({ rfq }: { rfq: Rfq }) {
  const approver = useAuth().user?.role === 'approver'
  const include = useAction((id: string) => buyingApi.includeLate(rfq.id, id), {
    success: 'The late quotation is in the comparison now',
  })
  return (
    <Panel>
      <h2 className="mb-2">Suppliers</h2>
      {rfq.suppliers.length ? (
        <ul className="space-y-2">
          {rfq.suppliers.map((s) => (
            <li key={s.merchant_id} className="flex flex-wrap items-center justify-between gap-2">
              {s.name}
              <span className="flex flex-wrap items-center gap-2">
                {s.is_late && <Badge tone="warn">{s.late_accepted ? 'Late, included' : 'Late'}</Badge>}
                <StatusBadge status={s.status} />
                {s.is_late && !s.late_accepted && approver && rfq.status === 'closed' && (
                  <Button look="plain" onClick={() => include.mutate(s.merchant_id)}>
                    Include it
                  </Button>
                )}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p>Nobody is invited yet.</p>
      )}
    </Panel>
  )
}

/** After the deadline: one round of revised offers, or more time if too few answered. */
function Reopen({ rfq }: { rfq: Rfq }) {
  const [until, setUntil] = useState(localTime(inDays(1.05)))
  const enough = rfq.quotes_received >= 2
  const reopen = useAction(() => buyingApi.reopen(rfq.id, new Date(until).toISOString()), {
    success: enough ? 'All suppliers may revise their offer once' : 'Suppliers have more time',
  })
  if (enough && rfq.round_no > 1) return null
  return (
    <Section title={enough ? 'Ask for revised offers' : 'Give suppliers more time'}>
      <Panel>
        <p className="mb-3">
          {enough
            ? 'All suppliers get the same chance to improve their offer, one time. Prices are sealed again until the new deadline.'
            : 'Too few suppliers have answered. A longer deadline gives you a real comparison.'}
        </p>
        <div className="flex flex-wrap items-end gap-3">
          <div className="w-64">
            <Input
              label="New deadline"
              type="datetime-local"
              value={until}
              onChange={(e) => setUntil(e.target.value)}
            />
          </div>
          <Button look="secondary" busy={reopen.isPending} onClick={() => reopen.mutate()}>
            {enough ? 'Ask for revised offers' : 'Extend the deadline'}
          </Button>
        </div>
      </Panel>
    </Section>
  )
}

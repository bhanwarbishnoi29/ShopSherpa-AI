import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { z } from 'zod'
import { buyingApi } from '../../api/b2b'
import { Figures } from '../../components/Figures'
import { Query } from '../../components/Query'
import { Table } from '../../components/Table'
import { Button, Empty, Input, PageHeader, Panel, Section } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import { useForm } from '../../hooks/useForm'
import { inDays, localTime, money, words } from '../../utils/format'
import { rupees, text } from '../../utils/validation'
import { useAuth } from '../auth/AuthContext'

export function ReportsPage() {
  const [start, setStart] = useState(localTime(inDays(-90)).slice(0, 10))
  const [end, setEnd] = useState(localTime(new Date()).slice(0, 10))
  const query = useQuery({
    queryKey: ['sourcing', start, end],
    queryFn: () => buyingApi.report(start, end),
    enabled: !!start && !!end,
  })
  return (
    <>
      <PageHeader title="Reports and budgets" />
      <Budgets />
      <Section title="What was bought">
        <div className="mb-4 flex flex-wrap gap-4">
          <Input label="From" type="date" value={start} onChange={(e) => setStart(e.target.value)} />
          <Input label="To" type="date" value={end} onChange={(e) => setEnd(e.target.value)} />
        </div>
        <Query query={query}>
          {(r) => (
            <>
              <Figures
                items={[
                  { label: 'Purchase orders', value: r.orders },
                  { label: 'Spent, with GST', value: money(r.spend_paise) },
                  { label: 'Days from request to order', value: r.average_days_to_order ?? 'No orders' },
                ]}
              />
              {r.by_supplier.length ? (
                <Table
                  label="Spending by supplier"
                  rows={r.by_supplier}
                  rowKey={(s) => s.supplier}
                  columns={[
                    { header: 'Supplier', cell: (s) => s.supplier },
                    { header: 'Orders', number: true, cell: (s) => s.orders },
                    { header: 'Spent, with GST', number: true, cell: (s) => money(s.spend_paise) },
                  ]}
                />
              ) : (
                <Empty title="No purchase order in this period" />
              )}
            </>
          )}
        </Query>
      </Section>
    </>
  )
}

const schema = z.object({ category: text(2, 60), amount: rupees(1) })

function Budgets() {
  const approver = useAuth().user?.role === 'approver'
  const query = useQuery({ queryKey: ['budgets'], queryFn: buyingApi.budgets })
  const form = useForm(schema, { category: '', amount: '' })
  const save = useAction((d: z.output<typeof schema>) => buyingApi.saveBudget(d.category, d.amount), {
    success: 'Budget saved',
  })
  return (
    <Section title="Budgets of this year">
      <Panel className="space-y-5">
        {query.data?.map((b) => (
          <div key={b.category} className="max-w-xl">
            <p className="amount flex flex-wrap justify-between gap-x-4">
              <b>{words(b.category)}</b>
              <span>
                {money(b.left_paise)} left of {money(b.amount_paise)}
              </span>
            </p>
            <div className="mt-1 h-2 bg-paper">
              <div
                className={`h-2 ${b.left_paise < 0 ? 'bg-brick' : 'bg-indigo'}`}
                style={{ width: `${Math.min(100, (b.used_paise / b.amount_paise) * 100)}%` }}
              />
            </div>
          </div>
        ))}
        {query.data?.length === 0 && <p>No budget yet.</p>}
        {approver && (
          <form
            noValidate
            className="flex flex-wrap items-start gap-3 border-t border-line pt-4"
            onSubmit={form.submit((d) => save.mutate(d))}
          >
            <Input label="Budget for" placeholder="lighting" {...form.field('category')} />
            <Input label="Amount for the year (₹)" inputMode="numeric" {...form.field('amount')} />
            <Button type="submit" look="secondary" className="sm:mt-7" busy={save.isPending}>
              Save budget
            </Button>
          </form>
        )}
      </Panel>
    </Section>
  )
}

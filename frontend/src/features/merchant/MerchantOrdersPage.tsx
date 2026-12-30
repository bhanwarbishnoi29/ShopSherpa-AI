import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { merchantApi, type OrderFilters } from '../../api/merchant'
import { Button, Checkbox, Input, PageHeader, Select } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import { words } from '../../utils/format'
import { OrderList } from './OrderList'

const STATES = [
  'ordered',
  'accepted',
  'packed',
  'part_shipped',
  'shipped',
  'delivered',
  'cancelled',
  'returned',
]

export function MerchantOrdersPage() {
  const [params] = useSearchParams()
  const [filters, setFilters] = useState<OrderFilters>({ status: params.get('status') ?? '' })
  const change = (part: OrderFilters) => setFilters({ ...filters, ...part })
  const save = useAction(merchantApi.exportOrders)
  return (
    <>
      <PageHeader
        title="Orders"
        actions={
          <Button look="secondary" busy={save.isPending} onClick={() => save.mutate()}>
            Download as CSV
          </Button>
        }
      >
        Accept a new order within 4 working hours, or it is cancelled and the buyer gets the money back.
      </PageHeader>
      <div className="mb-4 grid items-end gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Input label="Order number" value={filters.q ?? ''} onChange={(e) => change({ q: e.target.value })} />
        <Input
          label="Ordered since"
          type="date"
          value={filters.since ?? ''}
          onChange={(e) => change({ since: e.target.value })}
        />
        <Select label="Status" value={filters.status} onChange={(e) => change({ status: e.target.value })}>
          <option value="">All</option>
          {STATES.map((s) => (
            <option key={s} value={s}>
              {words(s)}
            </option>
          ))}
        </Select>
        <Checkbox
          label="Prepared by an agent"
          checked={!!filters.by_agent}
          onChange={(on) => change({ by_agent: on })}
        />
      </div>
      <OrderList key={JSON.stringify(filters)} filters={filters} />
    </>
  )
}

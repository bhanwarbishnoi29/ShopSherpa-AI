import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { checkoutApi } from '../../api/checkout'
import { Query } from '../../components/Query'
import { StatusBadge } from '../../components/StatusBadge'
import { Pager, Table } from '../../components/Table'
import { Empty, LinkButton, PageHeader } from '../../components/ui'
import { day, money } from '../../utils/format'

export function OrdersPage() {
  const [page, setPage] = useState(1)
  const query = useQuery({ queryKey: ['orders', page], queryFn: () => checkoutApi.orders(page) })
  return (
    <>
      <PageHeader title="Orders" />
      <Query query={query}>
        {(data) =>
          data.total ? (
            <>
              <Table
                label="Orders"
                rows={data.items}
                rowKey={(o) => o.id}
                columns={[
                  {
                    header: 'Order',
                    cell: (o) => (
                      <Link className="font-medium text-indigo underline" to={`/orders/${o.id}`}>
                        {o.order_no}
                      </Link>
                    ),
                  },
                  { header: 'Item', cell: (o) => o.lines[0].title },
                  { header: 'Seller', cell: (o) => o.merchant_name },
                  { header: 'Total', number: true, cell: (o) => money(o.total_paise) },
                  { header: 'Status', cell: (o) => <StatusBadge status={o.status} /> },
                  { header: 'Expected', cell: (o) => day(o.promised_date) },
                ]}
              />
              <Pager data={data} onPage={setPage} />
            </>
          ) : (
            <Empty title="No orders yet">
              <p className="mb-4">Orders appear here after you approve and pay a quote.</p>
              <LinkButton to="/">Find offers</LinkButton>
            </Empty>
          )
        }
      </Query>
    </>
  )
}

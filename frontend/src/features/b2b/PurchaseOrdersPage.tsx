import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { buyingApi } from '../../api/b2b'
import { Query } from '../../components/Query'
import { StatusBadge } from '../../components/StatusBadge'
import { Pager, Table } from '../../components/Table'
import { Empty, PageHeader } from '../../components/ui'
import { day, money } from '../../utils/format'

export function PurchaseOrdersPage() {
  const [page, setPage] = useState(1)
  const query = useQuery({ queryKey: ['pos', page], queryFn: () => buyingApi.orders(page) })
  return (
    <>
      <PageHeader title="Purchase orders" />
      <Query query={query}>
        {(data) =>
          data.total ? (
            <>
              <Table
                label="Purchase orders"
                rows={data.items}
                rowKey={(p) => p.id}
                columns={[
                  {
                    header: 'Number',
                    cell: (p) => (
                      <Link className="font-medium text-indigo underline" to={`/business/orders/${p.id}`}>
                        {p.po_no}
                      </Link>
                    ),
                  },
                  { header: 'Item', cell: (p) => `${p.quantity} × ${p.description}` },
                  { header: 'Supplier', cell: (p) => p.supplier_name },
                  { header: 'Total with GST', number: true, cell: (p) => money(p.total_paise) },
                  { header: 'Due', cell: (p) => day(p.deliver_by) },
                  { header: 'Goods', cell: (p) => <StatusBadge status={p.status} /> },
                  { header: 'Invoice check', cell: (p) => <StatusBadge status={p.match.status} /> },
                ]}
              />
              <Pager data={data} onPage={setPage} />
            </>
          ) : (
            <Empty title="No purchase orders yet">
              They are created from an approved request for quotation.
            </Empty>
          )
        }
      </Query>
    </>
  )
}

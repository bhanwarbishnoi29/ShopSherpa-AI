import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { merchantApi } from '../../api/merchant'
import { Dialog } from '../../components/Dialog'
import { Query } from '../../components/Query'
import { StatusBadge, StockBadge } from '../../components/StatusBadge'
import { Pager, Table } from '../../components/Table'
import { Button, Empty, LinkButton, PageHeader } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { MyOffer, OfferFields } from '../../types'
import { money } from '../../utils/format'
import { ConfirmStock } from './ConfirmStock'
import { OfferForm } from './OfferForm'

const hoursSince = (time: string) => (Date.now() - Date.parse(time)) / 3_600_000

export function OffersPage() {
  const [page, setPage] = useState(1)
  const [editing, setEditing] = useState<MyOffer | null>(null)
  const query = useQuery({ queryKey: ['my-offers', page], queryFn: () => merchantApi.offers(page) })
  const save = useAction((data: OfferFields) => merchantApi.updateOffer(editing!.id, data), {
    success: 'Offer saved',
    onSuccess: () => setEditing(null),
  })
  const exportFile = useAction(merchantApi.exportOffers)
  return (
    <>
      <PageHeader
        title="Offers and stock"
        actions={
          <>
            <ConfirmStock />
            <Button look="secondary" busy={exportFile.isPending} onClick={() => exportFile.mutate()}>
              Export as CSV
            </Button>
            <LinkButton to="/merchant/products">Add an offer</LinkButton>
          </>
        }
      >
        Your prices and stock. After 24 hours buyers see “old stock count”. After 72 hours the offer is
        hidden.
      </PageHeader>
      <Query query={query}>
        {(data) =>
          data.total ? (
            <>
              <Table
                label="Offers"
                rows={data.items}
                rowKey={(o) => o.id}
                columns={[
                  {
                    header: 'Product',
                    cell: (o) => (
                      <>
                        <b>{o.title}</b>
                        <p className="text-sm text-muted">{o.merchant_sku}</p>
                      </>
                    ),
                  },
                  {
                    header: 'Price',
                    number: true,
                    cell: (o) => (
                      <>
                        {money(o.price_paise)}
                        {o.held_price_paise && (
                          <p className="text-sm text-brick">
                            {money(o.held_price_paise)} waits for you in Feeds
                          </p>
                        )}
                        {!o.price_includes_gst && <p className="text-sm text-muted">before GST</p>}
                        {o.price_steps.map((s) => (
                          <p key={s.min_qty} className="text-sm text-muted">
                            {s.min_qty}+: {money(s.unit_price_paise)}
                          </p>
                        ))}
                      </>
                    ),
                  },
                  {
                    header: 'Stock',
                    number: true,
                    cell: (o) => (
                      <>
                        {o.stock_qty}
                        {o.reserved_qty > 0 && <p className="text-sm text-muted">{o.reserved_qty} held</p>}
                      </>
                    ),
                  },
                  {
                    header: 'Counted',
                    cell: (o) => (
                      <StockBadge freshness={o.stock_freshness} hours={hoursSince(o.stock_updated_at)} />
                    ),
                  },
                  { header: 'Status', cell: (o) => <StatusBadge status={o.status} /> },
                  {
                    header: 'Action',
                    cell: (o) => (
                      <Button look="secondary" onClick={() => setEditing(o)}>
                        Edit
                      </Button>
                    ),
                  },
                ]}
              />
              <Pager data={data} onPage={setPage} />
            </>
          ) : (
            <Empty title="No offers yet">
              Upload a product feed, or add an offer to a product in the catalogue.
            </Empty>
          )
        }
      </Query>
      {editing && (
        <Dialog title={editing.title} onClose={() => setEditing(null)}>
          <OfferForm offer={editing} busy={save.isPending} submitLabel="Save offer" onSubmit={save.mutate} />
        </Dialog>
      )}
    </>
  )
}

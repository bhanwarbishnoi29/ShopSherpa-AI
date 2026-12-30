import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { catalogueApi } from '../../api/catalogue'
import { Dialog } from '../../components/Dialog'
import { Query } from '../../components/Query'
import { Pager, Table } from '../../components/Table'
import { Badge, Button, Checkbox, Empty, Input, PageHeader } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { Product } from '../../types'
import { fullTitle } from '../../utils/format'
import { CorrectionDialog, EditDialog, OfferDialog } from './ProductDialogs'
import { ProductForm } from './ProductForm'

type Open = { kind: 'new' } | { kind: 'edit' | 'offer' | 'correct'; product: Product } | null

export function ProductsPage() {
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')
  const [mine, setMine] = useState(false)
  const [open, setOpen] = useState<Open>(null)
  const close = () => setOpen(null)
  const query = useQuery({
    queryKey: ['catalogue', page, q, mine],
    queryFn: () => catalogueApi.products({ page, q: q || undefined, mine }),
  })
  const create = useAction(catalogueApi.create, {
    success: 'Product added. Now add your offer.',
    onSuccess: (product) => setOpen({ kind: 'offer', product }),
  })
  return (
    <>
      <PageHeader
        title="Products"
        actions={<Button onClick={() => setOpen({ kind: 'new' })}>Add a product</Button>}
      >
        The catalogue is shared, so buyers can compare sellers of the same product. Find the product first,
        then add your offer.
      </PageHeader>
      <div className="mb-4 flex flex-wrap items-end gap-6">
        <div className="w-72">
          <Input
            label="Search by name or brand"
            type="search"
            value={q}
            onChange={(e) => {
              setQ(e.target.value)
              setPage(1)
            }}
          />
        </div>
        <Checkbox
          label="Only products I created"
          checked={mine}
          onChange={(v) => {
            setMine(v)
            setPage(1)
          }}
        />
      </div>
      <Query query={query}>
        {(data) =>
          data.total ? (
            <>
              <Table
                label="Products"
                rows={data.items}
                rowKey={(p) => p.id}
                columns={[
                  {
                    header: 'Product',
                    cell: (p) => (
                      <>
                        <b>{fullTitle(p)}</b>
                        <p className="text-sm text-muted">
                          {p.category_name}, {p.variants.map((v) => v.name).join(', ')}
                        </p>
                      </>
                    ),
                  },
                  { header: 'Offers', number: true, cell: (p) => p.offer_count },
                  {
                    header: 'Data quality',
                    cell: (p) => (
                      <>
                        <Badge tone={p.quality_score >= 80 ? 'good' : p.quality_score >= 50 ? 'warn' : 'bad'}>
                          {p.quality_score} of 100
                        </Badge>
                        {p.quality_issues.map((i) => (
                          <p key={i} className="text-sm text-muted">
                            {i}
                          </p>
                        ))}
                      </>
                    ),
                  },
                  {
                    header: 'Action',
                    cell: (p) => (
                      <div className="flex gap-2">
                        <Button look="secondary" onClick={() => setOpen({ kind: 'offer', product: p })}>
                          Add my offer
                        </Button>
                        <Button
                          look="plain"
                          onClick={() => setOpen({ kind: p.can_edit ? 'edit' : 'correct', product: p })}
                        >
                          {p.can_edit ? 'Edit' : 'Correct'}
                        </Button>
                      </div>
                    ),
                  },
                ]}
              />
              <Pager data={data} onPage={setPage} />
            </>
          ) : (
            <Empty title="No product found">Add it to the catalogue if it is new.</Empty>
          )
        }
      </Query>
      {open?.kind === 'new' && (
        <Dialog title="Add a product" onClose={close}>
          <ProductForm busy={create.isPending} onSubmit={create.mutate} />
        </Dialog>
      )}
      {open?.kind === 'edit' && <EditDialog product={open.product} onClose={close} />}
      {open?.kind === 'correct' && <CorrectionDialog product={open.product} onClose={close} />}
      {open?.kind === 'offer' && <OfferDialog key={open.product.id} product={open.product} onClose={close} />}
    </>
  )
}

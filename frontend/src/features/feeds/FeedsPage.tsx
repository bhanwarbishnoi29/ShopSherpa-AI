import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { feedsApi } from '../../api/feeds'
import { Query } from '../../components/Query'
import { StatusBadge } from '../../components/StatusBadge'
import { Table } from '../../components/Table'
import { Button, Empty, Input, PageHeader, Panel, Section, Select } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import { dateTime, money } from '../../utils/format'

export function FeedsPage() {
  const query = useQuery({ queryKey: ['feeds'], queryFn: feedsApi.list, refetchInterval: 20_000 })
  const example = useAction(feedsApi.example)
  return (
    <>
      <PageHeader title="Feeds">
        Upload your product file, match its columns once, test it, then activate it. A file with errors never
        damages the offers you already have.
      </PageHeader>
      <HeldPrices />
      <UploadForm />
      <Section title="Your feeds">
        <Query query={query}>
          {(rows) =>
            rows.length ? (
              <Table
                label="Feeds"
                rows={rows}
                rowKey={(f) => f.id}
                columns={[
                  {
                    header: 'Feed',
                    cell: (f) => (
                      <Link className="font-medium text-indigo underline" to={`/merchant/feeds/${f.id}`}>
                        {f.name}
                      </Link>
                    ),
                  },
                  { header: 'State', cell: (f) => <StatusBadge status={f.state} /> },
                  { header: 'Last run', cell: (f) => f.last_message || 'Not run yet' },
                  {
                    header: 'Next run',
                    cell: (f) =>
                      f.state === 'active' && f.next_run_at
                        ? dateTime(f.next_run_at)
                        : 'When you upload a file',
                  },
                ]}
              />
            ) : (
              <Empty title="No feed yet">
                <p className="mb-3">Download a sample file or upload your own.</p>
                <Button look="secondary" busy={example.isPending} onClick={() => example.mutate()}>
                  Download a sample file
                </Button>
              </Empty>
            )
          }
        </Query>
      </Section>
    </>
  )
}

/** A price that jumps by more than 50% may be a typing mistake, so it waits here. */
function HeldPrices() {
  const query = useQuery({ queryKey: ['held-prices'], queryFn: feedsApi.heldPrices })
  const decide = useAction(
    (v: { id: string; decision: 'accept' | 'reject' }) => feedsApi.decideHeld(v.id, v.decision),
    {
      success: 'Saved',
    },
  )
  if (!query.data?.length) return null
  return (
    <Section title="Prices to confirm">
      <Table
        label="Held prices"
        rows={query.data}
        rowKey={(h) => h.offer_id}
        columns={[
          {
            header: 'Product',
            cell: (h) => (
              <>
                {h.title}
                <p className="text-sm text-muted">{h.merchant_sku}</p>
              </>
            ),
          },
          { header: 'On sale for', number: true, cell: (h) => money(h.price_paise) },
          { header: 'In your file', number: true, cell: (h) => <b>{money(h.held_price_paise)}</b> },
          {
            header: 'More than 50% different. Is it right?',
            cell: (h) => (
              <div className="flex gap-2">
                <Button onClick={() => decide.mutate({ id: h.offer_id, decision: 'accept' })}>
                  Use new price
                </Button>
                <Button
                  look="secondary"
                  onClick={() => decide.mutate({ id: h.offer_id, decision: 'reject' })}
                >
                  Keep old price
                </Button>
              </div>
            ),
          },
        ]}
      />
    </Section>
  )
}

export function UploadForm({ name: fixed }: { name?: string }) {
  const navigate = useNavigate()
  const [name, setName] = useState(fixed ?? '')
  const [file, setFile] = useState<File | null>(null)
  const [kind, setKind] = useState('full')
  const upload = useAction(() => feedsApi.upload(name.trim(), file!, kind), {
    success: 'File uploaded. Check the columns next.',
    onSuccess: (f) => navigate(`/merchant/feeds/${f.id}`),
  })
  return (
    <Section title={fixed ? 'Upload a newer file' : 'Upload a file'}>
      <Panel>
        <form
          className="grid items-start gap-4 md:grid-cols-3"
          onSubmit={(e) => {
            e.preventDefault()
            upload.mutate()
          }}
        >
          {!fixed && (
            <Input
              label="Feed name"
              required
              minLength={2}
              maxLength={120}
              placeholder="Main list"
              value={name}
              onChange={(e) => setName(e.target.value)}
              hint="Use the same name to replace its file"
            />
          )}
          <Input
            label="File"
            type="file"
            required
            accept=".csv,.xlsx,.json"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            hint="CSV (UTF-8), Excel or JSON, up to 10 MB"
          />
          <Select
            label="The file contains"
            value={kind}
            onChange={(e) => setKind(e.target.value)}
            hint={
              kind === 'full'
                ? 'Products missing from two files in a row get stock 0'
                : 'Products that are not in the file stay as they are'
            }
          >
            <option value="full">All my products</option>
            <option value="changes">Only changes</option>
          </Select>
          <div className="md:col-span-3">
            <Button type="submit" busy={upload.isPending} disabled={!file || name.trim().length < 2}>
              Upload file
            </Button>
          </div>
        </form>
      </Panel>
    </Section>
  )
}

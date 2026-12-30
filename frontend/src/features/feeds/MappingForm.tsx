import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { feedsApi } from '../../api/feeds'
import { Query } from '../../components/Query'
import { Button, Panel, Select } from '../../components/ui'
import type { Feed, FieldInfo } from '../../types'

/** Our field on the left, the merchant's column on the right. Likely matches are filled in already. */
export function MappingForm({
  feed,
  busy,
  onTest,
}: {
  feed: Feed
  busy: boolean
  onTest: (mapping: Record<string, string>) => void
}) {
  const fields = useQuery({ queryKey: ['feed-fields'], queryFn: feedsApi.fields, staleTime: Infinity })
  const [mapping, setMapping] = useState(feed.mapping)
  return (
    <Query query={fields}>
      {(list) => {
        const missing = list.filter((f) => f.required && !mapping[f.name])
        const used = new Set(Object.values(mapping))
        const unused = feed.columns.filter((c) => !used.has(c))
        const row = (f: FieldInfo) => (
          <Select
            key={f.name}
            label={f.required ? f.label : `${f.label} (optional)`}
            hint={
              mapping[f.name] && feed.examples[mapping[f.name]]
                ? `First row: ${feed.examples[mapping[f.name]]}`
                : undefined
            }
            value={feed.columns.includes(mapping[f.name]) ? mapping[f.name] : ''}
            onChange={(e) => setMapping({ ...mapping, [f.name]: e.target.value })}
          >
            <option value="">Not in my file</option>
            {feed.columns.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </Select>
        )
        return (
          <Panel>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {list.filter((f) => f.required).map(row)}
            </div>
            <details className="mt-5" open={list.some((f) => !f.required && mapping[f.name])}>
              <summary className="min-h-11 cursor-pointer font-medium text-indigo">
                Optional fields and product attributes
              </summary>
              <div className="mt-2 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {list.filter((f) => !f.required).map(row)}
              </div>
            </details>
            {unused.length > 0 && (
              <p className="mt-4 text-muted">These columns will be ignored: {unused.join(', ')}</p>
            )}
            <div className="mt-5 flex flex-wrap items-center gap-3">
              <Button
                busy={busy}
                disabled={missing.length > 0}
                onClick={() =>
                  onTest(
                    Object.fromEntries(Object.entries(mapping).filter(([, c]) => feed.columns.includes(c))),
                  )
                }
              >
                Save and test
              </Button>
              <span className="text-muted">
                {missing.length
                  ? `Still needed: ${missing.map((f) => f.label).join(', ')}`
                  : 'A test changes nothing in your shop'}
              </span>
            </div>
          </Panel>
        )
      }}
    </Query>
  )
}

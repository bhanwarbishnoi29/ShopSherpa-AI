import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useParams } from 'react-router'
import { feedsApi } from '../../api/feeds'
import { Query } from '../../components/Query'
import { StatusBadge } from '../../components/StatusBadge'
import { Table } from '../../components/Table'
import {
  Button,
  Checkbox,
  Empty,
  Input,
  Loading,
  Notice,
  PageHeader,
  Panel,
  Section,
} from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { Feed, FeedRunDetail } from '../../types'
import { dateTime, plural } from '../../utils/format'
import { UploadForm } from './FeedsPage'
import { MappingForm } from './MappingForm'
import { RunBar, RunReport } from './RunReport'

export function FeedPage() {
  const { id = '' } = useParams()
  const query = useQuery({
    queryKey: ['feeds'],
    queryFn: feedsApi.list,
    select: (list) => list.find((f) => f.id === id) ?? null,
  })
  return (
    <Query query={query}>
      {(feed) => (feed ? <FeedView feed={feed} /> : <Empty title="Feed not found" />)}
    </Query>
  )
}

/** Four steps in a fixed order: the next one opens only when the one before is done. */
function Steps({ now }: { now: number }) {
  return (
    <ol className="mb-8 grid grid-cols-2 gap-px overflow-hidden rounded border border-line bg-line sm:grid-cols-4">
      {['Upload', 'Check columns', 'Test', 'Activate'].map((s, i) => (
        <li
          key={s}
          aria-current={i === now ? 'step' : undefined}
          className={`px-4 py-2.5 ${i === now ? 'bg-indigo font-medium text-white' : i < now ? 'bg-leaf-soft' : 'bg-white text-muted'}`}
        >
          {i + 1}. {s}
          {i < now && <span className="sr-only"> done</span>}
        </li>
      ))}
    </ol>
  )
}

function FeedView({ feed }: { feed: Feed }) {
  const [report, setReport] = useState<FeedRunDetail | null>(null)
  const [fewer, setFewer] = useState(false)
  const [onlyErrors, setOnlyErrors] = useState(false)
  const runs = useQuery({ queryKey: ['feed-runs', feed.id], queryFn: () => feedsApi.runs(feed.id) })
  const test = useAction(
    async (mapping: Record<string, string>) => {
      await feedsApi.saveMapping(feed.id, mapping)
      return feedsApi.test(feed.id)
    },
    { onSuccess: setReport },
  )
  const publish = useAction(() => feedsApi.publish(feed.id, fewer), { onSuccess: setReport })
  const show = useAction((runId: string) => feedsApi.run(feed.id, runId), { onSuccess: setReport })
  const toggle = useAction(
    () => (feed.state === 'active' ? feedsApi.pause(feed.id) : feedsApi.resume(feed.id)),
    {
      success: (f) => (f.state === 'active' ? 'Feed is running' : 'Feed is paused'),
    },
  )
  const tested = report?.mode === 'test' && report.accepted_rows > 0
  const tooShort = report?.message.startsWith('Fewer rows')
  const done = feed.already_published
  return (
    <>
      <PageHeader
        title={feed.name}
        actions={
          <>
            <StatusBadge status={feed.state} />
            {feed.state !== 'draft' && (
              <Button look="secondary" busy={toggle.isPending} onClick={() => toggle.mutate()}>
                {feed.state === 'active' ? 'Pause' : 'Continue'}
              </Button>
            )}
          </>
        }
      >
        {feed.file_name}, uploaded {dateTime(feed.data_as_of)}
        {feed.mapping_version > 0 && `, column list version ${feed.mapping_version}`}
      </PageHeader>
      <Steps now={done ? 4 : tested ? 3 : test.isPending ? 2 : 1} />
      {!done && (
        <Section title="Which column is what?">
          <MappingForm
            key={feed.file_name + feed.data_as_of}
            feed={feed}
            busy={test.isPending}
            onTest={test.mutate}
          />
        </Section>
      )}
      {(test.isPending || publish.isPending) && <Loading label="Checking your rows" />}
      {report && !test.isPending && !publish.isPending && (
        <Section title={report.mode === 'test' ? 'Test result' : 'Run report'}>
          <RunReport run={report} />
          {!done && (tested || tooShort) && (
            <div className="mt-4 space-y-2">
              {tooShort && (
                <Checkbox
                  label="I checked it: my list is really shorter now"
                  checked={fewer}
                  onChange={setFewer}
                />
              )}
              <Button disabled={!!tooShort && !fewer} onClick={() => publish.mutate()}>
                {feed.state === 'draft' ? 'Activate feed' : 'Run now'}:{' '}
                {plural(report.accepted_rows || report.total_rows, 'row')}
              </Button>
            </div>
          )}
        </Section>
      )}
      {done && !report && (
        <div className="mb-8">
          <Notice tone="good" title={feed.last_message || 'This file is published'}>
            Upload a newer file to change your offers. The same file twice changes nothing.
          </Notice>
        </div>
      )}
      <Section title="Run history">
        <Checkbox label="Only runs with errors" checked={onlyErrors} onChange={setOnlyErrors} />
        <Query query={runs}>
          {(rows) =>
            rows.length ? (
              <Table
                label="Feed runs"
                rows={rows.filter((r) => !onlyErrors || r.rejected_rows > 0 || r.status === 'blocked')}
                rowKey={(r) => r.id}
                columns={[
                  {
                    header: 'Time',
                    cell: (r) => <span className="whitespace-nowrap">{dateTime(r.created_at)}</span>,
                  },
                  { header: 'Kind', cell: (r) => (r.mode === 'test' ? 'Test' : 'Run') },
                  { header: 'Rows', cell: (r) => <RunBar run={r} /> },
                  { header: 'Result', cell: (r) => <StatusBadge status={r.status} /> },
                  {
                    header: 'Report',
                    cell: (r) => (
                      <Button look="plain" onClick={() => show.mutate(r.id)}>
                        Open
                      </Button>
                    ),
                  },
                ]}
              />
            ) : (
              <Empty title="No runs yet">The test shows which rows are good.</Empty>
            )
          }
        </Query>
      </Section>
      <UploadForm name={feed.name} />
      {feed.state !== 'draft' && <Schedule feed={feed} />}
    </>
  )
}

function Schedule({ feed }: { feed: Feed }) {
  const [url, setUrl] = useState(feed.source_url ?? '')
  const [hours, setHours] = useState(String(feed.every_hours ?? 4))
  const save = useAction(() => feedsApi.schedule(feed.id, { source_url: url, every_hours: Number(hours) }), {
    success: 'Schedule saved. The first run starts now',
  })
  return (
    <Section title="Read the file automatically">
      <Panel>
        <form
          className="grid items-start gap-4 sm:grid-cols-[minmax(0,1fr)_9rem]"
          onSubmit={(e) => {
            e.preventDefault()
            save.mutate()
          }}
        >
          <Input
            label="Web address of the file"
            type="url"
            required
            pattern="https://.+"
            placeholder="https://"
            hint="If it cannot be read, we try again after 5, 15 and 45 minutes"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
          />
          <Input
            label="Every … hours"
            type="number"
            min={1}
            max={168}
            value={hours}
            onChange={(e) => setHours(e.target.value)}
          />
          <div>
            <Button type="submit" look="secondary" busy={save.isPending}>
              Save schedule
            </Button>
          </div>
        </form>
      </Panel>
    </Section>
  )
}

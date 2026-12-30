import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { agentsApi } from '../../api/agents'
import { CodeField } from '../../components/CodeField'
import { Dialog } from '../../components/Dialog'
import { Query } from '../../components/Query'
import { StatusBadge } from '../../components/StatusBadge'
import { Button, Checkbox, Empty, LinkButton, Notice, PageHeader, Section } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { Permissions, Profile, Revoke } from '../../types'
import { dateTime, day, money, plural, words } from '../../utils/format'
import { ApplyDialog } from './ApplyDialog'
import { PermissionsForm } from './PermissionsForm'
import { scopeLabel } from './scopes'

export function AgentsPage() {
  const profiles = useQuery({
    queryKey: ['agent-profiles'],
    queryFn: agentsApi.profiles,
    refetchInterval: 15_000,
  })
  const apps = useQuery({ queryKey: ['agent-apps'], queryFn: agentsApi.apps })
  const [applying, setApplying] = useState(false)
  const [ended, setEnded] = useState(false)
  const [stopped, setStopped] = useState<Record<string, Revoke>>({})
  const connected = new Set(profiles.data?.filter((p) => p.status === 'active').map((p) => p.agent_app_id))
  return (
    <>
      <PageHeader title="My agents">
        An AI agent can search and prepare purchases for you, inside limits that you set. You approve every
        purchase yourself.
      </PageHeader>
      <Section>
        <Query query={profiles}>
          {(list) =>
            list.length ? (
              <>
                {!list.some((p) => p.status === 'active') && !Object.keys(stopped).length && (
                  <Empty title="No agent is connected">You can shop without one.</Empty>
                )}
                {list.some((p) => p.status !== 'active') && (
                  <Checkbox label="Also show ended connections" checked={ended} onChange={setEnded} />
                )}
                <ul className="space-y-4">
                  {list
                    .filter((p) => ended || p.status === 'active' || stopped[p.id])
                    .map((p) => (
                      <AgentCard
                        key={p.id}
                        profile={p}
                        stopped={stopped[p.id]}
                        onStopped={(r) => setStopped({ ...stopped, [p.id]: r })}
                      />
                    ))}
                </ul>
              </>
            ) : (
              <Empty title="No agent is connected">You can shop without one.</Empty>
            )
          }
        </Query>
      </Section>
      <Section
        title="Agents that ShopSherpa has reviewed"
        actions={
          <Button look="plain" onClick={() => setApplying(true)}>
            Register your own agent
          </Button>
        }
      >
        <Query query={apps}>
          {(list) => (
            <ul className="divide-y divide-line rounded border border-line bg-white">
              {list.map((a) => (
                <li key={a.id} className="flex flex-wrap items-center justify-between gap-4 p-5">
                  <div className="max-w-[60ch]">
                    <h3>{a.name}</h3>
                    <p>{a.description}</p>
                    <p className="text-sm text-muted">Made by {a.developer}</p>
                  </div>
                  {connected.has(a.id) ? (
                    <span className="text-muted">Connected</span>
                  ) : a.name === 'Mitra' ? (
                    <p className="max-w-xs text-sm">
                      Start the test program in the <code>backend</code> folder. It opens the consent page:{' '}
                      <code className="break-words">.venv/bin/python scripts/mitra_agent.py</code>
                    </p>
                  ) : (
                    <LinkButton to={`/connect?client_id=${a.client_id}`}>Connect {a.name}</LinkButton>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Query>
      </Section>
      {applying && <ApplyDialog onClose={() => setApplying(false)} />}
    </>
  )
}

function AgentCard({
  profile: p,
  stopped,
  onStopped,
}: {
  profile: Profile
  stopped?: Revoke
  onStopped: (r: Revoke) => void
}) {
  const [editing, setEditing] = useState(false)
  const stop = useAction(() => agentsApi.revoke(p.id), { onSuccess: onStopped })
  const used = Math.min(100, (p.spent_this_month_paise / p.monthly_limit_paise) * 100)
  const buys = p.scopes.includes('order.request')
  return (
    <li className="rounded border border-line bg-white p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <h2>
          {p.agent_name} <StatusBadge status={p.status} />
        </h2>
        <p className="text-muted">
          {p.last_call_at ? `Last action ${dateTime(p.last_call_at)}` : 'No action yet'}
        </p>
      </div>
      {p.agent_status !== 'approved' && (
        <div className="mt-3">
          <Notice tone="bad" title={`ShopSherpa has ${p.agent_status} this agent for all buyers`}>
            {p.agent_status_note}
          </Notice>
        </div>
      )}
      {stopped && (
        <div className="mt-3">
          <Notice tone="good" title={`${p.agent_name} was stopped at ${dateTime(stopped.revoked_at)}`}>
            {plural(stopped.cancelled_requests, 'open request was', 'open requests were')} cancelled.
          </Notice>
        </div>
      )}
      <div className="mt-4 grid gap-x-10 gap-y-4 md:grid-cols-2">
        <ul>
          {p.scopes.map((s) => (
            <li key={s}>{scopeLabel(s)}</li>
          ))}
          <li className="mt-1 text-muted">In {p.category_slugs.map(words).join(', ')}</li>
        </ul>
        {buys && (
          <div>
            <p className="amount">
              {money(p.spent_this_month_paise)} of {money(p.monthly_limit_paise)} this month
            </p>
            <div
              className="mt-1 h-2 bg-paper"
              role="img"
              aria-label={`${Math.round(used)}% of the monthly limit`}
            >
              <div className="h-2 bg-indigo" style={{ width: `${used}%` }} />
            </div>
            <p className="amount mt-1 text-sm text-muted">
              Up to {money(p.per_order_limit_paise)} for one order. You approve every purchase.
            </p>
          </div>
        )}
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <Link className="inline-flex min-h-11 items-center text-indigo underline" to={`/agents/${p.id}`}>
          See activity
        </Link>
        {p.status === 'active' && (
          <>
            <Button look="secondary" onClick={() => setEditing(true)}>
              Change limits
            </Button>
            <Button look="danger" busy={stop.isPending} onClick={() => stop.mutate()}>
              Stop {p.agent_name}
            </Button>
            <span className="text-sm text-muted">Ends {day(p.expires_at)}</span>
          </>
        )}
      </div>
      {editing && <ChangeDialog profile={p} onClose={() => setEditing(false)} />}
    </li>
  )
}

function ChangeDialog({ profile: p, onClose }: { profile: Profile; onClose: () => void }) {
  const [code, setCode] = useState('')
  const change = useAction((d: Permissions) => agentsApi.change(p.id, d), {
    success: 'Saved. It counts from the next call of the agent',
    onSuccess: onClose,
  })
  return (
    <Dialog title={`Rights of ${p.agent_name}`} onClose={onClose}>
      <PermissionsForm
        initial={p as Permissions}
        submitLabel="Save"
        busy={change.isPending}
        onSubmit={(r) => change.mutate({ ...r, code: code || null })}
      >
        {(r) => {
          const more =
            r.per_order_limit_paise > p.per_order_limit_paise ||
            r.monthly_limit_paise > p.monthly_limit_paise ||
            r.scopes.some((s) => !p.scopes.includes(s)) ||
            r.category_slugs.some((c) => !p.category_slugs.includes(c))
          return more ? (
            <div className="space-y-2">
              <p>You are giving more rights, so we check that it is really you.</p>
              <CodeField purpose="agent" value={code} onChange={setCode} />
            </div>
          ) : (
            <p className="text-muted">Lower limits work at once, without a code.</p>
          )
        }}
      </PermissionsForm>
    </Dialog>
  )
}

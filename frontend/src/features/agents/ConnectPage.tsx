import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { agentsApi } from '../../api/agents'
import { CodeField } from '../../components/CodeField'
import { Query } from '../../components/Query'
import { Button, Checkbox, Empty, LinkButton, PageHeader, Panel } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { ConnectRequest } from '../../types'
import { PermissionsForm, type Rights } from './PermissionsForm'
import { CONSENT_DAYS, consentText, type Scope } from './scopes'

/** The consent page (OAuth). An agent sends the buyer here, and the browser returns to the agent with a one-time code. */
export function ConnectPage() {
  const [params] = useSearchParams()
  const clientId = params.get('client_id') ?? ''
  const query = useQuery({
    queryKey: ['connect', clientId],
    queryFn: () => agentsApi.connectRequest(clientId),
    enabled: !!clientId,
  })
  if (!clientId)
    return (
      <Empty title="No agent has asked">
        <p className="mb-4">An agent opens this page itself. You can also start from the list of agents.</p>
        <LinkButton to="/agents">My agents</LinkButton>
      </Empty>
    )
  return (
    <div className="mx-auto max-w-2xl">
      <Query query={query}>{(app) => <Consent app={app} params={params} />}</Query>
    </div>
  )
}

function Consent({ app, params }: { app: ConnectRequest; params: URLSearchParams }) {
  const [code, setCode] = useState('')
  const [adult, setAdult] = useState(false)
  const wanted = (params.get('scope') ?? '').split(/[ +]/).filter(Boolean) as Scope[]
  const back = (extra: Record<string, string>) => {
    const url = new URL(app.redirect_uri)
    Object.entries({ ...extra, state: params.get('state') ?? '' }).forEach(([k, v]) =>
      url.searchParams.set(k, v),
    )
    window.location.assign(url.toString())
  }
  const connect = useAction(
    (rights: Rights) =>
      agentsApi.connect({
        ...rights,
        client_id: app.client_id,
        valid_days: CONSENT_DAYS,
        consent: true,
        adult: true,
        code,
        code_challenge: params.get('code_challenge'),
      }),
    { onSuccess: (p) => back({ code: p.authorization_code }) },
  )
  return (
    <>
      <PageHeader title={`Connect ${app.name}?`}>
        {app.description} Made by {app.developer}.{' '}
        <a className="text-indigo underline" href={app.privacy_url} target="_blank" rel="noreferrer">
          How it uses your data
        </a>
      </PageHeader>
      <Panel>
        <PermissionsForm
          wanted={wanted}
          submitLabel={`Yes, connect ${app.name}`}
          busy={connect.isPending}
          ready={code.length === 6 && adult}
          onSubmit={(r) => connect.mutate(r)}
        >
          {(r) => (
            <div className="space-y-5 border-t border-line pt-5">
              <p data-testid="consent" className="text-lg">
                {consentText(app.name, r)}
              </p>
              <Checkbox label="I am 18 or older" checked={adult} onChange={setAdult} />
              <CodeField purpose="agent" value={code} onChange={setCode} />
            </div>
          )}
        </PermissionsForm>
        <Button look="plain" className="mt-3" onClick={() => back({ error: 'access_denied' })}>
          No, go back
        </Button>
      </Panel>
    </>
  )
}

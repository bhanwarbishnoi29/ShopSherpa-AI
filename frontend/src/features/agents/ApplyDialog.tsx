import { useState } from 'react'
import { z } from 'zod'
import { agentsApi } from '../../api/agents'
import { Dialog } from '../../components/Dialog'
import { Button, Input, Notice, TextArea } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import { useForm } from '../../hooks/useForm'
import type { AgentAppCredentials } from '../../types'
import { email, text } from '../../utils/validation'

const schema = z.object({
  name: text(2, 80),
  developer: text(2, 120),
  contact_email: email,
  privacy_url: z.url('Enter a full web address'),
  redirect_uri: z.url('Enter a full web address'),
  description: z.string().max(1000),
})

export function ApplyDialog({ onClose }: { onClose: () => void }) {
  const [done, setDone] = useState<AgentAppCredentials | null>(null)
  const form = useForm(schema, {
    name: '',
    developer: '',
    contact_email: '',
    privacy_url: '',
    redirect_uri: '',
    description: '',
  })
  const apply = useAction(agentsApi.apply, { onSuccess: setDone })
  if (done) {
    return (
      <Dialog title={`${done.name} is waiting for review`} onClose={onClose}>
        <Notice tone="warn" title="Save these credentials now. The secret is shown only once" />
        <dl className="mt-4 space-y-3">
          <dt className="font-medium">Client ID</dt>
          <dd className="break-all rounded bg-paper p-3">
            <code>{done.client_id}</code>
          </dd>
          <dt className="font-medium">Client secret</dt>
          <dd className="break-all rounded bg-paper p-3">
            <code>{done.client_secret}</code>
          </dd>
        </dl>
      </Dialog>
    )
  }
  return (
    <Dialog title="Register your own agent" onClose={onClose}>
      <form noValidate className="space-y-4" onSubmit={form.submit((d) => apply.mutate(d))}>
        <p className="text-muted">
          For developers. ShopSherpa reviews each agent before buyers can connect it.
        </p>
        <Input label="Agent name" {...form.field('name')} />
        <Input label="Developer or company" {...form.field('developer')} />
        <Input label="Contact e-mail" type="email" {...form.field('contact_email')} />
        <Input label="Privacy page" type="url" placeholder="https://" {...form.field('privacy_url')} />
        <Input
          label="Return address after consent"
          type="url"
          placeholder="https://"
          hint="The buyer's browser goes back there with a one-time code"
          {...form.field('redirect_uri')}
        />
        <TextArea label="What does it do?" {...form.field('description')} />
        <Button type="submit" busy={apply.isPending}>
          Send for review
        </Button>
      </form>
    </Dialog>
  )
}

import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { accountApi } from '../../api/auth'
import { Dialog } from '../../components/Dialog'
import { Query } from '../../components/Query'
import { Button, LinkButton, PageHeader, Panel, Section } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import { words } from '../../utils/format'
import { useAuth } from '../auth/AuthContext'
import { AddressForm } from './AddressForm'

export function AccountPage() {
  const { user } = useAuth()
  if (!user) return null
  return (
    <>
      <PageHeader title="My account">
        {user.full_name}, {user.email}. {words(user.role)}
        {user.organization_name !== user.full_name && ` at ${user.organization_name}`}.
      </PageHeader>
      {user.role === 'consumer' && <Addresses />}
      <Section title="History">
        <p className="mb-3 max-w-[65ch]">
          Sign-ins, approvals, payments and changes of your account. Nobody can change or delete an entry.
        </p>
        <LinkButton look="secondary" to="/activity">
          See the history
        </LinkButton>
      </Section>
      {user.role === 'consumer' && <DeleteAccount />}
    </>
  )
}

function Addresses() {
  const query = useQuery({ queryKey: ['addresses'], queryFn: accountApi.addresses })
  const remove = useAction((id: string) => accountApi.removeAddress(id), { success: 'Address deleted' })
  return (
    <Section title="Delivery addresses">
      <Query query={query}>
        {(list) => (
          <Panel className="space-y-5">
            <p className="text-muted">
              Stored encrypted. An AI agent sees only the name, for example “Home”, never the address.
            </p>
            {list.length > 0 && (
              <ul className="divide-y divide-line border-y border-line">
                {list.map((a) => (
                  <li key={a.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                    <span>
                      <b>{a.label}</b>: {a.text}, {a.pincode}
                    </span>
                    <Button look="plain" onClick={() => remove.mutate(a.id)}>
                      Delete
                    </Button>
                  </li>
                ))}
              </ul>
            )}
            <AddressForm />
          </Panel>
        )}
      </Query>
    </Section>
  )
}

function DeleteAccount() {
  const { logout } = useAuth()
  const navigate = useNavigate()
  const [asking, setAsking] = useState(false)
  const remove = useAction(accountApi.deleteAccount, {
    success: (r) => `Account deleted. Kept by law: ${r.kept.join(', ')}`,
    onSuccess: async () => {
      await logout()
      navigate('/')
    },
  })
  return (
    <Section title="Delete my account">
      <p className="mb-3 max-w-[65ch]">
        Your name, e-mail and addresses are removed and your agents are stopped. Orders and payments stay
        without your name, because tax law asks for them.
      </p>
      <Button look="danger" onClick={() => setAsking(true)}>
        Delete account
      </Button>
      {asking && (
        <Dialog title="Delete your account?" onClose={() => setAsking(false)}>
          <p className="mb-4">This cannot be undone.</p>
          <Button look="danger" busy={remove.isPending} onClick={() => remove.mutate()}>
            Delete my account
          </Button>
        </Dialog>
      )}
    </Section>
  )
}

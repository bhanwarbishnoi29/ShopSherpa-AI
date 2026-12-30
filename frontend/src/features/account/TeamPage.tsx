import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { z } from 'zod'
import { authApi } from '../../api/auth'
import { Dialog } from '../../components/Dialog'
import { Query } from '../../components/Query'
import { Table } from '../../components/Table'
import { Button, Input, PageHeader, Select } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import { useForm } from '../../hooks/useForm'
import { money, words } from '../../utils/format'
import { email, password, rupees, text } from '../../utils/validation'
import { useAuth } from '../auth/AuthContext'

const schema = z.object({
  full_name: text(2, 120),
  email,
  password,
  role: z.enum(['requester', 'approver', 'catalogue_manager']),
  limit: rupees(),
})

/** Colleagues of a buying company, or the users of a shop. */
export function TeamPage() {
  const role = useAuth().user?.role
  const buying = role === 'requester' || role === 'approver'
  const [adding, setAdding] = useState(false)
  const query = useQuery({ queryKey: ['team'], queryFn: authApi.colleagues })
  return (
    <>
      <PageHeader
        title={buying ? 'Team' : 'Users'}
        actions={role !== 'approver' && <Button onClick={() => setAdding(true)}>Add a colleague</Button>}
      >
        {buying
          ? 'Requesters buy up to their own limit. Above it, an approver decides. Nobody can approve their own request.'
          : 'A catalogue manager works with products, feeds, orders and returns, but not with bank details and settings.'}
      </PageHeader>
      <Query query={query}>
        {(rows) => (
          <Table
            label="Team"
            rows={rows}
            rowKey={(u) => u.id}
            columns={[
              { header: 'Name', cell: (u) => u.full_name },
              { header: 'E-mail', cell: (u) => u.email },
              { header: 'Role', cell: (u) => words(u.role) },
              {
                header: 'Own limit',
                number: true,
                cell: (u) =>
                  u.role === 'requester'
                    ? money(u.spending_limit_paise)
                    : u.role === 'approver'
                      ? 'Approves others'
                      : '',
              },
            ]}
          />
        )}
      </Query>
      {adding && <AddDialog buying={buying} onClose={() => setAdding(false)} />}
    </>
  )
}

function AddDialog({ buying, onClose }: { buying: boolean; onClose: () => void }) {
  const form = useForm(schema, {
    full_name: '',
    email: '',
    password: '',
    role: buying ? 'approver' : 'catalogue_manager',
    limit: '0',
  })
  const add = useAction(authApi.addColleague, {
    success: (u) => `${u.full_name} can sign in now`,
    onSuccess: onClose,
  })
  return (
    <Dialog title="Add a colleague" onClose={onClose}>
      <form
        noValidate
        className="space-y-4"
        onSubmit={form.submit((d) =>
          add.mutate({
            full_name: d.full_name,
            email: d.email,
            password: d.password,
            role: d.role,
            spending_limit_paise: d.role === 'requester' ? d.limit : 0,
          }),
        )}
      >
        <Input label="Name" {...form.field('full_name')} />
        <Input label="E-mail" type="email" {...form.field('email')} />
        <Input
          label="First password"
          type="password"
          autoComplete="new-password"
          hint="At least 10 characters"
          {...form.field('password')}
        />
        {buying && (
          <Select label="Role" {...form.field('role')}>
            <option value="approver">Approver</option>
            <option value="requester">Requester</option>
          </Select>
        )}
        {form.values.role === 'requester' && (
          <Input label="Own limit (₹)" inputMode="numeric" {...form.field('limit')} />
        )}
        <Button type="submit" busy={add.isPending}>
          Add colleague
        </Button>
      </form>
    </Dialog>
  )
}

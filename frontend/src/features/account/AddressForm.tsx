import { z } from 'zod'
import { accountApi } from '../../api/auth'
import { Button, Input } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import { useForm } from '../../hooks/useForm'
import type { Address, AddressIn } from '../../types'
import { pincode, text } from '../../utils/validation'

const schema = z.object({
  label: text(1, 40, 'Give it a name, for example Home'),
  text: text(5, 500),
  pincode,
})

export function AddressForm({ pin = '', onSaved }: { pin?: string; onSaved?: (a: Address) => void }) {
  const form = useForm(schema, { label: '', text: '', pincode: pin })
  const save = useAction((a: AddressIn) => accountApi.addAddress(a), {
    success: 'Address saved',
    onSuccess: (a) => {
      form.setValues({ label: '', text: '', pincode: '' })
      onSaved?.(a)
    },
  })
  return (
    <form noValidate className="grid gap-4 sm:grid-cols-2" onSubmit={form.submit((d) => save.mutate(d))}>
      <Input label="Name of the address" placeholder="Home" {...form.field('label')} />
      <Input label="PIN code" inputMode="numeric" maxLength={6} {...form.field('pincode')} />
      <div className="sm:col-span-2">
        <Input label="House, street and city" autoComplete="street-address" {...form.field('text')} />
      </div>
      <div>
        <Button type="submit" look="secondary" busy={save.isPending}>
          Save address
        </Button>
      </div>
    </form>
  )
}

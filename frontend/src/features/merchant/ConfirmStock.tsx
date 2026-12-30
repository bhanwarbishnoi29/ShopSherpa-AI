import { merchantApi } from '../../api/merchant'
import { Button } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import { plural } from '../../utils/format'

export function ConfirmStock() {
  const confirm = useAction(merchantApi.confirmStock, {
    success: (r) => `Stock confirmed for ${plural(r.updated, 'offer')}`,
  })
  return (
    <Button look="secondary" busy={confirm.isPending} onClick={() => confirm.mutate()}>
      I counted: all stock is right
    </Button>
  )
}

import { useRef } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { checkoutApi } from '../../api/checkout'
import { Button } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { OfferResult } from '../../types'
import { newKey } from '../../utils/id'
import { useAuth } from '../auth/AuthContext'

/** "Choose" confirms price and stock with a new quote and opens the approval page. */
export function QuoteButton({
  offer,
  pincode,
  searchId,
}: {
  offer: OfferResult
  pincode: string | null
  searchId?: string
}) {
  const { user } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const key = useRef(newKey()) // the same key on a repeated click means only one quote
  const create = useAction(
    () => checkoutApi.createQuote(offer.offer_id, offer.quantity, pincode!, key.current, searchId),
    {
      onSuccess: (quote) => {
        key.current = newKey()
        navigate(`/approve/${quote.id}`)
      },
    },
  )
  const add = useAction(() => checkoutApi.putInCart(offer.offer_id, offer.quantity), {
    success: 'Added to the cart',
  })
  if (user && user.role !== 'consumer') return null
  if (!user)
    return (
      <Button onClick={() => navigate('/login', { state: { from: location.pathname + location.search } })}>
        Sign in to buy
      </Button>
    )
  if (!offer.can_quote) return <Button disabled>Not available</Button>
  return (
    <div className="flex flex-wrap gap-2 md:flex-col">
      <Button disabled={!pincode} busy={create.isPending} onClick={() => create.mutate()}>
        {pincode ? 'Choose' : 'Add PIN code'}
      </Button>
      <Button look="secondary" busy={add.isPending} onClick={() => add.mutate()}>
        Add to cart
      </Button>
    </div>
  )
}

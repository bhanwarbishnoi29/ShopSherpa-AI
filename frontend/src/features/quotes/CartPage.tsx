import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { checkoutApi } from '../../api/checkout'
import { Query } from '../../components/Query'
import { Button, Empty, Input, LinkButton, PageHeader, Panel, Section } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import { money, plural } from '../../utils/format'
import { useAuth } from '../auth/AuthContext'

export function CartPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [pin, setPin] = useState(user?.pincode ?? '')
  const valid = /^[1-9]\d{5}$/.test(pin)
  const query = useQuery({
    queryKey: ['cart', valid ? pin : ''],
    queryFn: () => checkoutApi.cart(valid ? pin : undefined),
    placeholderData: (old) => old,
  })
  const change = useAction((v: { id: string; quantity: number }) => checkoutApi.putInCart(v.id, v.quantity))
  const remove = useAction((id: string) => checkoutApi.removeFromCart(id))
  const checkout = useAction(() => checkoutApi.checkoutCart(pin), {
    onSuccess: (quotes) => navigate(quotes.length === 1 ? `/approve/${quotes[0].id}` : '/quotes'),
  })
  return (
    <>
      <PageHeader title="Cart">
        Each seller sends its own parcel, so you approve one purchase for each seller.
      </PageHeader>
      <Query query={query}>
        {(groups) =>
          groups.length ? (
            <>
              {groups.map((g) => (
                <Section key={g.merchant_id} title={g.merchant_name}>
                  <Panel>
                    <ul className="divide-y divide-line">
                      {g.items.map((i) => (
                        <li
                          key={i.offer_id}
                          className="grid items-end gap-3 py-3 first:pt-0 sm:grid-cols-[minmax(0,1fr)_7rem_7rem_auto]"
                        >
                          <Link className="self-center hover:underline" to={`/products/${i.product_id}`}>
                            {i.title}
                          </Link>
                          <Input
                            label="Pieces"
                            type="number"
                            min={1}
                            max={i.available_qty}
                            defaultValue={i.quantity}
                            onBlur={(e) => {
                              const quantity = Math.max(1, Number(e.target.value) || 1)
                              if (quantity !== i.quantity) change.mutate({ id: i.offer_id, quantity })
                            }}
                          />
                          <span className="amount self-center sm:text-right">
                            {money(i.line_total_paise)}
                          </span>
                          <Button look="plain" onClick={() => remove.mutate(i.offer_id)}>
                            Remove
                          </Button>
                        </li>
                      ))}
                    </ul>
                    <p className="amount mt-3 border-t border-line pt-3">
                      Delivery {g.delivery_paise == null ? 'needs a PIN code' : money(g.delivery_paise)}.
                      Total <b>{money(g.total_paise)}</b>
                    </p>
                  </Panel>
                </Section>
              ))}
              <div className="flex flex-wrap items-end gap-3">
                <div className="w-36">
                  <Input
                    label="PIN code"
                    inputMode="numeric"
                    maxLength={6}
                    value={pin}
                    onChange={(e) => setPin(e.target.value)}
                  />
                </div>
                <Button disabled={!valid} busy={checkout.isPending} onClick={() => checkout.mutate()}>
                  Check price and stock with {plural(groups.length, 'seller')}
                </Button>
              </div>
            </>
          ) : (
            <Empty title="Your cart is empty">
              <LinkButton to="/">Find offers</LinkButton>
            </Empty>
          )
        }
      </Query>
    </>
  )
}

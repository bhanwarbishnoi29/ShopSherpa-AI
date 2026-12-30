import { useState } from 'react'
import { accountApi } from '../../api/auth'
import { catalogueApi } from '../../api/catalogue'
import { merchantApi } from '../../api/merchant'
import { Dialog } from '../../components/Dialog'
import { Badge, Button, Input, Select, TextArea } from '../../components/ui'
import { useAction } from '../../hooks/useAction'
import type { CorrectionIn, OfferFields, Product } from '../../types'
import { fullTitle, words } from '../../utils/format'
import { OfferForm } from './OfferForm'

interface Props {
  product: Product
  onClose: () => void
}

export function OfferDialog({ product, onClose }: Props) {
  const [variant, setVariant] = useState(product.variants[0].id)
  const [sku, setSku] = useState(product.variants[0].sku)
  const create = useAction(
    (data: OfferFields) => merchantApi.createOffer({ ...data, variant_id: variant, merchant_sku: sku }),
    { success: 'Offer is on sale', onSuccess: onClose },
  )
  return (
    <Dialog title={`Your offer for ${fullTitle(product)}`} onClose={onClose}>
      <div className="mb-4 grid gap-4 sm:grid-cols-2">
        <Select label="Variant" value={variant} onChange={(e) => setVariant(e.target.value)}>
          {product.variants.map((v) => (
            <option key={v.id} value={v.id}>
              {v.name}
            </option>
          ))}
        </Select>
        <Input label="Your SKU" value={sku} maxLength={80} onChange={(e) => setSku(e.target.value)} />
      </div>
      <OfferForm busy={create.isPending} submitLabel="Put on sale" onSubmit={create.mutate} />
    </Dialog>
  )
}

/** For products that this company created: text, picture, and facts with their source. */
export function EditDialog({ product, onClose }: Props) {
  const [name, setName] = useState(product.name)
  const [description, setDescription] = useState(product.description)
  const [facts, setFacts] = useState(product.variants)
  const save = useAction(
    () => catalogueApi.update(product.id, { name, description, version: product.version }),
    {
      success: 'Product saved',
      onSuccess: onClose,
    },
  )
  const image = useAction(
    async (file: File) => catalogueApi.setImage(product.id, await accountApi.upload('product_image', file)),
    { success: 'Picture saved', onSuccess: onClose },
  )
  const suggest = useAction(
    async () => {
      const { suggested } = await catalogueApi.suggestFacts(product.id)
      return { suggested, product: await catalogueApi.product(product.id) }
    },
    {
      success: (r) =>
        r.suggested.length ? `Found: ${r.suggested.map(words).join(', ')}` : 'No new facts in the text',
      onSuccess: (r) => setFacts(r.product.variants),
    },
  )
  const confirm = useAction(() => catalogueApi.confirmFacts(product.id), {
    success: 'Facts confirmed',
    onSuccess: (p) => setFacts(p.variants),
  })
  const open = facts.some((v) => v.facts.some((f) => f.status === 'suggested'))
  return (
    <Dialog title="Edit product" onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          save.mutate()
        }}
      >
        <Input
          label="Product name"
          required
          minLength={3}
          maxLength={200}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <TextArea
          label="Description"
          maxLength={4000}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />
        <Button type="submit" busy={save.isPending}>
          Save product
        </Button>
      </form>
      <section className="mt-6 space-y-3 border-t border-line pt-5">
        <h3>Facts</h3>
        {facts.map((v) => (
          <div key={v.id}>
            <b>{v.name}</b>
            {v.facts.map((f) => (
              <p key={f.name}>
                {words(f.name)}: {f.value} <span className="text-sm text-muted">({f.source})</span>{' '}
                {f.status === 'suggested' && <Badge tone="warn">Not confirmed</Badge>}
              </p>
            ))}
          </div>
        ))}
        <div className="flex flex-wrap gap-3">
          <Button look="secondary" busy={suggest.isPending} onClick={() => suggest.mutate()}>
            Find missing facts in the text
          </Button>
          {open && (
            <Button busy={confirm.isPending} onClick={() => confirm.mutate()}>
              These facts are right
            </Button>
          )}
        </div>
      </section>
      <section className="mt-6 border-t border-line pt-5">
        <Input
          label="Picture"
          type="file"
          accept="image/jpeg,image/png"
          hint="JPG or PNG, at least 800 pixels on the longer side"
          disabled={image.isPending}
          onChange={(e) => e.target.files?.[0] && image.mutate(e.target.files[0])}
        />
      </section>
    </Dialog>
  )
}

/** For a shared product of another company: propose, and an operator decides. */
export function CorrectionDialog({ product, onClose }: Props) {
  const facts = product.variants[0]?.facts.map((f) => f.name) ?? []
  const [input, setInput] = useState<CorrectionIn>({ field: 'name', new_value: '', reason: '' })
  const send = useAction(() => catalogueApi.propose(product.id, input), {
    success: 'Thank you. ShopSherpa checks your correction',
    onSuccess: onClose,
  })
  return (
    <Dialog title={`Correct ${fullTitle(product)}`} onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          send.mutate()
        }}
      >
        <p className="text-muted">
          Several shops use this product, so a person at ShopSherpa checks each change.
        </p>
        <Select
          label="What is wrong?"
          value={input.field}
          onChange={(e) => setInput({ ...input, field: e.target.value })}
        >
          {['name', 'brand', 'model', 'description', 'country_of_origin', ...facts].map((f) => (
            <option key={f} value={f}>
              {words(f)}
            </option>
          ))}
        </Select>
        <Input
          label="Right value"
          required
          value={input.new_value}
          onChange={(e) => setInput({ ...input, new_value: e.target.value })}
        />
        <Input
          label="How do you know?"
          required
          minLength={5}
          placeholder="It is printed on the box"
          value={input.reason}
          onChange={(e) => setInput({ ...input, reason: e.target.value })}
        />
        <Button type="submit" busy={send.isPending}>
          Send correction
        </Button>
      </form>
    </Dialog>
  )
}

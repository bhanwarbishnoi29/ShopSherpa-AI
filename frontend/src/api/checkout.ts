import type {
  ApproveRequest,
  CartGroup,
  Change,
  HelpRequest,
  Order,
  Page,
  PartnerSimulation,
  Payment,
  Quote,
  ReturnCreate,
} from '../types'
import { download, get, post, put, remove } from './client'

export const checkoutApi = {
  cart: (pincode?: string) => get<CartGroup[]>('/cart', { pincode: pincode || undefined }),
  putInCart: (offer_id: string, quantity: number) => put<CartGroup[]>('/cart/items', { offer_id, quantity }),
  removeFromCart: (offerId: string) => remove(`/cart/items/${offerId}`),
  checkoutCart: (deliver_to: string) => post<Quote[]>('/cart/checkout', { deliver_to }),
  createQuote: (offer_id: string, quantity: number, deliver_to: string, key: string, search_id?: string) =>
    post<Quote>('/quotes', { items: [{ offer_id, quantity }], deliver_to, search_id }, key),
  quotes: (page: number) => get<Page<Quote>>('/quotes', { page }),
  quote: (id: string) => get<Quote>(`/quotes/${id}`),
  changes: (id: string) => get<Change[]>(`/quotes/${id}/changes`),
  refresh: (id: string) => post<Quote>(`/quotes/${id}/refresh`),
  approve: (id: string, input: ApproveRequest, key: string) =>
    post<Payment>(`/quotes/${id}/approve`, input, key),
  decline: (id: string) => post<Quote>(`/quotes/${id}/decline`),
  payment: (id: string) => get<Payment>(`/payments/${id}`),
  pretendPartner: (id: string, input: PartnerSimulation) =>
    post<Payment>(`/payments/${id}/pretend-partner`, input),
  orders: (page: number) => get<Page<Order>>('/orders', { page }),
  order: (id: string) => get<Order>(`/orders/${id}`),
  confirmation: (o: Order) => download(`/orders/${o.id}/confirmation.pdf`, `${o.order_no}.pdf`),
  cancel: (id: string, reason: string) => post<Order>(`/orders/${id}/cancel`, { reason }),
  requestReturn: (id: string, input: ReturnCreate) => post<Order>(`/orders/${id}/returns`, input),
  help: (id: string, input: HelpRequest) => post<{ message: string }>(`/orders/${id}/help`, input),
}

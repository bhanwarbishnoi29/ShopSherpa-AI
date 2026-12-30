import type {
  AwardDecision,
  Budget,
  Comparison,
  InvoiceCreate,
  Page,
  PurchaseOrder,
  ReceiptCreate,
  RecommendRequest,
  Rfq,
  RfqCreate,
  RfqDraftText,
  SourcingReport,
  Supplier,
  SupplierQuote,
  SupplierQuoteCreate,
  SupplierRfq,
} from '../types'
import { download, get, http, post, put } from './client'

export const buyingApi = {
  suppliers: () => get<Supplier[]>('/suppliers'),
  rfqs: (page = 1, status?: string) => get<Page<Rfq>>('/rfqs', { page, status }),
  rfq: (id: string) => get<Rfq>(`/rfqs/${id}`),
  draftFromText: (text: string) => post<RfqDraftText>('/rfqs/draft-from-text', { text }),
  create: (input: RfqCreate) => post<Rfq>('/rfqs', input),
  update: (id: string, { send_now: _, ...input }: RfqCreate) => put<Rfq>(`/rfqs/${id}`, input),
  send: (id: string) => post<Rfq>(`/rfqs/${id}/send`),
  reopen: (id: string, deadline_at: string) => post<Rfq>(`/rfqs/${id}/reopen`, { deadline_at }),
  answerSupplier: (id: string, questionId: string, answer: string) =>
    post<Rfq>(`/rfqs/${id}/questions/${questionId}`, { answer }),
  includeLate: (id: string, merchantId: string) => post<Rfq>(`/rfqs/${id}/late-quotes/${merchantId}`),
  comparison: (id: string) => get<Comparison>(`/rfqs/${id}/comparison`),
  exportComparison: (rfq: Rfq, type: 'pdf' | 'xlsx') =>
    download(`/rfqs/${rfq.id}/comparison.${type}`, `${rfq.rfq_no}-comparison.${type}`),
  recommend: (id: string, input: RecommendRequest) => post<Rfq>(`/rfqs/${id}/recommend`, input),
  decide: (id: string, input: AwardDecision) => post<Rfq>(`/rfqs/${id}/approve`, input),
  answerApprover: (id: string, answer: string) => post<Rfq>(`/rfqs/${id}/approval-answer`, { answer }),
  createOrder: (id: string) => post<PurchaseOrder>(`/rfqs/${id}/purchase-order`),
  orders: (page = 1) => get<Page<PurchaseOrder>>('/purchase-orders', { page }),
  order: (id: string) => get<PurchaseOrder>(`/purchase-orders/${id}`),
  printOrder: (po: PurchaseOrder) => download(`/purchase-orders/${po.id}/order.pdf`, `${po.po_no}.pdf`),
  receive: (id: string, input: ReceiptCreate) =>
    post<PurchaseOrder>(`/purchase-orders/${id}/receipts`, input),
  budgets: () => get<Budget[]>('/budgets'),
  saveBudget: (category: string, amount_paise: number) =>
    put<Budget[]>('/budgets', { category, amount_paise }),
  report: (start: string, end: string) => get<SourcingReport>('/reports/sourcing', { start, end }),
}

export const supplyingApi = {
  inbox: () => get<SupplierRfq[]>('/supplier/rfqs'),
  /** Null when this supplier has not quoted yet. */
  async myQuote(rfqId: string): Promise<SupplierQuote | null> {
    const response = await http.get(`/supplier/quotes/${rfqId}`, {
      validateStatus: (s) => s === 200 || s === 404,
    })
    return response.status === 404 ? null : response.data
  },
  submit: (rfqId: string, supplierId: string, input: SupplierQuoteCreate) =>
    post<SupplierQuote>(`/rfqs/${rfqId}/suppliers/${supplierId}/quotes`, input),
  ask: (rfqId: string, text: string) => post<SupplierRfq>(`/supplier/rfqs/${rfqId}/questions`, { text }),
  decline: (rfqId: string) => post<void>(`/supplier/rfqs/${rfqId}/decline`),
  orders: (page = 1) => get<Page<PurchaseOrder>>('/supplier/purchase-orders', { page }),
  invoice: (id: string, input: InvoiceCreate) =>
    post<PurchaseOrder>(`/supplier/purchase-orders/${id}/invoices`, input),
}

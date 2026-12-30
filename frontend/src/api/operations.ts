import type {
  AgentActivity,
  AgentReview,
  Audit,
  Case,
  Correction,
  Join,
  MerchantReview,
  OperationsSummary,
  Page,
} from '../types'
import { get, post } from './client'

export const operationsApi = {
  summary: () => get<OperationsSummary>('/operations/summary'),
  merchants: () => get<MerchantReview[]>('/operations/merchants'),
  setMerchant: (id: string, status: 'active' | 'send_back' | 'closed', note: string) =>
    post<void>(`/operations/merchants/${id}/status`, { status, note }),
  agents: () => get<AgentReview[]>('/operations/agents'),
  setAgent: (id: string, status: 'approved' | 'paused' | 'stopped', note: string) =>
    post<AgentReview>(`/operations/agents/${id}/status`, { status, note }),
  activity: () => get<AgentActivity[]>('/operations/agent-activity'),
  joins: () => get<Join[]>('/operations/joins'),
  decideJoin: (id: string, decision: 'join' | 'separate', note: string) =>
    post<Join>(`/operations/joins/${id}`, { decision, note }),
  separate: (offerId: string, note: string) => post<void>(`/operations/offers/${offerId}/separate`, { note }),
  corrections: () => get<Correction[]>('/operations/corrections'),
  decideCorrection: (id: string, decision: 'accept' | 'reject') =>
    post<Correction>(`/operations/corrections/${id}/${decision}`),
  cases: (status: 'open' | 'closed') => get<Case[]>('/operations/cases', { status }),
  closeCase: (id: string, note: string) => post<Case>(`/operations/cases/${id}/close`, { note }),
  decideImage: (productId: string, decision: 'keep' | 'remove') =>
    post<void>(`/operations/products/${productId}/image/${decision}`),
  audit: (page: number, action?: string) =>
    get<Page<Audit>>('/operations/audit', { page, action: action || undefined }),
  myAudit: (page: number) => get<Page<Audit>>('/audit', { page }),
}

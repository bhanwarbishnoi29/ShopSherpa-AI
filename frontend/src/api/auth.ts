import type {
  Address,
  AddressIn,
  CodeSent,
  ColleagueCreate,
  NotificationList,
  RegisterRequest,
  Session,
  User,
} from '../types'
import { get, http, post, remove } from './client'

export const authApi = {
  me: () => get<User>('/me'),
  login: (email: string, password: string) => post<Session>('/auth/login', { email, password }),
  register: (input: RegisterRequest) => post<Session>('/auth/register', input),
  logout: () => post<void>('/auth/logout'),
  colleagues: () => get<User[]>('/auth/colleagues'),
  addColleague: (input: ColleagueCreate) => post<User>('/auth/colleagues', input),
}

export const accountApi = {
  addresses: () => get<Address[]>('/me/addresses'),
  addAddress: (input: AddressIn) => post<Address>('/me/addresses', input),
  removeAddress: (id: string) => remove(`/me/addresses/${id}`),
  deleteAccount: () => remove<{ kept: string[] }>('/me'),
  notifications: () => get<NotificationList>('/notifications'),
  readAll: () => post<void>('/notifications/read'),
  sendCode: (purpose: 'agent' | 'bank') => post<CodeSent>('/codes', { purpose }),
  async upload(kind: 'product_image' | 'return_photo' | 'merchant_document', file: File): Promise<string> {
    const form = new FormData()
    form.append('kind', kind)
    form.append('file', file)
    return (await http.post<{ id: string }>('/files', form)).data.id
  },
}

import type {
  Category,
  CorrectionIn,
  Page,
  ParseResponse,
  PriceCheck,
  PricePoint,
  Product,
  ProductCreate,
  ProductDetail,
  SearchFilters,
  SearchResponse,
} from '../types'
import { get, patch, post, put } from './client'

export const catalogueApi = {
  categories: () => get<Category[]>('/categories'),
  products: (params: { category?: string; q?: string; mine?: boolean; page?: number; page_size?: number }) =>
    get<Page<Product>>('/products', params),
  product: (id: string, pincode?: string, quantity = 1) =>
    get<ProductDetail>(`/products/${id}`, { pincode: pincode || undefined, quantity }),
  substitutes: (id: string) => get<Product[]>(`/products/${id}/substitutes`),
  priceHistory: (offerId: string) => get<PricePoint[]>(`/offers/${offerId}/price-history`),
  priceCheck: (offerId: string, quantity: number, pincode: string) =>
    get<PriceCheck>(`/offers/${offerId}/price`, { quantity, pincode }),
  create: (input: ProductCreate) => post<Product>('/products', input),
  update: (id: string, input: { name: string; description: string; version: number }) =>
    patch<Product>(`/products/${id}`, input),
  suggestFacts: (id: string) => post<{ suggested: string[] }>(`/products/${id}/suggest-facts`),
  confirmFacts: (id: string) => post<Product>(`/products/${id}/confirm-facts`),
  setImage: (id: string, file_id: string) => put<Product>(`/products/${id}/image`, { file_id }),
  reportImage: (id: string, note: string) => post<void>(`/products/${id}/report-image`, { note }),
  propose: (id: string, input: CorrectionIn) => post<void>(`/products/${id}/corrections`, input),
  parse: (text: string) => post<ParseResponse>('/assistant/parse', { text }),
  search: (filters: SearchFilters) => post<SearchResponse>('/search', { filters }),
}

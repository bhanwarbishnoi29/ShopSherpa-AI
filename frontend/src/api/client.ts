import axios, { type AxiosError } from 'axios'

/** The session is an HttpOnly cookie. Scripts cannot read it, so nothing secret is kept in the browser code. */
const baseURL = `${import.meta.env.VITE_API_URL ?? ''}/api/v1`
export const http = axios.create({ baseURL, withCredentials: true, timeout: 30_000 })

let onSessionEnd: () => void = () => {}
export const setSessionEndHandler = (handler: () => void) => {
  onSessionEnd = handler
}
http.interceptors.response.use(undefined, (error: AxiosError<{ error?: ApiProblem }>) => {
  if (error.response?.data?.error?.code === 'NOT_AUTHENTICATED') onSessionEnd()
  throw error
})

export interface ApiProblem {
  code: string
  message: string
  fields: { name: string; problem: string }[]
  details: Record<string, any>
  status: number
}

/** Every failure becomes one readable shape. */
export function problemOf(error: unknown): ApiProblem {
  const empty = { fields: [], details: {} }
  if (axios.isAxiosError(error)) {
    const body = (error.response?.data as { error?: ApiProblem } | undefined)?.error
    if (body) return { ...body, status: error.response!.status }
    if (!error.response)
      return {
        ...empty,
        code: 'NETWORK',
        message: 'The server cannot be reached. Check your connection and that the backend is running.',
        status: 0,
      }
    return {
      ...empty,
      code: 'HTTP',
      message: `The server answered with an error (${error.response.status}).`,
      status: error.response.status,
    }
  }
  return {
    ...empty,
    code: 'UNKNOWN',
    message: error instanceof Error ? error.message : 'Something went wrong.',
    status: 0,
  }
}

export async function get<T>(url: string, params?: object): Promise<T> {
  return (await http.get<T>(url, { params })).data
}
export async function post<T>(url: string, body?: unknown, idempotencyKey?: string): Promise<T> {
  const headers = idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined
  return (await http.post<T>(url, body ?? {}, { headers })).data
}
export async function put<T>(url: string, body: unknown): Promise<T> {
  return (await http.put<T>(url, body)).data
}
export async function patch<T>(url: string, body: unknown): Promise<T> {
  return (await http.patch<T>(url, body)).data
}
export async function remove<T = void>(url: string): Promise<T> {
  return (await http.delete<T>(url)).data
}

/** The address of a file for a plain link or an image. The cookie goes with it. */
export const fileUrl = (path: string) => `${baseURL}${path}`

export async function download(url: string, fileName: string): Promise<void> {
  const { data } = await http.get<Blob>(url, { responseType: 'blob' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(data)
  link.download = fileName
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}

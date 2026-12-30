import type { UseQueryResult } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { Failure, Loading } from './ui'

/** One place for the loading and error states of every screen. */
export function Query<T>({
  query,
  children,
}: {
  query: UseQueryResult<T>
  children: (data: T) => ReactNode
}) {
  if (query.isPending) return <Loading />
  if (query.isError) return <Failure error={query.error} retry={() => query.refetch()} />
  return <>{children(query.data)}</>
}

import { useQuery } from '@tanstack/react-query'
import { catalogueApi } from '../api/catalogue'

/** All categories. Products belong to the lowest level; agents are limited by the top level. */
export function useCategories() {
  const query = useQuery({ queryKey: ['categories'], queryFn: catalogueApi.categories, staleTime: Infinity })
  const all = query.data ?? []
  return { all, top: all.filter((c) => !c.parent_slug), leaves: all.filter((c) => c.parent_slug) }
}

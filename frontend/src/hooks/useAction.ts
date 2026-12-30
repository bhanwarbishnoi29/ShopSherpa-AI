import { useMutation, useQueryClient } from '@tanstack/react-query'
import { problemOf } from '../api/client'
import { useToast } from '../components/Toast'

interface Options<T> {
  success?: string | ((data: T) => string)
  onSuccess?: (data: T) => void
  quiet?: boolean
}

/** Run a change on the server, reload what is on the screen, and report the result to the user. */
export function useAction<T, A = void>(action: (args: A) => Promise<T>, options: Options<T> = {}) {
  const queries = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: action,
    onSuccess: async (data) => {
      await queries.invalidateQueries()
      if (options.success)
        toast(typeof options.success === 'function' ? options.success(data) : options.success, 'good')
      options.onSuccess?.(data)
    },
    onError: (error) => {
      if (!options.quiet) toast(problemOf(error).message, 'bad')
    },
  })
}

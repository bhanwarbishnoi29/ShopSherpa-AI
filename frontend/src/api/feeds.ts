import type { Feed, FeedRun, FeedRunDetail, FieldInfo, HeldPrice, Job, ScheduleIn } from '../types'
import { download, get, http, post, put } from './client'

const wait = (ms: number) => new Promise((done) => setTimeout(done, ms))

/** Large files run in the background. Ask every second until the run is ready. */
async function finished(feedId: string, answer: FeedRunDetail | Job): Promise<FeedRunDetail> {
  let job = answer as Job
  if (!('total_rows' in answer))
    while (true) {
      if (job.status === 'failed') throw new Error(job.error ?? 'The run failed')
      if (job.result) return feedsApi.run(feedId, job.result.run_id)
      await wait(1000)
      job = await get<Job>(`/jobs/${job.id}`)
    }
  return answer as FeedRunDetail
}

export const feedsApi = {
  list: () => get<Feed[]>('/feeds'),
  fields: () => get<FieldInfo[]>('/feeds/fields'),
  async upload(name: string, file: File, kind: string): Promise<Feed> {
    const form = new FormData()
    form.append('name', name)
    form.append('kind', kind)
    form.append('file', file)
    return (await http.post<Feed>('/feeds/upload', form)).data
  },
  example: () => download('/feeds/example.csv', 'example-feed.csv'),
  saveMapping: (id: string, mapping: Record<string, string>) =>
    put<Feed>(`/feeds/${id}/mapping`, { mapping }),
  test: async (id: string) => finished(id, await post<FeedRunDetail | Job>(`/feeds/${id}/test`)),
  publish: async (id: string, confirm_fewer_rows: boolean) =>
    finished(id, await post<FeedRunDetail | Job>(`/feeds/${id}/run`, { confirm_fewer_rows })),
  schedule: (id: string, input: ScheduleIn) => put<Feed>(`/feeds/${id}/schedule`, input),
  pause: (id: string) => post<Feed>(`/feeds/${id}/pause`),
  resume: (id: string) => post<Feed>(`/feeds/${id}/resume`),
  runs: (id: string) => get<FeedRun[]>(`/feeds/${id}/runs`),
  run: (id: string, runId: string) => get<FeedRunDetail>(`/feeds/${id}/runs/${runId}`),
  errorReport: (id: string, runId: string) =>
    download(`/feeds/${id}/runs/${runId}/errors.csv`, 'feed-errors.csv'),
  heldPrices: () => get<HeldPrice[]>('/feeds/held-prices'),
  decideHeld: (offerId: string, decision: 'accept' | 'reject') =>
    post<void>(`/feeds/held-prices/${offerId}`, { decision }),
}

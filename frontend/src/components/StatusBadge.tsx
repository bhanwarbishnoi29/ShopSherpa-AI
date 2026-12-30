import { plural, words } from '../utils/format'
import { Badge, type Tone } from './ui'

const GROUPS: [Tone, string][] = [
  [
    'good',
    'approved ordered delivered active published passed succeeded received matched ok quoted won completed done joined auto_joined accepted_correction',
  ],
  ['info', 'open accepted packed shipped issued invited closed under_review not_selected replaced'],
  [
    'warn',
    'pending awaiting_approval partial part_received part_shipped paused requested draft waiting registered details_complete payment_pending sent_to_partner running expired',
  ],
  [
    'bad',
    'rejected cancelled blocked failed revoked stopped refused error differences returned mismatch declined',
  ],
]
const TONE = Object.fromEntries(GROUPS.flatMap(([tone, list]) => list.split(' ').map((s) => [s, tone])))

export const StatusBadge = ({ status }: { status: string }) => (
  <Badge tone={TONE[status] ?? 'plain'}>{words(status === 'revoked' ? 'stopped' : status)}</Badge>
)

export function ago(hours: number): string {
  if (hours < 1) return `${Math.max(1, Math.round(hours * 60))} min ago`
  if (hours < 48) return `${plural(Math.round(hours), 'hour')} ago`
  return `${Math.round(hours / 24)} days ago`
}

/** Fresh up to 4 hours, "to be confirmed" up to 24, old up to 72, then hidden. */
export function StockBadge({ freshness, hours }: { freshness: string; hours: number }) {
  if (freshness === 'fresh') return <span className="text-sm text-muted">Stock updated {ago(hours)}</span>
  const text = {
    aging: `Stock to be confirmed, ${ago(hours)}`,
    old: `Old stock count, ${ago(hours)}`,
    too_old: `Hidden from buyers, counted ${ago(hours)}`,
  }[freshness]
  return <Badge tone={freshness === 'too_old' ? 'bad' : 'warn'}>{text}</Badge>
}

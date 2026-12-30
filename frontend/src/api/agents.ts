import type {
  AgentAppCreate,
  AgentAppCredentials,
  AgentCall,
  ConnectRequest,
  Page,
  Permissions,
  Profile,
  ProfileCreate,
  ProfileCreated,
  Revoke,
} from '../types'
import { download, get, patch, post } from './client'

export const agentsApi = {
  apps: () => get<ConnectRequest[]>('/agent-apps'),
  connectRequest: (clientId: string) =>
    get<ConnectRequest>(`/agent-apps/connect/${encodeURIComponent(clientId)}`),
  apply: (input: AgentAppCreate) => post<AgentAppCredentials>('/agent-apps', input),
  profiles: () => get<Profile[]>('/agent-profiles'),
  connect: (input: ProfileCreate) => post<ProfileCreated>('/agent-profiles', input),
  change: (id: string, input: Permissions) => patch<Profile>(`/agent-profiles/${id}`, input),
  revoke: (id: string) => post<Revoke>(`/agent-profiles/${id}/revoke`),
  calls: (id: string, page: number) => get<Page<AgentCall>>(`/agent-profiles/${id}/calls`, { page }),
  exportCalls: (id: string) => download(`/agent-profiles/${id}/calls.csv`, 'agent-activity.csv'),
}

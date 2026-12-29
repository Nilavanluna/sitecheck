export type Check = { rule: string; ok: boolean; detail: string }

export type Status =
  'ready' | 'blocked' | 'needs_person' | 'approved' | 'rejected' | 'replaced' | 'undone'

export type Proposal = {
  id: string
  parent_id: string | null
  message: string
  read_by: string
  status: Status
  summary: string
  change: Record<string, unknown> | null
  checks: Check[]
  affected: string[]
  suggestion_summary: string | null
  created_at: string
  decided_at: string | null
}

export type Vehicle = {
  id: string
  name: string
  kind: string
  cvrt_until: string | null
  off_from: string | null
  back_on: string | null
}

export type Job = {
  id: string
  name: string
  crew: string
  day: string
  deadline: string
  vehicles: string[]
  problems: string[]
}

export type Plan = { today: string; days: string[]; vehicles: Vehicle[]; jobs: Job[] }

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message)
  }
}

async function call<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError("Can't reach the server. Check your connection and try again.", 0)
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail
    throw new ApiError(
      typeof detail === 'string' ? detail : 'Something went wrong. Please try again.',
      response.status,
    )
  }
  return response.json()
}

export const createWorkspace = () => call<{ id: string }>('/workspaces', 'POST')

export const workspaceApi = (id: string) => {
  const root = `/workspaces/${encodeURIComponent(id)}`
  return {
    plan: () => call<Plan>(`${root}/plan`),
    history: () => call<Proposal[]>(`${root}/proposals`),
    send: (text: string) => call<Proposal>(`${root}/messages`, 'POST', { text }),
    undo: () => call<Proposal>(`${root}/undo`, 'POST'),
    decide: (proposalId: string, action: 'approve' | 'reject' | 'use-suggestion') =>
      call<Proposal>(`${root}/proposals/${proposalId}/${action}`, 'POST'),
  }
}

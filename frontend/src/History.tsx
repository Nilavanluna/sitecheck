import type { Proposal } from './api'

const LABELS: Record<Proposal['status'], string> = {
  ready: 'Waiting',
  blocked: 'Blocked',
  needs_person: 'Needs a person',
  approved: 'Approved',
  rejected: 'Rejected',
  replaced: 'Replaced',
  undone: 'Undone',
}

export function History({ proposals }: { proposals: Proposal[] }) {
  if (!proposals.length) return null
  return (
    <section className="wrap" id="history" aria-labelledby="history-title">
      <h2 id="history-title">Every message and decision</h2>
      <ol>
        {proposals.map((p) => (
          <li key={p.id}>
            <b className={p.status}>{LABELS[p.status]}</b>
            <span>
              {p.summary}
              <small>“{p.message}”</small>
            </span>
            <time dateTime={p.created_at}>
              {new Date(p.created_at).toLocaleTimeString('en-IE', {
                hour: '2-digit',
                minute: '2-digit',
              })}
            </time>
          </li>
        ))}
      </ol>
    </section>
  )
}

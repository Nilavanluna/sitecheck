import type { Proposal } from './api'

type Action = 'approve' | 'reject' | 'use-suggestion'
type Props = { proposal: Proposal | null; busy: boolean; onDecide: (action: Action) => void }

const HEADINGS: Record<Proposal['status'], string> = {
  ready: 'Ready to approve',
  blocked: 'Blocked by a rule',
  needs_person: 'Sent back to a person',
  approved: 'Approved',
  rejected: 'Rejected, the plan stays as it was',
  replaced: 'Replaced by the suggestion',
  undone: 'Undone, the plan is back as it was',
}

export function ProposalCard({ proposal, busy, onDecide }: Props) {
  if (!proposal) {
    return (
      <>
        <h2>Start with a message</h2>
        <p className="lead">
          Pick one from the list. The first one looks fine to most people, but it breaks a rule.
        </p>
      </>
    )
  }

  const { status, checks, affected, suggestion_summary: better } = proposal
  const open = status === 'ready' || status === 'blocked'

  return (
    <>
      <p className="quote">“{proposal.message}”</p>
      <h2 className={status === 'blocked' || status === 'needs_person' ? 'stop' : ''}>
        {HEADINGS[status]}
      </h2>
      <h3>{proposal.summary}</h3>

      {open && checks.length + affected.length > 0 && (
        <ul>
          {checks.map((c) => (
            <li key={c.rule} className={c.ok ? '' : 'no'}>
              <b>{c.ok ? 'Pass' : 'Blocked'}</b>
              <span>
                <strong>{c.rule}.</strong> {c.detail}
              </span>
            </li>
          ))}
          {affected.map((a) => (
            <li key={a} className="no">
              <b>Affects</b>
              <span>{a}</span>
            </li>
          ))}
        </ul>
      )}

      {status === 'blocked' && (
        <p className="tip">
          {better ? (
            <>
              <strong>This would pass:</strong> {better}
            </>
          ) : (
            'Nothing this week passes every rule. Someone needs to ring the customer or hire in.'
          )}
        </p>
      )}

      {open && (
        <div className="row">
          {status === 'ready' && (
            <button className="go" disabled={busy} onClick={() => onDecide('approve')}>
              {affected.length ? 'Record it and flag the jobs' : 'Approve'}
            </button>
          )}
          {status === 'blocked' && better && (
            <button className="go" disabled={busy} onClick={() => onDecide('use-suggestion')}>
              Check this instead
            </button>
          )}
          <button disabled={busy} onClick={() => onDecide('reject')}>
            Reject
          </button>
        </div>
      )}

      <p className="by">Read by: {proposal.read_by}</p>
      {proposal.change && (
        <details>
          <summary>See the structured change</summary>
          <pre>{JSON.stringify(proposal.change, null, 2)}</pre>
        </details>
      )}
    </>
  )
}

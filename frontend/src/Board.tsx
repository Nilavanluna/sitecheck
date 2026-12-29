import type { Plan } from './api'
import { shortDate, weekday } from './dates'

type Props = {
  plan: Plan
  changed: string
  canUndo: boolean
  onUndo: () => void
  onReset: () => void
}

export function Board({ plan, changed, canUndo, onUndo, onReset }: Props) {
  const name = Object.fromEntries(plan.vehicles.map((v) => [v.id, v.name]))
  const lastDay = plan.days.at(-1) ?? ''
  const notes = plan.vehicles.flatMap((v) => {
    if (v.off_from) {
      return [`${v.name} is off the road${v.back_on ? ` until ${weekday(v.back_on)}` : ''}.`]
    }
    return v.cvrt_until && v.cvrt_until < lastDay
      ? [`${v.name}'s CVRT runs out after ${weekday(v.cvrt_until)}.`]
      : []
  })

  return (
    <section id="plan" aria-labelledby="plan-title">
      <div className="wrap">
        <div className="top">
          <h2 id="plan-title">This week's plan</h2>
          <div className="row">
            <button disabled={!canUndo} onClick={onUndo}>
              Undo last change
            </button>
            <button onClick={onReset}>Start again</button>
          </div>
        </div>
        <div id="board">
          {plan.days.map((day) => {
            const jobs = plan.jobs.filter((j) => j.day === day)
            return (
              <div className="day" key={day}>
                <h3>
                  {weekday(day)} <small>{shortDate(day)}</small>
                </h3>
                {jobs.map((j) => (
                  <div
                    key={j.id}
                    className={`job${j.problems.length ? ' bad' : j.id === changed ? ' hit' : ''}`}
                  >
                    <strong>{j.name}</strong>
                    <span>
                      Crew {j.crew}, due {weekday(j.deadline)}
                    </span>
                    <span>{j.vehicles.map((v) => name[v]).join(', ')}</span>
                    {j.problems.map((p) => (
                      <em key={p}>{p}</em>
                    ))}
                  </div>
                ))}
                {!jobs.length && <p>No jobs</p>}
              </div>
            )
          })}
        </div>
        {notes.length > 0 && <p className="notes">{notes.join(' ')}</p>}
      </div>
    </section>
  )
}

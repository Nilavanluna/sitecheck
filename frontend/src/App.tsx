import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, createWorkspace, workspaceApi, type Plan, type Proposal } from './api'
import { Board } from './Board'
import { History } from './History'
import { Inbox } from './Inbox'
import { ProposalCard } from './ProposalCard'

const KEY = 'sitecheck-workspace'

const saved = () => {
  try {
    return localStorage.getItem(KEY)
  } catch {
    return null
  }
}

const save = (id: string) => {
  try {
    localStorage.setItem(KEY, id)
  } catch {
    // Private browsing: the workspace just won't survive a reload.
  }
}

export function App() {
  const [workspace, setWorkspace] = useState<string | null>(null)
  const [plan, setPlan] = useState<Plan | null>(null)
  const [history, setHistory] = useState<Proposal[]>([])
  const [current, setCurrent] = useState<Proposal | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const started = useRef(false)
  const card = useRef<HTMLElement>(null)

  const load = useCallback(async (id: string) => {
    const api = workspaceApi(id)
    const [nextPlan, nextHistory] = await Promise.all([api.plan(), api.history()])
    setPlan(nextPlan)
    setHistory(nextHistory)
  }, [])

  const run = useCallback(async (work: () => Promise<void>) => {
    setBusy(true)
    setError(null)
    try {
      await work()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Something went wrong. Please try again.')
    } finally {
      setBusy(false)
    }
  }, [])

  const startFresh = useCallback(async () => {
    const { id } = await createWorkspace()
    save(id)
    setWorkspace(id)
    setCurrent(null)
    await load(id)
  }, [load])

  useEffect(() => {
    if (started.current) return // StrictMode runs effects twice in development
    started.current = true
    void run(async () => {
      const id = saved()
      if (!id) return startFresh()
      try {
        await load(id)
        setWorkspace(id)
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) return startFresh()
        throw e
      }
    })
  }, [load, run, startFresh])

  const act = (work: (api: ReturnType<typeof workspaceApi>) => Promise<Proposal>) => {
    if (!workspace) return
    void run(async () => {
      try {
        setCurrent(await work(workspaceApi(workspace)))
        if (window.innerWidth <= 820) card.current?.scrollIntoView()
      } finally {
        await load(workspace)
      }
    })
  }

  return (
    <>
      <header>
        <div className="wrap">
          <h1>A site message shouldn't break the week's plan</h1>
          <p>
            Send a message the way people on site would. It becomes one clear change, fixed rules
            check it, and a person decides. Nothing moves until someone approves it.
          </p>
        </div>
      </header>

      {error && (
        <p className="error wrap" role="alert">
          {error}
        </p>
      )}

      <main className="wrap">
        <Inbox busy={busy || !workspace} onSend={(text) => act((api) => api.send(text))} />
        <section id="change" ref={card} aria-live="polite" aria-busy={busy}>
          <ProposalCard
            proposal={current}
            busy={busy}
            onDecide={(action) => current && act((api) => api.decide(current.id, action))}
          />
        </section>
      </main>

      {plan && (
        <Board
          plan={plan}
          changed={current?.status === 'approved' ? String(current.change?.job_id ?? '') : ''}
          canUndo={!busy && history.some((p) => p.status === 'approved')}
          onUndo={() => act((api) => api.undo())}
          onReset={() => void run(startFresh)}
        />
      )}
      <History proposals={history} />

      <footer>
        <div className="wrap">
          Sample jobs and machines, not a real firm. Your copy of the plan is private to this
          browser and is deleted after a week. Made by Nilavan R, Dublin.{' '}
          <a href="https://github.com/Nilavanluna">github.com/Nilavanluna</a>
        </div>
      </footer>
    </>
  )
}

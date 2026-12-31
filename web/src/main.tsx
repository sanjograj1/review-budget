import { StrictMode, useCallback, useEffect, useState, type FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import { call, signIn, type Summary } from './api'
import { Overview } from './Overview'
import { Queue } from './Queue'
import { Rules } from './Rules'
import './style.css'

const PAGES = ['Queue', 'Overview', 'Rules'] as const
type Page = (typeof PAGES)[number]
const fromHash = () => PAGES.find((p) => `#${p.toLowerCase()}` === location.hash) ?? 'Queue'

function App() {
  const [page, setPage] = useState<Page>(fromHash)
  const [ready, setReady] = useState<boolean | null>(null)
  const [summary, setSummary] = useState<Summary>()
  const [error, setError] = useState('')
  const refresh = useCallback(() => call<Summary>('/summary').then((s) => { setSummary(s); setError('') }, (e: Error) => setError(e.message)), [])

  useEffect(() => { signIn().then(() => setReady(true), () => setReady(false)) }, [])
  useEffect(() => {
    if (!ready) return
    refresh()
    const timer = setInterval(refresh, 5000)
    return () => clearInterval(timer)
  }, [ready, refresh])
  useEffect(() => {
    const go = () => setPage(fromHash())
    addEventListener('hashchange', go)
    return () => removeEventListener('hashchange', go)
  }, [])

  if (ready === null) return null
  if (!ready) return <SignIn onDone={() => setReady(true)} />
  return (
    <>
      <header>
        <strong className="brand">Review Budget</strong>
        <nav>{PAGES.map((p) => (
          <a key={p} href={`#${p.toLowerCase()}`} aria-current={p === page ? 'page' : undefined}>
            {p}{p === 'Queue' && summary ? <span className="count">{summary.waiting}</span> : null}
          </a>))}
        </nav>
        {summary && <Meter used={summary.minutes_used} budget={summary.minutes_budget} />}
      </header>
      {error && <p className="notice bad" role="alert">{error}</p>}
      {summary?.guard_on && <p className="notice bad" role="status"><b>Reviews are slipping.</b> Too many planted requests got approved, so more actions now need a person.</p>}
      <main>
        {page === 'Queue' && <Queue onDecided={refresh} />}
        {page === 'Overview' && summary && <Overview summary={summary} onChecked={refresh} />}
        {page === 'Rules' && <Rules onSaved={refresh} />}
      </main>
    </>
  )
}

function Meter({ used, budget }: { used: number; budget: number }) {
  return (
    <div className="meter">
      <span><b>{Math.round(used)}</b> of {budget} review minutes given out today</span>
      <progress value={Math.min(used, budget)} max={budget || 1} />
    </div>
  )
}

function SignIn({ onDone }: { onDone: () => void }) {
  const [error, setError] = useState('')
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    signIn(String(new FormData(e.currentTarget).get('token'))).then(onDone, (e: Error) => setError(e.message))
  }
  return (
    <form className="sign-in" onSubmit={submit}>
      <h1>Review Budget</h1>
      <label>Access token<input name="token" type="password" required autoFocus /></label>
      <button className="primary">Sign in</button>
      {error && <p role="alert">{error}</p>}
    </form>
  )
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)

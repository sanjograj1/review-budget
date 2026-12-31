import { useCallback, useEffect, useState } from 'react'
import { call, money, percent, type Card, type Summary } from './api'
import { Facts, title } from './Facts'

export function Overview({ summary: s, onChecked }: { summary: Summary; onChecked: () => void }) {
  const [audits, setAudits] = useState<Card[]>([])
  const load = useCallback(() => call<Card[]>('/audits').then(setAudits, () => undefined), [])
  useEffect(() => { load() }, [load, s.audits_waiting])
  const check = async (id: string, bad: boolean) => { await call(`/audits/${id}`, 'POST', { bad }).catch(() => undefined); await load(); onChecked() }
  const a = s.attention
  return (
    <div className="overview">
      <section className="attention">
        <h1>Are reviews working?</h1>
        <p className="big">{a.shown ? `${a.caught} of ${a.shown}` : 'No'} planted requests {a.shown ? 'caught' : 'yet'}</p>
        <div className="range" role="img" aria-label={`Estimated catch rate ${percent(a.rate)}, likely between ${percent(a.low)} and ${percent(a.high)}. Minimum ${percent(a.minimum)}.`}>
          <i className="band" style={{ left: percent(a.low), width: percent(a.high - a.low) }} />
          <i className="point" style={{ left: percent(a.rate) }} />
          <i className="minimum" style={{ left: percent(a.minimum) }}><span>Minimum {percent(a.minimum)}</span></i>
        </div>
        <p>Reviewers catch an estimated <b>{percent(a.rate)}</b> of bad requests, likely {percent(a.low)} to {percent(a.high)}. The estimate starts at 80% and moves as planted requests are answered.</p>
      </section>
      <section>
        <h2>Today</h2>
        <dl className="numbers">
          <div><dt>Agent requests</dt><dd>{s.requests}</dd></div>
          <div><dt>Ran without review</dt><dd>{s.automatic}</dd></div>
          <div><dt>Stopped by reviewers</dt><dd>{s.stopped} <small>worth {money(s.stopped_harm)}</small></dd></div>
          <div><dt>Expected loss from unreviewed actions</dt><dd>{money(s.accepted_risk)}</dd></div>
        </dl>
      </section>
      <section>
        <h2>Spot checks</h2>
        <p>A random sample of actions that ran without review. {s.audits_checked} checked so far, {s.audits_bad} were wrong.</p>
        {audits.length === 0 && <p>No spot checks are waiting.</p>}
        {audits.map((c) => (
          <details key={c.id}><summary>{title(c)}</summary><Facts card={c} />
            <div className="actions"><button onClick={() => check(c.id, false)}>It was fine</button><button onClick={() => check(c.id, true)}>It was wrong</button></div>
          </details>))}
      </section>
    </div>
  )
}

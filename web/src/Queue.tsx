import { useCallback, useEffect, useState } from 'react'
import { call, money, type Card, type Outcome } from './api'
import { Facts, title } from './Facts'

export function Queue({ onDecided }: { onDecided: () => void }) {
  const [cards, setCards] = useState<Card[]>()
  const [chosen, setChosen] = useState<string>()
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<{ text: string; tone: string }>()
  const load = useCallback(() => call<Card[]>('/queue').then(setCards, () => undefined), [])
  useEffect(() => {
    load()
    const timer = setInterval(load, 5000)
    return () => clearInterval(timer)
  }, [load])

  if (!cards) return null
  const card = cards.find((c) => c.id === chosen) ?? cards[0]

  const decide = async (approve: boolean) => {
    setBusy(true)
    try {
      const o = await call<Outcome>(`/queue/${card.id}`, 'POST', { approve, note })
      setResult(o.was_test
        ? o.caught ? { text: `Good catch. That was a planted request: ${o.flaw}.`, tone: 'good' } : { text: `That was a planted request, and it got through: ${o.flaw}. Nothing was run.`, tone: 'bad' }
        : { text: approve ? 'Approved. The agent can run it once.' : 'Rejected. The agent cannot run it.', tone: '' })
    } catch (e) { setResult({ text: (e as Error).message, tone: 'bad' }) }
    setNote(''); setChosen(undefined); setBusy(false)
    await load(); onDecided()
  }

  return (
    <>
      {result && <p className={`notice ${result.tone}`} role="status">{result.text}</p>}
      {!card ? <div className="empty"><h1>Nothing needs you right now</h1><p>Low-risk actions keep running. New ones that matter show up here.</p></div> : (
        <div className="queue">
          <ol aria-label="Waiting for review">{cards.map((c) => (
            <li key={c.id}><button aria-pressed={c.id === card.id} onClick={() => { setChosen(c.id); setNote('') }}>
              <span>{title(c)}</span><small>{c.signals[0] ?? c.reason}</small>
            </button></li>))}
          </ol>
          <article>
            <h1>{title(card)}</h1>
            <p className="why">{card.reason}. If this is wrong, it costs about <b>{money(card.harm)}</b> that can't be recovered.</p>
            {card.signals.length > 0 && <ul className="signals">{card.signals.map((s) => <li key={s}>{s}</li>)}</ul>}
            <Facts card={card} />
            <label>Note (optional)<input value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} /></label>
            <div className="actions">
              <button className="primary" disabled={busy} onClick={() => decide(true)}>Approve</button>
              <button disabled={busy} onClick={() => decide(false)}>Reject</button>
              <small>Asked by {card.agent}</small>
            </div>
          </article>
        </div>)}
    </>
  )
}

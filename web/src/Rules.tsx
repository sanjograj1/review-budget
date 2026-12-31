import { useEffect, useState, type FormEvent } from 'react'
import { call, type Review, type Settings } from './api'

const FIELDS: { name: keyof Review; label: string; help: string; scale?: number }[] = [
  { name: 'minutes_per_day', label: 'Review minutes per day', help: 'How much time people really have.' },
  { name: 'max_unreviewed_loss', label: 'Always review above this expected loss ($)', help: 'Applies even when the minutes run out.' },
  { name: 'guard_max_unreviewed_loss', label: 'Tighter limit while reviews are slipping ($)', help: 'Used when too many planted requests get approved.' },
  { name: 'audit_rate', label: 'Spot checks (%)', help: 'Share of unreviewed actions checked afterwards.', scale: 100 },
]

export function Rules({ onSaved }: { onSaved: () => void }) {
  const [settings, setSettings] = useState<Settings>()
  const [message, setMessage] = useState('')
  useEffect(() => { call<Settings>('/settings').then(setSettings, (e: Error) => setMessage(e.message)) }, [])
  if (!settings) return <p>{message}</p>

  const save = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    try {
      await call('/settings', 'PATCH', Object.fromEntries(FIELDS.map((f) => [f.name, Number(form.get(f.name)) / (f.scale ?? 1)])))
      setMessage('Saved. New requests use these rules.'); onSaved()
    } catch (e) { setMessage((e as Error).message) }
  }
  return (
    <div className="rules">
      <form onSubmit={save}>
        <h1>Rules</h1>
        {FIELDS.map((f) => (
          <label key={f.name}>{f.label}
            <input name={f.name} type="number" min="0" step="any" required defaultValue={+(settings.review[f.name] * (f.scale ?? 1)).toFixed(2)} />
            <small>{f.help}</small>
          </label>))}
        <div className="actions"><button className="primary">Save rules</button><span role="status">{message}</span></div>
      </form>
      <section>
        <h2>What agents may ask for</h2>
        <div className="scroll"><table>
          <thead><tr><th>Action</th><th>Review time</th><th>Starting guess: wrong</th><th>Person required</th></tr></thead>
          <tbody>{settings.tools.map((t) => <tr key={t.name}><td>{t.label}</td><td>{t.minutes} min</td><td>{(t.prior_bad_rate * 100).toFixed(1)}%</td><td>{t.always_review ? 'Always' : 'When it matters'}</td></tr>)}</tbody>
        </table></div>
        <h2>Warning signs</h2>
        <ul className="weights">{settings.signals.map((s) => <li key={s.label}>{s.label}<b>{s.multiplier}× more likely to be wrong</b></li>)}</ul>
        <p>Actions and warning signs live in the policy file, so changes to them go through code review.</p>
      </section>
    </div>
  )
}

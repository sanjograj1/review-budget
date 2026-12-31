export type Fact = string | number | boolean | null
export interface Card {
  id: string; agent: string; tool: string; label: string; facts: Record<string, Fact>; signals: string[]
  reason: string; harm: number; expected_loss: number; minutes: number; created_at: string
}
export interface Summary {
  requests: number; automatic: number; accepted_risk: number; waiting: number; minutes_used: number; minutes_budget: number
  stopped: number; stopped_harm: number; audits_checked: number; audits_bad: number; audits_waiting: number; guard_on: boolean
  attention: { caught: number; shown: number; rate: number; low: number; high: number; minimum: number }
}
export interface Review { minutes_per_day: number; audit_rate: number; max_unreviewed_loss: number; guard_max_unreviewed_loss: number }
export interface Settings {
  review: Review; signals: { label: string; multiplier: number }[]
  tools: { name: string; label: string; minutes: number; prior_bad_rate: number; always_review: boolean }[]
}
export interface Outcome { was_test: boolean; caught: boolean | null; flaw: string | null; approved: boolean }

let token = sessionStorage.getItem('token') ?? ''

export async function call<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method, headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const data = await response.json()
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'That did not work. Check the values and try again.')
  return data
}

export async function signIn(given?: string): Promise<void> {
  token = given ?? (await fetch('/api/demo-session').then((r) => (r.ok ? r.json() : { token }))).token
  await call('/summary')
  sessionStorage.setItem('token', token)
}

export const money = (n: number) => n.toLocaleString('en-CA', { style: 'currency', currency: 'CAD', currencyDisplay: 'narrowSymbol', maximumFractionDigits: n < 100 ? 2 : 0 })
export const percent = (n: number) => `${Math.round(n * 100)}%`

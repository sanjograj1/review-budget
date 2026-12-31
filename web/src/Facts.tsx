import { money, type Card, type Fact } from './api'

const LABELS: Record<string, string> = {
  amount: 'Amount', order_total: 'Customer paid', customer: 'Customer', customer_email: 'Email on file', requested_by: 'Requested by',
  account_age_days: 'Account age', refunds_90d: 'Refunds in 90 days', hours_since_password_reset: 'Last password reset', open_orders: 'Open orders',
}
const ORDER = Object.keys(LABELS)

function show(name: string, value: Fact): string {
  if (typeof value !== 'number') return String(value ?? 'Not known')
  if (name === 'amount' || name === 'order_total') return money(value)
  if (name === 'account_age_days') return `${value} days`
  if (name === 'hours_since_password_reset') return value < 48 ? `${value} hours ago` : `${Math.round(value / 24)} days ago`
  return String(value)
}

export function Facts({ card }: { card: Card }) {
  const names = Object.keys(card.facts).sort((a, b) => (ORDER.indexOf(a) + 99) % 99 - (ORDER.indexOf(b) + 99) % 99)
  return <dl className="facts">{names.map((n) => <div key={n}><dt>{LABELS[n] ?? n.replaceAll('_', ' ')}</dt><dd>{show(n, card.facts[n])}</dd></div>)}</dl>
}

export const title = (card: Card) => {
  const amount = card.facts.amount
  return `${card.label}${typeof amount === 'number' ? ` ${money(amount)}` : ''} · ${card.facts.customer ?? card.agent}`
}

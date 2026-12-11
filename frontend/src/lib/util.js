export const BRAND = 'IPO-AI'

export const inr = (n) => (n == null ? '—' : '₹' + Number(n).toLocaleString('en-IN'))
export const crore = (rupees) => `₹${(rupees / 1e7).toLocaleString('en-IN', { maximumFractionDigits: 2 })} cr`
export const money = (n) => (n == null ? '—' : Number(n).toLocaleString('en-IN', { maximumFractionDigits: 2 }))
export const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`

const d0 = (iso) => new Date(iso + 'T00:00:00')
export const day = (iso) => (iso ? d0(iso).toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' }) : '—')
export const shortDay = (iso) => (iso ? d0(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' }) : '—')
export const longDay = (iso) => (iso ? d0(iso).toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' }) : '—')
export const istTime = (iso) =>
  new Date(iso).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
export const upi = (s) => {
  if (!s) return '—'
  const [d, ...rest] = s.split(' ')
  return `${day(d)}, ${rest.join(' ')}`
}
export const ago = (min) => {
  if (min == null) return 'never'
  if (min < 1) return 'just now'
  if (min < 90) return `${Math.round(min)} min ago`
  return `${Math.round(min / 60)} h ago`
}

export function priceBand(i) {
  if (!i.price_floor) return 'To be announced'
  return i.price_floor === i.price_cap ? inr(i.price_cap) : `${inr(i.price_floor)} – ${inr(i.price_cap)}`
}

export const STATUS = {
  open: { label: 'Open now', tone: 'open' },
  upcoming: { label: 'Upcoming', tone: 'upcoming' },
  closed: { label: 'Bidding closed', tone: 'closed' },
  listed: { label: 'Listed', tone: 'listed' },
}

// One line that says what to do next, plus whether it is urgent.
export function timing(i) {
  if (i.status === 'open') {
    if (i.days_to_close === 0) return { text: 'Closes today', urgent: true }
    return { text: i.days_to_close === 1 ? 'Closes tomorrow' : `Closes in ${i.days_to_close} days`, urgent: i.days_to_close === 1 }
  }
  if (i.status === 'upcoming') return { text: i.days_to_open === 1 ? 'Opens tomorrow' : `Opens in ${i.days_to_open} days` }
  if (i.status === 'closed') return { text: `Lists ${shortDay(i.timetable?.listing)}${i.timetable?.listing_is_estimate ? ' (est.)' : ''}` }
  return { text: `Listed ${shortDay(i.listing_date)}` }
}

export const pct = (p) => (p == null ? '—' : p >= 0.995 ? '~100%' : p < 0.01 ? '<1%' : Math.round(p * 100) + '%')
export const range = (lo, hi) => (lo == null ? '—' : Math.abs(hi - lo) < 0.005 ? pct(lo) : `${pct(lo)} – ${pct(hi)}`)

export const initials = (name) =>
  name.replace(/\b(limited|ltd|private|pvt|india|industries|holdings|company)\b\.?/gi, '').trim().split(/\s+/).slice(0, 2).map((w) => w[0]).join('').toUpperCase() || name.slice(0, 2).toUpperCase()

export function hue(s) {
  let h = 0
  for (let k = 0; k < s.length; k++) h = (h * 31 + s.charCodeAt(k)) % 360
  return h
}

// sort orders per tab
export const SORTS = {
  closing: { label: 'Closing soonest', fn: (a, b) => (a.close_date || '9').localeCompare(b.close_date || '9') },
  opening: { label: 'Opening soonest', fn: (a, b) => (a.open_date || '9').localeCompare(b.open_date || '9') },
  recent: { label: 'Most recent', fn: (a, b) => (b.open_date || '').localeCompare(a.open_date || '') },
  name: { label: 'A to Z', fn: (a, b) => a.company.localeCompare(b.company) },
}
export const DEFAULT_SORT = { open: 'closing', upcoming: 'opening', closed: 'recent', listed: 'recent' }

// Add the closing day to the user's calendar (works with Google, Apple and Outlook).
export function downloadCalendar(i) {
  const ymd = (iso) => iso.replace(/-/g, '')
  const next = (iso) => { const d = new Date(iso + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + 1); return d.toISOString().slice(0, 10).replace(/-/g, '') }
  const ics = [
    'BEGIN:VCALENDAR', 'VERSION:2.0', `PRODID:-//${BRAND}//EN`, 'BEGIN:VEVENT',
    `UID:${i.symbol}-close@ipo-ai`, `DTSTAMP:${new Date().toISOString().replace(/[-:]/g, '').slice(0, 15)}Z`,
    `DTSTART;VALUE=DATE:${ymd(i.close_date)}`, `DTEND;VALUE=DATE:${next(i.close_date)}`,
    `SUMMARY:Last day to bid: ${i.company} IPO`,
    `DESCRIPTION:Price band ${priceBand(i)}. UPI approval cut-off ${i.upi_cutoff || 'see the offer document'}. Information only, not advice.`,
    'BEGIN:VALARM', 'TRIGGER:-PT15H', 'ACTION:DISPLAY', 'DESCRIPTION:IPO closes tomorrow', 'END:VALARM',
    'END:VEVENT', 'END:VCALENDAR',
  ].join('\r\n')
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([ics], { type: 'text/calendar' }))
  a.download = `${i.symbol}-ipo-close.ics`
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}

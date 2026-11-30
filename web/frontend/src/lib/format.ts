// Small display helpers. Everything on the site goes through these, so numbers look the same everywhere.

/** 38.21 -> "38.2"; null -> "—" */
export function fmt(value: number | null | undefined, digits = 1): string {
  return value == null ? '—' : value.toFixed(digits)
}

/** r with an explicit sign: -0.4534 -> "−0.45" (real minus sign lines up in mono fonts) */
export function fmtR(value: number | null | undefined, digits = 2): string {
  if (value == null) return '—'
  const text = Math.abs(value).toFixed(digits)
  return value < 0 ? `−${text}` : `+${text}`
}

/** p-value: 8.36e-10 -> "8.4e−10", 0.0457 -> "0.046" */
export function fmtP(value: number | null | undefined): string {
  if (value == null) return '—'
  if (value < 0.001) {
    const [mantissa, exponent] = value.toExponential(1).split('e')
    return `${mantissa}e${exponent.replace('-', '−')}`
  }
  return value.toFixed(3)
}

/** 2855 -> "2,855" */
export function fmtInt(value: number | null | undefined): string {
  return value == null ? '—' : value.toLocaleString('en-US')
}

/**
 * A chart timestamp -> "YYYY-MM-DD".
 * ECharts parses "YYYY-MM-DD" strings as LOCAL midnight, so read the date back
 * with local getters (toISOString would shift it a day in some time zones).
 */
export function toDay(timestamp: number): string {
  const d = new Date(timestamp)
  const mm = String(d.getMonth() + 1).padStart(2, '0')
  const dd = String(d.getDate()).padStart(2, '0')
  return `${d.getFullYear()}-${mm}-${dd}`
}

/** "2020-03-16" -> "MON 16 MAR 2020" (terminal style) */
export function fmtDayLong(day: string): string {
  const [y, m, d] = day.split('-').map(Number)
  const date = new Date(y, m - 1, d)
  const weekday = date.toLocaleDateString('en-US', { weekday: 'short' }).toUpperCase()
  const month = date.toLocaleDateString('en-US', { month: 'short' }).toUpperCase()
  return `${weekday} ${String(d).padStart(2, '0')} ${month} ${y}`
}

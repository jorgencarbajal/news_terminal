// The terminal header: brand + latest core index (with change), latest VIX, data date.
import { Link } from 'react-router'
import { useMeta, useTimeline } from '../api'
import { fmt } from '../lib/format'

/** Last two non-null values of an array: [latest, previous]. */
function lastTwo(values: (number | null)[]): [number | null, number | null] {
  const found: number[] = []
  for (let i = values.length - 1; i >= 0 && found.length < 2; i--) {
    const v = values[i]
    if (v != null) found.push(v)
  }
  return [found[0] ?? null, found[1] ?? null]
}

export function TopBar() {
  const timeline = useTimeline()
  const meta = useMeta()

  // 5-session average (~1 week), not the raw daily value: the daily index jumps
  // 20+ points between sessions, so an arrow on it would mostly show noise.
  const [core, corePrev] = timeline.data ? lastTwo(timeline.data.core.smooth) : [null, null]
  const [vix] = timeline.data ? lastTwo(timeline.data.vix) : [null]
  const change = core != null && corePrev != null ? core - corePrev : null

  return (
    <header className="topbar">
      <Link to="/" className="brand" aria-label="Home">
        NEWS FEAR/GREED <span className="go-key">&lt;GO&gt;</span>
      </Link>
      <div className="tickers">
        <span>
          <span className="ticker-label">IDX CORE 5D</span>
          <span className="ticker-value">{fmt(core)}</span>{' '}
          {change != null && (
            <span className={change >= 0 ? 'up' : 'down'}>
              {change >= 0 ? '▲' : '▼'} {fmt(Math.abs(change))}
            </span>
          )}
        </span>
        <span>
          <span className="ticker-label">VIX</span>
          <span className="ticker-value">{fmt(vix, 2)}</span>
        </span>
        <span>
          <span className="ticker-label">DATA THRU</span>
          <span className="ticker-value">{meta.data?.data_through ?? '—'}</span>
        </span>
      </div>
    </header>
  )
}

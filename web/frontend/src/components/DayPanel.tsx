// The day readout under the timeline: gauge + numbers for the hovered or pinned session.
import type { Day } from '../api'
import { fmt, fmtDayLong, fmtInt } from '../lib/format'
import { mood } from '../lib/theme'
import { Gauge } from './Gauge'
import { Panel } from './Panel'
import { Loading } from './Status'

type Props = {
  day: Day | undefined
  pinned: boolean
  onUnpin: () => void
}

export function DayPanel({ day, pinned, onUnpin }: Props) {
  const core = day?.core.index_0_100 ?? null
  const m = mood(core)

  return (
    <Panel
      title="Day"
      sub={pinned ? 'pinned · click another date to move' : 'hover the chart · click to pin'}
      right={
        pinned && (
          <button type="button" className="btn" onClick={onUnpin}>
            Unpin
          </button>
        )
      }
    >
      {!day ? (
        <Loading />
      ) : (
        <>
          <div className="day-head">
            <span className="day-date">{fmtDayLong(day.session_date)}</span>
            <span className="muted">core index</span>
          </div>
          <Gauge value={core} />
          <div className="day-mood" style={{ color: m.color }}>
            <span style={{ fontSize: 28, color: 'var(--text)' }}>{fmt(core)}</span>
            <div>{m.label}</div>
          </div>
          <div className="stat-grid">
            <div>
              <div className="stat-label">Core index · z</div>
              <div className="stat-value cyan">
                {fmt(core)} · {fmt(day.core.z, 2)}
              </div>
            </div>
            <div>
              <div className="stat-label">All index · z</div>
              <div className="stat-value amber">
                {fmt(day.all.index_0_100)} · {fmt(day.all.z, 2)}
              </div>
            </div>
            <div>
              <div className="stat-label">Headlines (core / all)</div>
              <div className="stat-value">
                {fmtInt(day.core.n_articles)} / {fmtInt(day.all.n_articles)}
              </div>
            </div>
            <div>
              <div className="stat-label">VIX close</div>
              <div className="stat-value">{fmt(day.vix, 2)}</div>
            </div>
          </div>
        </>
      )}
    </Panel>
  )
}

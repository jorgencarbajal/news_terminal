// The 8 events as a terminal table. Hovering a row lights up its bubble on the
// timeline (via onHover); clicking or pressing Enter opens the event page.
import { useNavigate } from 'react-router'
import type { EventSummary } from '../api'
import { fmt, fmtR } from '../lib/format'

type Props = {
  events: EventSummary[]
  onHover: (index: number | null) => void
}

export function EventsList({ events, onHover }: Props) {
  const navigate = useNavigate()
  const open = (slug: string) => navigate(`/event/${slug}`)

  return (
    <div className="table-scroll">
      <table className="term-table">
        <thead>
          <tr>
            <th>Date</th>
            <th>Event</th>
            <th className="num">VIX pk</th>
            <th className="num">r(all)</th>
            <th className="num">r(core)</th>
          </tr>
        </thead>
        <tbody>
          {events.map((e, i) => (
            <tr
              key={e.slug}
              className="event-row"
              tabIndex={0}
              role="link"
              aria-label={`${e.name}, ${e.event_day}`}
              onMouseEnter={() => onHover(i)}
              onMouseLeave={() => onHover(null)}
              onFocus={() => onHover(i)}
              onBlur={() => onHover(null)}
              onClick={() => open(e.slug)}
              onKeyDown={(k) => k.key === 'Enter' && open(e.slug)}
            >
              <td className="muted">{e.event_day}</td>
              <td>
                <span className="event-dot" />
                <span className="event-name">{e.name}</span>
              </td>
              <td className="num">{fmt(e.vix_peak)}</td>
              <td className="num amber">{fmtR(e.r_all)}</td>
              <td className="num cyan">{fmtR(e.r_core)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

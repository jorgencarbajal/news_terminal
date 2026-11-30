// The color key shown above the index/VIX charts.
import { COLORS } from '../lib/theme'

type Props = {
  events?: boolean // show the yellow event bubble key
  note?: string // what the lines are (e.g. which average)
}

export function Legend({ events = false, note }: Props) {
  return (
    <div className="legend">
      <span className="legend-item">
        <span className="swatch-line" style={{ background: COLORS.amber }} /> ALL
      </span>
      <span className="legend-item">
        <span className="swatch-line" style={{ background: COLORS.cyan }} /> CORE
      </span>
      <span className="legend-item">
        <span className="swatch-line" style={{ background: COLORS.white }} /> VIX
      </span>
      {events && (
        <span className="legend-item">
          <span className="swatch-dot" style={{ background: COLORS.yellow, color: COLORS.yellow }} /> EVENT
        </span>
      )}
      {note && <span className="legend-item">{note}</span>}
    </div>
  )
}

// Event deep dive: index vs VIX for the event window (same as the class figure),
// a summary box with the stats, and the topic bubble chart.
import { useMemo } from 'react'
import { Link, useParams } from 'react-router'
import { useEvent, useEvents, type EventDetail } from '../api'
import { indexVixOption } from '../charts/indexVix'
import { topicBubbleOption } from '../charts/topicBubbles'
import { EChart } from '../components/EChart'
import { Legend } from '../components/Legend'
import { Panel } from '../components/Panel'
import { ErrorLine, Loading } from '../components/Status'
import { fmt, fmtDayLong, fmtInt, fmtP, fmtR } from '../lib/format'
import { TONE_LIMIT } from '../lib/theme'

function StatsTable({ stats }: { stats: EventDetail['stats'] }) {
  return (
    <table className="term-table">
      <thead>
        <tr>
          <th>Variant</th>
          <th className="num">r</th>
          <th className="num">p</th>
          <th className="num">n</th>
        </tr>
      </thead>
      <tbody>
        {(['all', 'core'] as const).map((v) => (
          <tr key={v}>
            <td className={v === 'all' ? 'amber' : 'cyan'}>{v.toUpperCase()}</td>
            <td className="num">{fmtR(stats[v].r)}</td>
            <td className="num">{fmtP(stats[v].p)}</td>
            <td className="num">{fmtInt(stats[v].n)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** The color + size key under the bubble chart. */
function ToneLegend() {
  return (
    <div className="tone-legend">
      <span className="legend-item">
        tone
        <span className="tone-bar" />
        <span className="muted">
          −{TONE_LIMIT} … 0 … +{TONE_LIMIT}
        </span>
      </span>
      <span className="legend-item">
        <span className="size-dot small" />
        <span className="size-dot big" /> bubble area = share of that week's core headlines
      </span>
    </div>
  )
}

export function EventPage() {
  const { slug = '' } = useParams()
  const detail = useEvent(slug)
  const events = useEvents()
  const narrow = typeof window !== 'undefined' && window.innerWidth < 640

  const vixOption = useMemo(
    () => detail.data && indexVixOption(detail.data.chart, { mode: 'event', eventDay: detail.data.event.event_day }),
    [detail.data],
  )
  const topicOption = useMemo(() => detail.data && topicBubbleOption(detail.data, narrow), [detail.data, narrow])

  if (detail.isPending) return <Loading />
  if (detail.isError) return <ErrorLine error={detail.error} />
  const { event, stats, prev_slug, next_slug } = detail.data
  const nameOf = (s: string | null) => events.data?.find((e) => e.slug === s)?.name ?? s

  return (
    <>
      <section className="panel event-title">
        <Link to="/" className="btn">
          ‹ Back
        </Link>
        <h1>{event.name}</h1>
        <span className="muted">
          event day <span className="yellow">{fmtDayLong(event.event_day)}</span>
        </span>
      </section>

      <div className="row-main-side">
        <Panel
          title="Index vs VIX"
          sub={`r(all) = ${fmtR(stats.all.r)}, r(core) = ${fmtR(stats.core.r)} (daily changes) · ${event.chart_start} → ${event.chart_end}`}
          right={<Legend note="bold = 5-session avg · faint = daily" />}
        >
          {vixOption && <EChart key={slug} option={vixOption} className="chart-event" />}
          <p className="hint">
            Dashed <span className="yellow">yellow line</span> = event day. Same chart as the class figure.
          </p>
        </Panel>

        <Panel title="Summary">
          <div className="prose">
            <p style={{ marginTop: 0 }}>{event.summary}</p>
          </div>
          <div style={{ marginTop: 14 }}>
            <StatsTable stats={stats} />
          </div>
          <div className="stat-grid">
            <div>
              <div className="stat-label">VIX peak</div>
              <div className="stat-value">
                {fmt(event.vix_peak, 2)} <span className="muted">{event.vix_peak_date}</span>
              </div>
            </div>
          </div>
          <p className="hint">
            r on daily changes within this window. Crisis windows are short and volatile, so r is larger than the
            full-sample −0.11.
          </p>
          <p className="hint">Summary drafted with AI.</p>
        </Panel>
      </div>

      <Panel
        title="What the news was about"
        sub={`the 5 topics that pulled the index down most in the week before the event · ${event.topic_start} → ${event.topic_end}`}
      >
        {topicOption && <EChart key={slug} option={topicOption} className="chart-topics" />}
        <ToneLegend />
        <p className="hint">
          Topics are fit on the whole window, so they use hindsight: this explains, it doesn't predict. Some topics are
          routine every week (executive appointments, economic data releases) and show up because they're large and
          slightly negative.
        </p>
      </Panel>

      <nav className="event-nav">
        {prev_slug ? <Link to={`/event/${prev_slug}`}>‹ {nameOf(prev_slug)}</Link> : <span />}
        <Link to="/">TIMELINE</Link>
        {next_slug ? <Link to={`/event/${next_slug}`}>{nameOf(next_slug)} ›</Link> : <span />}
      </nav>
    </>
  )
}

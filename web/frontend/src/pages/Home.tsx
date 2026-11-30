// Home: the 2015-2026 timeline with event bubbles, the event list, the day gauge, and the result.
import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { useDay, useEvents, useMeta, useTimeline } from '../api'
import { SERIES, eventsSeriesIndex, indexVixOption } from '../charts/indexVix'
import { DayPanel } from '../components/DayPanel'
import { EChart } from '../components/EChart'
import { EventsList } from '../components/EventsList'
import { Legend } from '../components/Legend'
import { Panel } from '../components/Panel'
import { ResultTable } from '../components/ResultTable'
import { ErrorLine, Loading } from '../components/Status'
import type { EChartsInstance } from '../lib/echarts'
import { toDay } from '../lib/format'

/** Index of the session closest to a chart timestamp (binary search over sorted timestamps). */
function nearestIndex(timestamps: number[], t: number): number {
  let lo = 0
  let hi = timestamps.length - 1
  while (lo < hi) {
    const mid = (lo + hi) >> 1
    if (timestamps[mid] < t) lo = mid + 1
    else hi = mid
  }
  if (lo > 0 && t - timestamps[lo - 1] < timestamps[lo] - t) return lo - 1
  return lo
}

export function Home() {
  const timeline = useTimeline()
  const events = useEvents()
  const meta = useMeta()
  const navigate = useNavigate()

  // which session the Day panel shows: pinned (clicked) > hovered > latest
  const [hoverDay, setHoverDay] = useState<string | null>(null)
  const [pinnedDay, setPinnedDay] = useState<string | null>(null)
  const latest = timeline.data?.dates.at(-1) ?? null
  const day = useDay(pinnedDay ?? hoverDay ?? latest)

  const option = useMemo(() => {
    if (!timeline.data || !events.data) return null
    return indexVixOption(timeline.data, {
      mode: 'timeline',
      markers: events.data,
      bands: events.data.map((e) => ({ start: e.chart_start, end: e.chart_end })),
    })
  }, [timeline.data, events.data])

  // Chart event handlers are attached once, so they read the latest data through refs.
  const chartRef = useRef<EChartsInstance | null>(null)
  const sessions = useMemo(() => {
    const dates = timeline.data?.dates ?? []
    // the same local-midnight timestamps ECharts uses for "YYYY-MM-DD" strings
    const stamps = dates.map((d) => {
      const [y, m, dd] = d.split('-').map(Number)
      return new Date(y, m - 1, dd).getTime()
    })
    return { dates, stamps }
  }, [timeline.data])
  const lookup = useRef(sessions)
  useEffect(() => {
    lookup.current = sessions
  }, [sessions])
  const nearestDay = (t: number) => {
    const { dates, stamps } = lookup.current
    return dates.length ? dates[nearestIndex(stamps, t)] : toDay(t)
  }

  const onInit = (chart: EChartsInstance) => {
    chartRef.current = chart

    // crosshair moved -> update the Day panel once the mouse settles for 120 ms.
    // The timer lives outside React state, so moving the mouse doesn't re-render the page.
    let hoverTimer: ReturnType<typeof setTimeout> | undefined
    chart.on('updateAxisPointer', (e: unknown) => {
      const value = (e as { axesInfo?: { value: unknown }[] }).axesInfo?.[0]?.value
      if (typeof value !== 'number') return
      clearTimeout(hoverTimer)
      hoverTimer = setTimeout(() => setHoverDay(nearestDay(value)), 120)
    })

    // click a bubble -> open that event
    chart.on('click', { seriesName: SERIES.events }, (p: unknown) => {
      const slug = (p as { data: { event: { slug: string } } }).data.event.slug
      navigate(`/event/${slug}`)
    })

    // click anywhere else inside the plot -> pin the Day panel to that session
    chart.getZr().on('click', (e) => {
      const point = [e.offsetX, e.offsetY]
      const inside = chart.containPixel({ gridIndex: 0 }, point) || chart.containPixel({ gridIndex: 1 }, point)
      if (!inside) return
      const t = chart.convertFromPixel({ xAxisIndex: 0 }, e.offsetX) as unknown as number
      setPinnedDay(nearestDay(t))
    })

    return () => clearTimeout(hoverTimer)
  }

  // hovering a row in the events list lights up its bubble and shows its card
  const onHoverEvent = (index: number | null) => {
    const chart = chartRef.current
    if (!chart || !option) return
    const seriesIndex = eventsSeriesIndex(option)
    chart.dispatchAction({ type: 'downplay', seriesIndex })
    if (index == null) {
      chart.dispatchAction({ type: 'hideTip' })
      return
    }
    chart.dispatchAction({ type: 'highlight', seriesIndex, dataIndex: index })
    chart.dispatchAction({ type: 'showTip', seriesIndex, dataIndex: index })
  }

  const range = meta.data ? `${meta.data.first_session.slice(0, 4)} → ${meta.data.data_through}` : ''

  return (
    <>
      <Panel
        title="Fear/greed index vs VIX"
        sub={`one point per market session · ${range}`}
        right={<Legend events note="lines = 21-session (~1 month) avg" />}
      >
        {timeline.isError || events.isError ? (
          <ErrorLine error={timeline.error ?? events.error} />
        ) : !option ? (
          <Loading />
        ) : (
          <EChart option={option} className="chart-timeline" onInit={onInit} />
        )}
        <p className="hint">
          Scroll or drag the slider to zoom · hover for values · click a <span className="yellow">yellow bubble</span>{' '}
          to open the event · 0 = fear, 50 = normal, 100 = greed
        </p>
      </Panel>

      <div className="row-2">
        <Panel title="Events" sub="my 3 presentation events + 5 of the largest VIX spikes">
          {events.isPending ? (
            <Loading />
          ) : events.isError ? (
            <ErrorLine error={events.error} />
          ) : (
            <EventsList events={events.data} onHover={onHoverEvent} />
          )}
          <p className="hint">
            Picked by spike size and news story, not by r. r = correlation of daily changes in the index and VIX inside
            each event's window (shaded on the chart).
          </p>
        </Panel>

        <DayPanel day={day.data} pinned={pinnedDay != null} onUnpin={() => setPinnedDay(null)} />
      </div>

      <div className="row-2">
        <Panel title="Result" sub="all 2015–2026 sessions">
          <ResultTable />
          <div className="prose">
            <p>
              Overall, news tone and VIX are only weakly linked. The link shows up mostly in sharp, news-driven
              sell-offs: inside the COVID, SVB, and December 2018 windows, r reaches −0.3 to −0.45. In calmer periods
              the two barely move together, and even some crises (GameStop, the 2025 tariffs) hardly line up.
            </p>
            <p>
              Headlines track market fear when fear is high, but most of VIX's day-to-day movement comes from other
              factors (positioning, interest rates, options flows) that the news tone doesn't capture.
            </p>
            <p className="muted">
              Dropping the 1% most extreme VIX days lowers r to about −0.08. The index also doesn't lead VIX: at lags
              of 1–5 sessions, r ≈ 0. (r = daily change in the index z-score vs. daily change in the VIX close.)
            </p>
          </div>
        </Panel>

        <Panel title="How the index is built">
          <div className="prose">
            <p>
              <span className="amber">2.3M</span> Benzinga headlines (Alpaca news API), each assigned to a market
              session: one NYSE close to the next.
            </p>
            <p>
              <span className="amber">FinBERT</span> scores every headline; article score = p(positive) − p(negative).
              A session's score is the average over its headlines.
            </p>
            <p>
              The index is that score as a <span className="amber">z-score</span> against the past 126 sessions (~6
              months), mapped to 0–100 with the normal CDF.
            </p>
            <p>
              <span className="amber">ALL</span> uses every headline. <span className="cyan">CORE</span> drops
              templates, trading halts, analyst ratings, and earnings headlines.
            </p>
            <p>
              Event topics: MiniLM embeddings clustered with <span className="amber">BERTopic</span> (UMAP + HDBSCAN).
            </p>
          </div>
        </Panel>
      </div>
    </>
  )
}

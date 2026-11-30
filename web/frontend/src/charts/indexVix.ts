// The stacked "index on top, VIX below" chart (same layout as figures/event_vix__v1.png).
// Used twice:
//   mode 'timeline'  home page, 2015-2026: 21-session (~1 month) average only, so
//                    11 years stay readable; no daily lines and no line glow
//                    (both are expensive to redraw for ~2,900 points per line).
//   mode 'event'     one event's ~3-month window: faint daily lines + bold
//                    5-session average, exactly like the class figures.
import type { EventSummary, Series } from '../api'
import type { ECOption } from '../lib/echarts'
import { fmt, fmtR, toDay } from '../lib/format'
import { COLORS, FONT, REDUCED_MOTION, TOOLTIP_STYLE, mood } from '../lib/theme'

export type IndexVixOptions = {
  mode: 'timeline' | 'event'
  markers?: EventSummary[] // timeline: one glowing bubble per event
  bands?: { start: string; end: string }[] // timeline: faint yellow bands over each event window
  eventDay?: string // event: dashed vertical line on the event day
}

export const SERIES = {
  allDaily: 'All (daily)',
  all: 'All',
  coreDaily: 'Core (daily)',
  core: 'Core',
  events: 'Events',
  vix: 'VIX',
} as const

/**
 * Time-axis label formats by tick level (shared with the topic chart). Month
 * boundaries get no label: the weekly ticks already read "Feb 5", and an extra
 * "Feb" right next to them just crowds the axis.
 */
export const DATE_LABELS = { year: '{yyyy}', month: '', day: '{MMM} {d}' }

type Pair = [string, number | null]
const pairs = (dates: string[], values: (number | null)[]): Pair[] => dates.map((d, i) => [d, values[i]])

const escapeHtml = (text: string) =>
  text.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]!)

// What ECharts hands the tooltip formatter (only the fields used here).
type TipParam = { seriesName: string; value: unknown; data: unknown; axisValue?: number; dataIndex: number }

type MarkerDatum = { value: [string, number]; event: EventSummary }

/** The event card shown when hovering a marker. */
function eventCard(e: EventSummary): string {
  return `
    <div style="white-space:normal;max-width:300px">
      <div style="color:${COLORS.yellow};font-weight:600;letter-spacing:.06em">${escapeHtml(e.name.toUpperCase())}</div>
      <div style="color:${COLORS.muted};margin-bottom:6px">${e.event_day}</div>
      <div style="margin-bottom:6px">${escapeHtml(e.hover)}</div>
      <div>VIX peak <b>${fmt(e.vix_peak)}</b> <span style="color:${COLORS.muted}">${e.vix_peak_date}</span></div>
      <div>r(all) <b style="color:${COLORS.amber}">${fmtR(e.r_all)}</b> &nbsp; r(core) <b style="color:${COLORS.cyan}">${fmtR(e.r_core)}</b></div>
      <div style="color:${COLORS.yellow};margin-top:6px">CLICK TO OPEN ›</div>
    </div>`
}

export function indexVixOption(s: Series, opts: IndexVixOptions): ECOption {
  const { mode, markers = [], bands = [], eventDay } = opts
  const timeline = mode === 'timeline'
  const avgKey = timeline ? 'smooth_long' : 'smooth'
  const avgLabel = timeline ? '1m' : '5d'

  /** The regular hover card: date, both variants (daily + average), VIX. Reads straight from `s`. */
  const dayCard = (params: TipParam[]): string => {
    const i = params[0]?.dataIndex ?? 0
    const ts = params[0]?.axisValue
    const day = typeof ts === 'number' ? toDay(ts) : s.dates[i]
    const m = mood(s.core.index[i])
    const row = (label: string, color: string, v: 'all' | 'core') =>
      `<div><span style="color:${color}">${label}</span> <b>${fmt(s[v].index[i])}</b>` +
      ` <span style="color:${COLORS.muted}">${avgLabel} ${fmt(s[v][avgKey][i])}</span></div>`
    return `
      <div style="color:${COLORS.muted};margin-bottom:4px">${day}
        <span style="color:${m.color};margin-left:8px">${m.label}</span></div>
      ${row('CORE', COLORS.cyan, 'core')}
      ${row('ALL&nbsp;', COLORS.amber, 'all')}
      <div><span style="color:${COLORS.white}">VIX&nbsp;</span> <b>${fmt(s.vix[i], 2)}</b></div>`
  }

  // y position of each event bubble: the core average on that day (so it sits
  // on the bold cyan line), falling back to that day's raw value.
  const position = new Map(s.dates.map((d, i) => [d, i]))
  const markerData: MarkerDatum[] = markers.map((e) => {
    const i = position.get(e.event_day)
    const y = (i != null ? s.core[avgKey][i] : null) ?? e.core_on_day ?? 50
    return { value: [e.event_day, y], event: e }
  })

  const markArea = bands.length
    ? {
        silent: true,
        itemStyle: { color: 'rgba(255, 214, 10, 0.06)' },
        data: bands.map((b) => [{ xAxis: b.start }, { xAxis: b.end }] as [{ xAxis: string }, { xAxis: string }]),
      }
    : undefined

  const eventLine = eventDay
    ? [{ xAxis: eventDay, lineStyle: { color: COLORS.yellow, type: 'dashed' as const, width: 1.5 }, label: { show: false } }]
    : []

  const axisCommon = {
    axisLine: { lineStyle: { color: COLORS.border } },
    axisTick: { show: false },
    axisLabel: { color: COLORS.muted, fontFamily: FONT, fontSize: 11 },
    splitLine: { lineStyle: { color: COLORS.grid } },
  }

  const faint = (color: string) => ({ color, width: 1, opacity: 0.22 })
  // the soft glow only on short event windows: shadowBlur on thousands of points is slow
  const bold = (color: string) => (timeline ? { color, width: 1.8 } : { color, width: 2.2, shadowColor: color, shadowBlur: 6 })

  const dailyLines = timeline
    ? []
    : [
        {
          name: SERIES.allDaily,
          type: 'line' as const,
          data: pairs(s.dates, s.all.index),
          showSymbol: false,
          lineStyle: faint(COLORS.amber),
          silent: true,
        },
        {
          name: SERIES.coreDaily,
          type: 'line' as const,
          data: pairs(s.dates, s.core.index),
          showSymbol: false,
          lineStyle: faint(COLORS.cyan),
          silent: true,
        },
      ]

  return {
    backgroundColor: 'transparent',
    animation: !REDUCED_MOTION,
    animationDuration: 600,
    textStyle: { fontFamily: FONT },
    grid: [
      { left: 44, right: 14, top: 14, height: '54%' },
      { left: 44, right: 14, top: '66%', bottom: timeline ? 66 : 28 },
    ],
    xAxis: [
      { type: 'time', gridIndex: 0, ...axisCommon, axisLabel: { show: false }, splitLine: { show: false } },
      {
        type: 'time',
        gridIndex: 1,
        ...axisCommon,
        // short windows: "Mar 16" instead of ECharts' mix of "16" and "Mar"; drop labels that collide
        axisLabel: { ...axisCommon.axisLabel, hideOverlap: true, formatter: DATE_LABELS },
        splitLine: { show: false },
      },
    ],
    yAxis: [
      {
        type: 'value',
        gridIndex: 0,
        min: 0,
        max: 100,
        interval: 25,
        name: 'INDEX',
        nameTextStyle: { color: COLORS.muted, fontFamily: FONT, fontSize: 10, align: 'left' },
        ...axisCommon,
      },
      {
        type: 'value',
        gridIndex: 1,
        scale: true,
        splitNumber: 3,
        name: 'VIX',
        nameTextStyle: { color: COLORS.muted, fontFamily: FONT, fontSize: 10, align: 'left' },
        ...axisCommon,
      },
    ],
    // one vertical crosshair across both panels
    axisPointer: { link: [{ xAxisIndex: 'all' }], lineStyle: { color: '#555', type: 'dashed' }, label: { show: false } },
    tooltip: {
      trigger: 'axis',
      ...TOOLTIP_STYLE,
      formatter: (raw: unknown) => {
        const params = raw as TipParam[]
        const marker = params.find((p) => p.seriesName === SERIES.events)
        return marker ? eventCard((marker.data as MarkerDatum).event) : dayCard(params)
      },
    },
    dataZoom: timeline
      ? [
          { type: 'inside', xAxisIndex: [0, 1], minValueSpan: 1000 * 60 * 60 * 24 * 30 },
          {
            type: 'slider',
            xAxisIndex: [0, 1],
            bottom: 12,
            height: 24,
            borderColor: COLORS.border,
            backgroundColor: COLORS.panel,
            fillerColor: 'rgba(251, 139, 30, 0.14)',
            dataBackground: {
              lineStyle: { color: COLORS.cyan, opacity: 0.4 },
              areaStyle: { color: COLORS.cyan, opacity: 0.06 },
            },
            selectedDataBackground: {
              lineStyle: { color: COLORS.cyan, opacity: 0.8 },
              areaStyle: { color: COLORS.cyan, opacity: 0.12 },
            },
            handleStyle: { color: COLORS.amber, borderColor: COLORS.amber },
            moveHandleStyle: { color: COLORS.amber, opacity: 0.5 },
            textStyle: { color: COLORS.muted, fontFamily: FONT, fontSize: 10 },
          },
        ]
      : undefined,
    series: [
      ...dailyLines,
      {
        name: SERIES.all,
        type: 'line',
        data: pairs(s.dates, s.all[avgKey]),
        showSymbol: false,
        lineStyle: bold(COLORS.amber),
        sampling: 'lttb',
      },
      {
        name: SERIES.core,
        type: 'line',
        data: pairs(s.dates, s.core[avgKey]),
        showSymbol: false,
        lineStyle: bold(COLORS.cyan),
        sampling: 'lttb',
        z: 3,
        markLine: {
          silent: true,
          symbol: 'none',
          label: { show: false },
          data: [{ yAxis: 50, lineStyle: { color: '#555', type: 'solid', width: 1 } }, ...eventLine],
        },
        markArea,
      },
      {
        name: SERIES.events,
        type: 'scatter',
        data: markerData,
        symbolSize: 15,
        z: 10,
        cursor: 'pointer',
        itemStyle: {
          color: COLORS.yellow,
          borderColor: '#000',
          borderWidth: 2,
          shadowColor: COLORS.yellow,
          shadowBlur: 14,
        },
        emphasis: { scale: 1.6, itemStyle: { shadowBlur: 24 } },
      },
      {
        name: SERIES.vix,
        type: 'line',
        xAxisIndex: 1,
        yAxisIndex: 1,
        data: pairs(s.dates, s.vix),
        showSymbol: false,
        connectNulls: true,
        lineStyle: { color: COLORS.white, width: 1.4, opacity: 0.9 },
        areaStyle: { color: 'rgba(232, 232, 232, 0.04)' },
        sampling: 'lttb',
        markLine: eventLine.length ? { silent: true, symbol: 'none', label: { show: false }, data: eventLine } : undefined,
        markArea,
      },
    ],
  }
}

/** Position of the events series in the option's series list (for highlight/showTip actions). */
export function eventsSeriesIndex(option: ECOption): number {
  const series = (Array.isArray(option.series) ? option.series : [option.series]) as { name?: string }[]
  return series.findIndex((x) => x?.name === SERIES.events)
}

// The topic bubble chart on the event page. Same data as figures/event_topics__v2.png
// (weekly share of the 5 topics that pulled the index down most), drawn as bubbles:
//   row      = one topic (rank 1 at the top), labeled by its keywords
//   x        = the week (bubble sits on the Friday that ends it)
//   size     = share of that week's core headlines (bubble AREA grows with share)
//   color    = the topic's tone that week (red = negative, grey = neutral, green = positive)
// Below it, sharing the x-axis: the core index, 5-session average.
import type { EventDetail, Topic, TopicWeek } from '../api'
import type { ECOption } from '../lib/echarts'
import { fmt, fmtInt } from '../lib/format'
import { COLORS, FONT, REDUCED_MOTION, TOOLTIP_STYLE, toneColor } from '../lib/theme'
import { DATE_LABELS } from './indexVix'

const DAY_MS = 24 * 60 * 60 * 1000
const MAX_BUBBLE = 40 // px diameter of the biggest bubble
const MIN_BUBBLE = 6

/** "YYYY-MM-DD" -> local-midnight timestamp (how ECharts reads date strings). */
const stamp = (day: string) => {
  const [y, m, d] = day.split('-').map(Number)
  return new Date(y, m - 1, d).getTime()
}

type BubbleDatum = {
  value: [string, string, number]
  week: TopicWeek
  topic: Topic
  symbolSize: number
  itemStyle: Record<string, unknown>
}

function toneWord(score: number | null): string {
  if (score == null) return '—'
  if (score <= -0.3) return 'negative'
  if (score < -0.1) return 'leaning negative'
  if (score <= 0.1) return 'neutral'
  if (score < 0.3) return 'leaning positive'
  return 'positive'
}

function bubbleCard(d: BubbleDatum): string {
  const { week, topic } = d
  return `
    <div style="white-space:normal;max-width:300px">
      <div style="color:${COLORS.yellow};font-weight:600">#${topic.top_rank} ${topic.keywords}</div>
      <div style="color:${COLORS.muted};margin-bottom:6px">week ending ${week.week_end}</div>
      <div>share <b>${fmt(week.share * 100, 2)}%</b> of core headlines</div>
      <div>headlines <b>${fmtInt(week.n)}</b></div>
      <div>tone <b style="color:${toneColor(week.mean_score)}">${fmt(week.mean_score, 2)}</b>
        <span style="color:${COLORS.muted}">${toneWord(week.mean_score)}</span></div>
    </div>`
}

export function topicBubbleOption(d: EventDetail, narrow: boolean): ECOption {
  const { event, topics, weeks, topic_index } = d
  const byId = new Map(topics.map((t) => [t.topic_id, t]))
  const maxShare = Math.max(...weeks.map((w) => w.share), 1e-9)

  const bubbles: BubbleDatum[] = weeks
    .filter((w) => w.n > 0) // no headlines that week -> no bubble
    .map((w) => {
      const topic = byId.get(w.topic_id)!
      const color = toneColor(w.mean_score)
      return {
        value: [w.week_end, topic.keywords, w.share],
        week: w,
        topic,
        // sqrt so the bubble's AREA (not its width) is proportional to the share
        symbolSize: MIN_BUBBLE + (MAX_BUBBLE - MIN_BUBBLE) * Math.sqrt(w.share / maxShare),
        itemStyle: { color, shadowColor: color, shadowBlur: 12, opacity: 0.92 },
      }
    })

  // x range: the topic window, widened to fit the last Friday and some padding
  const lastWeek = weeks.reduce((a, w) => (w.week_end > a ? w.week_end : a), event.topic_end)
  const xMin = stamp(event.topic_start) - 4 * DAY_MS
  const xMax = stamp(lastWeek) + 4 * DAY_MS

  const left = narrow ? 118 : 330 // room for the keyword labels (longest is ~48 characters)
  const eventLine = {
    silent: true,
    symbol: 'none' as const,
    label: { show: false },
    data: [{ xAxis: event.event_day, lineStyle: { color: COLORS.yellow, type: 'dashed' as const, width: 1.5 } }],
  }
  const axisCommon = {
    axisLine: { lineStyle: { color: COLORS.border } },
    axisTick: { show: false },
    axisLabel: { color: COLORS.muted, fontFamily: FONT, fontSize: 11 },
    splitLine: { lineStyle: { color: COLORS.grid } },
  }

  return {
    backgroundColor: 'transparent',
    animation: !REDUCED_MOTION,
    animationDuration: 700,
    animationEasing: 'elasticOut', // bubbles pop in
    textStyle: { fontFamily: FONT },
    grid: [
      { left, right: 16, top: 14, height: '60%' },
      { left, right: 16, top: '76%', bottom: 28 },
    ],
    xAxis: [
      { type: 'time', gridIndex: 0, min: xMin, max: xMax, ...axisCommon, axisLabel: { show: false }, splitLine: { show: false } },
      {
        type: 'time',
        gridIndex: 1,
        min: xMin,
        max: xMax,
        ...axisCommon,
        axisLabel: { ...axisCommon.axisLabel, hideOverlap: true, formatter: DATE_LABELS },
        splitLine: { show: false },
      },
    ],
    yAxis: [
      {
        type: 'category',
        gridIndex: 0,
        data: topics.map((t) => t.keywords), // already in rank order
        inverse: true, // rank 1 on top
        ...axisCommon,
        axisLabel: {
          color: COLORS.text,
          fontFamily: FONT,
          fontSize: narrow ? 10 : 11,
          width: left - 14,
          overflow: 'truncate',
        },
        splitLine: { show: true, lineStyle: { color: COLORS.grid } },
      },
      {
        type: 'value',
        gridIndex: 1,
        min: 0,
        max: 100,
        interval: 50,
        name: 'CORE 5D',
        nameTextStyle: { color: COLORS.muted, fontFamily: FONT, fontSize: 10, align: 'right' },
        ...axisCommon,
      },
    ],
    tooltip: {
      trigger: 'item',
      ...TOOLTIP_STYLE,
      formatter: (p: unknown) => bubbleCard((p as { data: BubbleDatum }).data),
    },
    series: [
      {
        name: 'Topics',
        type: 'scatter',
        xAxisIndex: 0,
        yAxisIndex: 0,
        data: bubbles,
        emphasis: { scale: 1.25, itemStyle: { shadowBlur: 22, opacity: 1 } },
        markLine: eventLine,
      },
      {
        name: 'Core index',
        type: 'line',
        xAxisIndex: 1,
        yAxisIndex: 1,
        data: topic_index.dates.map((day, i) => [day, topic_index.smooth[i]]),
        showSymbol: false,
        silent: true,
        lineStyle: { color: COLORS.cyan, width: 2.2, shadowColor: COLORS.cyan, shadowBlur: 6 },
        markLine: {
          ...eventLine,
          data: [{ yAxis: 50, lineStyle: { color: '#555', type: 'solid' as const, width: 1 } }, ...eventLine.data],
        },
      },
    ],
  }
}

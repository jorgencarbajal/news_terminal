// Types for every /api response, plus one React Query hook per endpoint.
// The shapes match web/markets_api/main.py.
import { keepPreviousData, useQuery } from '@tanstack/react-query'

export type Variant = 'all' | 'core'

/** One variant's values: daily, 5-session average (~1 week), 21-session average (~1 month). */
export type VariantSeries = {
  index: (number | null)[]
  smooth: (number | null)[]
  smooth_long: (number | null)[]
}

/** Columnar series: every array lines up with `dates` (one entry per session). */
export type Series = {
  dates: string[]
  all: VariantSeries
  core: VariantSeries
  vix: (number | null)[]
}

export type Meta = {
  data_through: string
  first_session: string
  latest_session: string
  index_version: string
  topics_version: string
  exported_at: string
}

export type DayStats = { index_0_100: number | null; z: number | null; n_articles: number }
export type Day = { session_date: string; vix: number | null; all: DayStats; core: DayStats }

export type EventSummary = {
  slug: string
  name: string
  event_day: string
  chart_start: string
  chart_end: string
  hover: string
  vix_peak: number
  vix_peak_date: string
  r_all: number
  r_core: number
  core_on_day: number | null
}

export type Stat = { r: number; p: number; n: number }

export type Topic = {
  topic_id: number
  top_rank: number
  keywords: string
  size: number
  mean_score: number
  pull: number
}

export type TopicWeek = {
  week_end: string
  topic_id: number
  top_rank: number
  n: number
  share: number
  mean_score: number | null
}

export type EventDetail = {
  event: EventSummary & {
    topic_start: string
    topic_end: string
    summary: string
    sort_order: number
  }
  prev_slug: string | null
  next_slug: string | null
  stats: Record<Variant, Stat>
  chart: Series
  topics: Topic[]
  weeks: TopicWeek[]
  topic_index: { dates: string[]; smooth: (number | null)[] }
}

export type Result = { variant: Variant; r: number; p: number; n: number }

/** GET a JSON endpoint; throws with the API's error message on 4xx/5xx. */
async function getJSON<T>(path: string): Promise<T> {
  const response = await fetch(path)
  if (!response.ok) {
    let detail = response.statusText
    try {
      detail = (await response.json()).detail ?? detail
    } catch {
      // not JSON: keep the status text
    }
    throw new Error(`${response.status} ${detail}`)
  }
  return response.json() as Promise<T>
}

// The data only changes when the seed is reloaded, so never refetch in the background.
const forever = { staleTime: Infinity, gcTime: Infinity }

export const useMeta = () => useQuery({ queryKey: ['meta'], queryFn: () => getJSON<Meta>('/api/meta'), ...forever })

export const useTimeline = () =>
  useQuery({ queryKey: ['timeline'], queryFn: () => getJSON<Series>('/api/timeline'), ...forever })

export const useEvents = () =>
  useQuery({ queryKey: ['events'], queryFn: () => getJSON<EventSummary[]>('/api/events'), ...forever })

export const useResults = () =>
  useQuery({ queryKey: ['results'], queryFn: () => getJSON<Result[]>('/api/results'), ...forever })

export const useEvent = (slug: string) =>
  useQuery({ queryKey: ['event', slug], queryFn: () => getJSON<EventDetail>(`/api/events/${slug}`), ...forever })

/** One session. keepPreviousData: show the last day while the next one loads (no flicker on hover). */
export const useDay = (day: string | null) =>
  useQuery({
    queryKey: ['day', day],
    queryFn: () => getJSON<Day>(`/api/day/${day}`),
    enabled: day != null,
    placeholderData: keepPreviousData,
    ...forever,
  })

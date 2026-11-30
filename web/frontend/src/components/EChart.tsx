// A thin React wrapper around one ECharts instance.
// - creates the chart once, disposes it on unmount
// - re-renders when `option` changes (so memoize the option with useMemo)
// - resizes with its container (ResizeObserver)
// - hands the instance to `onInit` so a page can listen to events or highlight things
import { useEffect, useRef } from 'react'
import { echarts, type ECOption, type EChartsInstance } from '../lib/echarts'

type Props = {
  option: ECOption
  className?: string
  onInit?: (chart: EChartsInstance) => void | (() => void) // may return a cleanup function
}

export function EChart({ option, className, onInit }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const chart = useRef<EChartsInstance | null>(null)
  const onInitRef = useRef(onInit) // read at mount time only
  const optionRef = useRef(option)

  useEffect(() => {
    const el = container.current!
    const instance = echarts.init(el, null, { renderer: 'canvas' })
    chart.current = instance
    instance.setOption(optionRef.current)
    const cleanup = onInitRef.current?.(instance)

    const observer = new ResizeObserver(() => instance.resize())
    observer.observe(el)
    return () => {
      observer.disconnect()
      cleanup?.()
      instance.dispose()
      chart.current = null
    }
  }, [])

  useEffect(() => {
    if (chart.current && option !== optionRef.current) {
      optionRef.current = option
      // notMerge: replace the whole option, so series removed from it actually disappear
      chart.current.setOption(option, { notMerge: true })
    }
  }, [option])

  return <div ref={container} className={`chart ${className ?? ''}`} />
}

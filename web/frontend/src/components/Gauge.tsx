// Semicircle fear/greed gauge, 0-100. Five color bands: extreme fear ... extreme greed.
import { useMemo } from 'react'
import type { ECOption } from '../lib/echarts'
import { COLORS, FONT, REDUCED_MOTION } from '../lib/theme'
import { EChart } from './EChart'

export function Gauge({ value }: { value: number | null }) {
  const option = useMemo<ECOption>(
    () => ({
      animation: !REDUCED_MOTION,
      animationDurationUpdate: 300,
      series: [
        {
          type: 'gauge',
          startAngle: 180,
          endAngle: 0,
          min: 0,
          max: 100,
          center: ['50%', '82%'],
          radius: '130%',
          splitNumber: 4,
          axisLine: {
            roundCap: true,
            lineStyle: {
              width: 12,
              color: [
                [0.2, COLORS.fear],
                [0.4, '#ff7a59'],
                [0.6, '#3a3a3a'],
                [0.8, '#7ee08f'],
                [1, COLORS.greed],
              ],
            },
          },
          pointer: {
            length: '58%',
            width: 5,
            itemStyle: { color: COLORS.yellow, shadowColor: COLORS.yellow, shadowBlur: 10 },
          },
          anchor: { show: true, size: 12, itemStyle: { color: COLORS.yellow, borderColor: '#000', borderWidth: 2 } },
          axisTick: { show: false },
          splitLine: { show: false },
          axisLabel: {
            distance: 20, // inside the arc (negative = outside, where the ends get clipped)
            color: COLORS.muted,
            fontFamily: FONT,
            fontSize: 10,
            formatter: (v: number) => (v === 0 ? 'FEAR' : v === 100 ? 'GREED' : v === 50 ? '50' : ''),
          },
          title: { show: false },
          detail: { show: false },
          data: [{ value: value ?? 50 }],
        },
      ],
    }),
    [value],
  )

  return <EChart option={option} className="chart-gauge" />
}

// ECharts, tree-shaken: register only the chart types and components the site uses.
// (Importing all of 'echarts' works too but ships ~3x more JavaScript.)
import * as echarts from 'echarts/core'
import { GaugeChart, LineChart, ScatterChart } from 'echarts/charts'
import type { GaugeSeriesOption, LineSeriesOption, ScatterSeriesOption } from 'echarts/charts'
import {
  AxisPointerComponent,
  DataZoomComponent,
  GridComponent,
  MarkAreaComponent,
  MarkLineComponent,
  TooltipComponent,
} from 'echarts/components'
import type {
  DataZoomComponentOption,
  GridComponentOption,
  MarkAreaComponentOption,
  MarkLineComponentOption,
  TooltipComponentOption,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

echarts.use([
  LineChart,
  ScatterChart,
  GaugeChart,
  GridComponent,
  TooltipComponent,
  DataZoomComponent,
  MarkLineComponent,
  MarkAreaComponent,
  AxisPointerComponent,
  CanvasRenderer,
])

// The option type, limited to what's registered above (TypeScript catches typos in chart options).
export type ECOption = echarts.ComposeOption<
  | LineSeriesOption
  | ScatterSeriesOption
  | GaugeSeriesOption
  | GridComponentOption
  | TooltipComponentOption
  | DataZoomComponentOption
  | MarkLineComponentOption
  | MarkAreaComponentOption
>

export type EChartsInstance = echarts.ECharts

export { echarts }

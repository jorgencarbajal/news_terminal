// Chart colors. Same values as the CSS variables in src/theme.css: change both together.
export const COLORS = {
  bg: '#000000',
  panel: '#0a0a0a',
  border: '#2a2a2a',
  grid: '#1c1c1c',
  text: '#e8e8e8',
  muted: '#8a8a8a',
  amber: '#fb8b1e', // `all`
  yellow: '#ffd60a', // events
  cyan: '#4fc3f7', // `core`
  white: '#e8e8e8', // VIX
  fear: '#ff3b30',
  greed: '#30d158',
} as const

export const FONT = "'IBM Plex Mono', ui-monospace, Consolas, monospace"

// Respect the OS "reduce motion" setting in charts too (CSS handles the rest).
export const REDUCED_MOTION =
  typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches

// Shared tooltip look: a small rounded terminal card.
export const TOOLTIP_STYLE = {
  backgroundColor: 'rgba(10, 10, 10, 0.96)',
  borderColor: COLORS.border,
  borderWidth: 1,
  padding: [8, 12],
  textStyle: { color: COLORS.text, fontFamily: FONT, fontSize: 12 },
  extraCssText: 'border-radius: 12px; box-shadow: 0 0 24px rgba(251, 139, 30, 0.18);',
}

/** Blend two #rrggbb colors: t = 0 -> a, t = 1 -> b. */
function mix(a: string, b: string, t: number): string {
  const channel = (hex: string, i: number) => parseInt(hex.slice(1 + 2 * i, 3 + 2 * i), 16)
  const out = [0, 1, 2].map((i) => Math.round(channel(a, i) + (channel(b, i) - channel(a, i)) * t))
  return `#${out.map((v) => v.toString(16).padStart(2, '0')).join('')}`
}

export const TONE_LIMIT = 0.6 // |tone| at or beyond this gets the full red/green
const TONE_NEUTRAL = '#6b6b6b'

/**
 * Headline tone (FinBERT p_pos - p_neg, -1..1) -> color on a diverging scale:
 * red (negative) <- grey (0) -> green (positive). Used for the topic bubbles.
 */
export function toneColor(score: number | null): string {
  if (score == null) return TONE_NEUTRAL
  const t = Math.max(-1, Math.min(1, score / TONE_LIMIT))
  return t < 0 ? mix(TONE_NEUTRAL, COLORS.fear, -t) : mix(TONE_NEUTRAL, COLORS.greed, t)
}

// Index value -> fear/greed label and color (for the gauge and tooltips).
export function mood(index: number | null | undefined): { label: string; color: string } {
  if (index == null) return { label: 'N/A', color: COLORS.muted }
  if (index < 20) return { label: 'EXTREME FEAR', color: COLORS.fear }
  if (index < 40) return { label: 'FEAR', color: '#ff7a59' }
  if (index < 60) return { label: 'NEUTRAL', color: COLORS.muted }
  if (index < 80) return { label: 'GREED', color: '#7ee08f' }
  return { label: 'EXTREME GREED', color: COLORS.greed }
}

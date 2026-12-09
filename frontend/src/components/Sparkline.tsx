import { useId } from 'react'

interface Props {
  values: number[]
  color?: string
  height?: number
}

export function Sparkline({ values, color = '#00F0FF', height = 28 }: Props) {
  const gradId = useId()
  const pts = values.length > 1 ? values : [0, 0]
  const max = Math.max(100, ...pts)
  const w = 120
  const h = height

  const coords = pts.map((v, i) => {
    const x = (i / (pts.length - 1)) * w
    const y = h - Math.max(2, (v / max) * (h - 4))
    return `${x.toFixed(1)},${y.toFixed(1)}`
  })

  const pathD = `M ${coords.join(' L ')}`
  const areaD = `${pathD} L ${w},${h} L 0,${h} Z`

  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="w-full overflow-visible" style={{ height }}>
      <defs>
        <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={color} stopOpacity="0.35" />
          <stop offset="100%" stopColor={color} stopOpacity="0.0" />
        </linearGradient>
      </defs>
      <path d={areaD} fill={`url(#${gradId})`} />
      <path d={pathD} fill="none" stroke={color} strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

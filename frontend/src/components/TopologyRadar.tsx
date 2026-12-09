import { useEffect, useRef } from 'react'
import type { Device } from '../types'

interface Props {
  devices: Device[]
  gatewayIp: string | null
  selectedMac: string | null
  onSelectDevice: (device: Device) => void
}

function getNodeColor(d: Device): string {
  if (!d.is_online) return '#475569'
  if (d.is_blocked) return '#FF2A5F'
  if (d.download_limit_kbps > 0 || d.upload_limit_kbps > 0 || d.qos_tier === 'quarantine' || d.qos_tier === 'low') {
    return '#F59E0B'
  }
  if (d.qos_tier === 'high') return '#10B981'
  return '#00F0FF'
}

export function TopologyRadar({ devices, gatewayIp, selectedMac, onSelectDevice }: Props) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const nodePositionsRef = useRef<{ x: number; y: number; r: number; device: Device }[]>([])

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    let animId = 0
    let angle = 0

    const render = () => {
      const dpr = window.devicePixelRatio || 1
      const rect = canvas.getBoundingClientRect()
      if (canvas.width !== Math.floor(rect.width * dpr) || canvas.height !== Math.floor(rect.height * dpr)) {
        canvas.width = Math.floor(rect.width * dpr)
        canvas.height = Math.floor(rect.height * dpr)
      }
      ctx.save()
      ctx.scale(dpr, dpr)

      const w = rect.width
      const h = rect.height
      const cx = w / 2
      const cy = h / 2
      const maxR = Math.min(w, h) * 0.42

      ctx.clearRect(0, 0, w, h)

      // Concentric radar rings
      ;[0.33, 0.66, 1.0].forEach((frac, idx) => {
        ctx.beginPath()
        ctx.arc(cx, cy, maxR * frac, 0, Math.PI * 2)
        ctx.strokeStyle = idx === 2 ? 'rgba(0, 240, 255, 0.18)' : 'rgba(0, 240, 255, 0.08)'
        ctx.lineWidth = 1
        ctx.setLineDash(idx === 1 ? [4, 6] : [])
        ctx.stroke()
      })
      ctx.setLineDash([])

      // Crosshairs
      ctx.beginPath()
      ctx.moveTo(cx - maxR, cy)
      ctx.lineTo(cx + maxR, cy)
      ctx.moveTo(cx, cy - maxR)
      ctx.lineTo(cx, cy + maxR)
      ctx.strokeStyle = 'rgba(0, 240, 255, 0.06)'
      ctx.stroke()

      // Radar sweep cone
      angle = (angle + 0.015) % (Math.PI * 2)
      const grad = ctx.createConicGradient(angle, cx, cy)
      grad.addColorStop(0, 'rgba(0, 240, 255, 0.22)')
      grad.addColorStop(0.14, 'rgba(0, 240, 255, 0.0)')
      grad.addColorStop(1, 'rgba(0, 240, 255, 0.0)')
      ctx.beginPath()
      ctx.moveTo(cx, cy)
      ctx.arc(cx, cy, maxR, angle, angle + 0.85)
      ctx.closePath()
      ctx.fillStyle = grad
      ctx.fill()

      // Separate gateway from other nodes
      const nodes = devices.filter((d) => d.ip !== gatewayIp)
      const count = Math.max(nodes.length, 1)
      const positions: { x: number; y: number; r: number; device: Device }[] = []

      nodes.forEach((dev, i) => {
        const theta = (i / count) * Math.PI * 2 - Math.PI / 2
        const ringScale = dev.is_online ? (i % 2 === 0 ? 0.62 : 0.9) : 0.98
        const nx = cx + Math.cos(theta) * maxR * ringScale
        const ny = cy + Math.sin(theta) * maxR * ringScale
        const color = getNodeColor(dev)

        // Link line
        ctx.beginPath()
        ctx.moveTo(cx, cy)
        ctx.lineTo(nx, ny)
        ctx.strokeStyle = dev.is_blocked
          ? 'rgba(255, 42, 95, 0.22)'
          : dev.is_online
          ? 'rgba(0, 240, 255, 0.16)'
          : 'rgba(71, 85, 105, 0.12)'
        ctx.lineWidth = dev.mac === selectedMac ? 2 : 1
        ctx.stroke()

        // Animated packet dot for online unblocked devices
        if (dev.is_online && !dev.is_blocked) {
          const speed = (dev.rx_bps || 0) + (dev.tx_bps || 0) > 10000 ? 2.4 : 1.0
          const t = ((performance.now() * 0.00045 * speed + i * 0.27) % 1)
          const px = cx + (nx - cx) * t
          const py = cy + (ny - cy) * t
          ctx.beginPath()
          ctx.arc(px, py, 2.2, 0, Math.PI * 2)
          ctx.fillStyle = color
          ctx.fill()
        }

        // Node glow & circle
        const isSelected = dev.mac === selectedMac
        const nodeR = isSelected ? 9 : 6.5
        if (dev.is_online) {
          ctx.beginPath()
          ctx.arc(nx, ny, nodeR + 5, 0, Math.PI * 2)
          ctx.fillStyle = `${color}26`
          ctx.fill()
        }

        ctx.beginPath()
        ctx.arc(nx, ny, nodeR, 0, Math.PI * 2)
        ctx.fillStyle = '#070B16'
        ctx.fill()
        ctx.lineWidth = isSelected ? 2.5 : 1.8
        ctx.strokeStyle = color
        ctx.stroke()

        // Label
        const label = dev.nickname || dev.hostname || dev.ip.split('.').slice(-1)[0]
        ctx.font = '500 10px "JetBrains Mono", monospace'
        ctx.fillStyle = dev.is_online ? '#E2E8F0' : '#64748B'
        ctx.textAlign = 'center'
        ctx.fillText(label.slice(0, 14), nx, ny + nodeR + 13)

        positions.push({ x: nx, y: ny, r: nodeR + 10, device: dev })
      })

      nodePositionsRef.current = positions

      // Center Gateway Node
      ctx.beginPath()
      ctx.arc(cx, cy, 18, 0, Math.PI * 2)
      ctx.fillStyle = 'rgba(0, 240, 255, 0.14)'
      ctx.fill()
      ctx.beginPath()
      ctx.arc(cx, cy, 11, 0, Math.PI * 2)
      ctx.fillStyle = '#05080F'
      ctx.fill()
      ctx.lineWidth = 2.2
      ctx.strokeStyle = '#00F0FF'
      ctx.stroke()

      ctx.font = '700 9px "Orbitron", sans-serif'
      ctx.fillStyle = '#00F0FF'
      ctx.textAlign = 'center'
      ctx.fillText('GW', cx, cy + 3)

      ctx.restore()
      animId = requestAnimationFrame(render)
    }

    animId = requestAnimationFrame(render)
    return () => cancelAnimationFrame(animId)
  }, [devices, gatewayIp, selectedMac])

  const handleClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current
    if (!canvas) return
    const rect = canvas.getBoundingClientRect()
    const x = e.clientX - rect.left
    const y = e.clientY - rect.top
    for (const pos of nodePositionsRef.current) {
      const dist = Math.hypot(x - pos.x, y - pos.y)
      if (dist <= pos.r) {
        onSelectDevice(pos.device)
        return
      }
    }
  }

  return (
    <div className="relative w-full h-[310px] sm:h-[360px]">
      <canvas
        ref={canvasRef}
        onClick={handleClick}
        className="w-full h-full cursor-pointer"
      />
      <div className="absolute bottom-2 left-3 flex flex-wrap gap-3 text-[10px] font-mono-tech text-slate-400 pointer-events-none">
        <span className="flex items-center gap-1"><i className="w-2 h-2 rounded-full bg-[#00F0FF]" /> ACTIVE</span>
        <span className="flex items-center gap-1"><i className="w-2 h-2 rounded-full bg-[#10B981]" /> HIGH QoS</span>
        <span className="flex items-center gap-1"><i className="w-2 h-2 rounded-full bg-[#F59E0B]" /> LIMITED</span>
        <span className="flex items-center gap-1"><i className="w-2 h-2 rounded-full bg-[#FF2A5F]" /> BLOCKED</span>
      </div>
    </div>
  )
}

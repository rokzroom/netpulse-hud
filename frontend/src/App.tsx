import { useEffect, useMemo, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import {
  Activity,
  Ban,
  Check,
  Copy,
  Cpu,
  Gamepad2,
  Laptop,
  LogOut,
  PauseOctagon,
  Radar,
  RefreshCw,
  Router,
  Search,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Smartphone,
  Terminal,
  Tv,
  Wifi,
  Zap,
} from 'lucide-react'
import { api, formatBps } from './api'
import { DeviceControlDrawer } from './components/DeviceControlDrawer'
import { PinLockScreen } from './components/PinLockScreen'
import { SettingsModal } from './components/SettingsModal'
import { Sparkline } from './components/Sparkline'
import { TopologyRadar } from './components/TopologyRadar'
import type { AuditLog, Device, NetInfo, TelemetryPayload } from './types'

function DeviceIcon({ type }: { type: string }) {
  switch (type) {
    case 'smartphone':
    case 'tablet':
      return <Smartphone className="w-4 h-4" />
    case 'laptop':
      return <Laptop className="w-4 h-4" />
    case 'tv':
      return <Tv className="w-4 h-4" />
    case 'console':
      return <Gamepad2 className="w-4 h-4" />
    case 'router':
      return <Router className="w-4 h-4" />
    case 'iot':
      return <Cpu className="w-4 h-4" />
    default:
      return <Wifi className="w-4 h-4" />
  }
}

export function App() {
  const [authed, setAuthed] = useState<boolean | null>(null)
  const [token, setToken] = useState<string>('')
  const [lanUrl, setLanUrl] = useState<string>('')
  const [netInfo, setNetInfo] = useState<NetInfo | null>(null)
  const [devices, setDevices] = useState<Device[]>([])
  const [logs, setLogs] = useState<AuditLog[]>([])
  const [totalRx, setTotalRx] = useState(0)
  const [totalTx, setTotalTx] = useState(0)
  const [historyMap, setHistoryMap] = useState<Record<string, number[]>>({})
  const [selectedMac, setSelectedMac] = useState<string | null>(null)
  const [showSettings, setShowSettings] = useState(false)
  const [scanning, setScanning] = useState(false)
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState<'all' | 'online' | 'blocked' | 'limited' | 'guest'>('all')
  const [mobileTab, setMobileTab] = useState<'radar' | 'devices' | 'logs'>('devices')
  const [copiedIp, setCopiedIp] = useState(false)
  const wsRef = useRef<WebSocket | null>(null)

  useEffect(() => {
    api.health().then((h) => {
      setLanUrl(h.url)
      setNetInfo(h.net_info)
    }).catch(() => {})

    api.authStatus()
      .then(() => setAuthed(true))
      .catch(() => setAuthed(false))
  }, [])

  useEffect(() => {
    if (!authed) return
    api.getDevices().then((r) => {
      setDevices(r.devices)
      setNetInfo(r.net_info)
    }).catch(() => {})
    api.getLogs().then((r) => setLogs(r.logs)).catch(() => {})

    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const wsUrl = `${proto}//${window.location.host}/ws/telemetry${token ? `?token=${encodeURIComponent(token)}` : ''}`
    const ws = new WebSocket(wsUrl)
    wsRef.current = ws

    ws.onmessage = (ev) => {
      try {
        const data: TelemetryPayload = JSON.parse(ev.data)
        if (data.type === 'telemetry') {
          setDevices(data.devices)
          setNetInfo(data.net_info)
          setTotalRx(data.total_rx_bps)
          setTotalTx(data.total_tx_bps)
          setLogs(data.logs)
          setHistoryMap((prev) => {
            const next: Record<string, number[]> = { ...prev }
            for (const d of data.devices) {
              const arr = next[d.mac] ? [...next[d.mac]] : []
              arr.push((d.rx_bps || 0) + (d.tx_bps || 0))
              if (arr.length > 24) arr.shift()
              next[d.mac] = arr
            }
            return next
          })
        }
      } catch {
        // ignore
      }
    }
    return () => {
      ws.close()
    }
  }, [authed, token])

  const selectedDevice = useMemo(
    () => devices.find((d) => d.mac === selectedMac) || null,
    [devices, selectedMac]
  )

  const filteredDevices = useMemo(() => {
    return devices.filter((d) => {
      if (filter === 'online' && !d.is_online) return false
      if (filter === 'blocked' && !d.is_blocked) return false
      if (
        filter === 'limited' &&
        !(d.download_limit_kbps > 0 || d.upload_limit_kbps > 0 || d.qos_tier === 'quarantine')
      ) {
        return false
      }
      if (filter === 'guest' && d.trust_status !== 'guest') return false
      if (search.trim()) {
        const q = search.toLowerCase()
        return (
          d.ip.toLowerCase().includes(q) ||
          d.mac.toLowerCase().includes(q) ||
          (d.hostname || '').toLowerCase().includes(q) ||
          (d.nickname || '').toLowerCase().includes(q) ||
          (d.vendor || '').toLowerCase().includes(q)
        )
      }
      return true
    })
  }, [devices, filter, search])

  const handleDeepScan = async () => {
    setScanning(true)
    try {
      const res = await api.scan()
      setDevices(res.devices)
    } finally {
      setScanning(false)
    }
  }

  const handleQuickBlock = async (e: React.MouseEvent, dev: Device) => {
    e.stopPropagation()
    const res = await api.controlDevice(dev.mac, {
      is_blocked: !dev.is_blocked,
      download_limit_kbps: dev.download_limit_kbps,
      upload_limit_kbps: dev.upload_limit_kbps,
      qos_tier: dev.qos_tier,
      blocked_domains: dev.blocked_domains,
      blocked_categories: dev.blocked_categories,
      blocked_ports: dev.blocked_ports,
      schedule: dev.schedule || {},
    })
    setDevices((prev) => prev.map((d) => (d.mac === dev.mac ? res.device : d)))
  }

  const copyLanUrl = () => {
    navigator.clipboard?.writeText(lanUrl)
    setCopiedIp(true)
    setTimeout(() => setCopiedIp(false), 1800)
  }

  if (authed === null) {
    return (
      <div className="min-h-dvh flex items-center justify-center font-mono-tech text-cyan-400 text-sm">
        INITIALIZING NETPULSE TELEMETRY...
      </div>
    )
  }

  if (!authed) {
    return (
      <PinLockScreen
        lanUrl={lanUrl}
        onUnlocked={(tok) => {
          setToken(tok)
          setAuthed(true)
        }}
      />
    )
  }

  const onlineCount = devices.filter((d) => d.is_online).length
  const blockedCount = devices.filter((d) => d.is_blocked).length

  return (
    <div className="min-h-dvh flex flex-col pb-20 lg:pb-6">
      {/* Top Tactical Bar */}
      <header className="sticky top-0 z-30 border-b border-cyan-500/20 bg-[#05080F]/85 backdrop-blur-xl">
        <div className="max-w-[1440px] mx-auto px-3 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-cyan-500/10 border border-cyan-400/40 flex items-center justify-center relative">
              <Radar className="w-5 h-5 text-cyan-400" />
              <span className="absolute -top-0.5 -right-0.5 w-2.5 h-2.5 rounded-full bg-emerald-400 shadow-[0_0_8px_#10B981]" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="font-display text-sm sm:text-base font-bold tracking-wider text-white">
                  NETPULSE <span className="text-cyan-400">HUD</span>
                </h1>
                <span
                  className={`hidden sm:inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-mono-tech border ${
                    netInfo?.is_root
                      ? 'bg-emerald-500/15 border-emerald-400/40 text-emerald-300'
                      : 'bg-amber-500/15 border-amber-400/40 text-amber-300'
                  }`}
                >
                  {netInfo?.is_root ? <ShieldCheck className="w-3 h-3" /> : <ShieldAlert className="w-3 h-3" />}
                  {netInfo?.is_root ? 'ACTIVE ENFORCEMENT' : 'MONITOR MODE'}
                </span>
              </div>
              <button
                onClick={copyLanUrl}
                className="flex items-center gap-1.5 text-[11px] font-mono-tech text-slate-400 hover:text-cyan-300 cursor-pointer"
              >
                <span>{lanUrl || `${netInfo?.lan_ip}:8440`}</span>
                {copiedIp ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
              </button>
            </div>
          </div>

          {/* Live Global Gauges & Actions */}
          <div className="flex items-center gap-2 sm:gap-3">
            <div className="hidden md:flex items-center gap-4 px-3.5 py-1.5 rounded-xl bg-slate-900/70 border border-slate-800 text-xs font-mono-tech">
              <span className="text-slate-400">
                NODES <strong className="text-cyan-300">{onlineCount}</strong>/{devices.length}
              </span>
              <span className="text-slate-400">
                ↓ <strong className="text-cyan-300">{formatBps(totalRx)}</strong>
              </span>
              <span className="text-slate-400">
                ↑ <strong className="text-emerald-300">{formatBps(totalTx)}</strong>
              </span>
              {blockedCount > 0 && (
                <span className="text-rose-400">
                  BLOCKED <strong>{blockedCount}</strong>
                </span>
              )}
            </div>

            <button
              onClick={handleDeepScan}
              disabled={scanning}
              className="px-3 py-2 rounded-xl bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-400/40 text-cyan-200 text-xs font-mono-tech flex items-center gap-1.5 transition-all cursor-pointer disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${scanning ? 'animate-spin' : ''}`} />
              <span className="hidden sm:inline">{scanning ? 'SCANNING' : 'DEEP SCAN'}</span>
            </button>

            <button
              onClick={() => api.bulkControl('pause_all')}
              title="Pause all non-gateway devices"
              className="px-3 py-2 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/40 text-rose-300 text-xs font-mono-tech flex items-center gap-1.5 cursor-pointer"
            >
              <PauseOctagon className="w-3.5 h-3.5" />
              <span className="hidden xl:inline">PAUSE ALL</span>
            </button>

            <button
              onClick={() => api.bulkControl('unblock_all')}
              title="Restore all devices"
              className="hidden sm:flex px-3 py-2 rounded-xl bg-emerald-500/10 hover:bg-emerald-500/20 border border-emerald-500/30 text-emerald-300 text-xs font-mono-tech items-center gap-1.5 cursor-pointer"
            >
              <Zap className="w-3.5 h-3.5" />
              <span className="hidden xl:inline">RESTORE</span>
            </button>

            <button
              onClick={() => setShowSettings(true)}
              className="p-2 rounded-xl bg-slate-900/80 hover:bg-slate-800 border border-slate-800 text-slate-300 hover:text-cyan-300 cursor-pointer"
              aria-label="Settings"
            >
              <Settings className="w-4 h-4" />
            </button>

            <button
              onClick={() => api.logout().then(() => setAuthed(false))}
              className="p-2 rounded-xl bg-slate-900/80 hover:bg-rose-500/20 border border-slate-800 text-slate-400 hover:text-rose-300 cursor-pointer"
              aria-label="Lock"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </header>

      {/* Main Command Grid */}
      <main className="max-w-[1440px] w-full mx-auto px-3 sm:px-6 pt-5 grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Left Column: Radar + Audit Terminal */}
        <div
          className={`lg:col-span-5 space-y-5 ${
            mobileTab === 'devices' ? 'hidden lg:block' : 'block'
          }`}
        >
          <div className={`hud-panel rounded-2xl p-4 ${mobileTab === 'logs' ? 'hidden lg:block' : 'block'}`}>
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-2">
                <Activity className="w-4 h-4 text-cyan-400" />
                <h2 className="font-display text-xs font-bold tracking-wider text-slate-200">
                  TOPOLOGY RADAR — {netInfo?.interface?.toUpperCase() || 'WLAN'}
                </h2>
              </div>
              <span className="text-[10px] font-mono-tech text-cyan-400">
                GW {netInfo?.gateway || 'AUTO'}
              </span>
            </div>
            <TopologyRadar
              devices={devices}
              gatewayIp={netInfo?.gateway || null}
              selectedMac={selectedMac}
              onSelectDevice={(d) => setSelectedMac(d.mac)}
            />
          </div>

          {/* Live Audit Terminal */}
          <div className={`hud-panel rounded-2xl p-4 ${mobileTab === 'radar' ? 'hidden lg:block' : 'block'}`}>
            <div className="flex items-center gap-2 mb-3">
              <Terminal className="w-4 h-4 text-emerald-400" />
              <h2 className="font-display text-xs font-bold tracking-wider text-slate-200">
                TELEMETRY & CONTROL LOG
              </h2>
            </div>
            <div className="h-56 overflow-y-auto space-y-1.5 font-mono-tech text-[11px] pr-1">
              {logs.map((log) => (
                <div
                  key={log.id}
                  className="flex items-start gap-2 py-1 border-b border-slate-800/50 text-slate-300"
                >
                  <span className="text-slate-500 shrink-0">
                    {new Date(log.ts * 1000).toLocaleTimeString([], { hour12: false })}
                  </span>
                  <span
                    className={`uppercase shrink-0 ${
                      log.level === 'warn' ? 'text-rose-400' : 'text-cyan-400'
                    }`}
                  >
                    [{log.category}]
                  </span>
                  <span className="break-all">{log.message}</span>
                </div>
              ))}
              {logs.length === 0 && (
                <p className="text-slate-500">Awaiting network events...</p>
              )}
            </div>
          </div>
        </div>

        {/* Right Column: Device Matrix */}
        <div
          className={`lg:col-span-7 space-y-4 ${
            mobileTab !== 'devices' ? 'hidden lg:block' : 'block'
          }`}
        >
          {/* Search & Filters */}
          <div className="hud-panel rounded-2xl p-3 sm:p-4 flex flex-col sm:flex-row gap-3 items-stretch sm:items-center justify-between">
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search IP, MAC, hostname, vendor..."
                className="w-full pl-9 pr-3 py-2 rounded-xl bg-slate-950/80 border border-slate-800 text-xs font-mono-tech text-slate-200 focus:outline-none focus:border-cyan-400"
              />
            </div>
            <div className="flex gap-1.5 overflow-x-auto pb-0.5">
              {(['all', 'online', 'blocked', 'limited', 'guest'] as const).map((f) => (
                <button
                  key={f}
                  onClick={() => setFilter(f)}
                  className={`px-3 py-1.5 rounded-lg text-[11px] font-mono-tech uppercase whitespace-nowrap border transition-all cursor-pointer ${
                    filter === f
                      ? 'bg-cyan-500/20 border-cyan-400 text-cyan-200'
                      : 'bg-slate-900/70 border-slate-800 text-slate-400 hover:text-white'
                  }`}
                >
                  {f}
                </button>
              ))}
            </div>
          </div>

          {/* Device Cards */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
            <AnimatePresence mode="popLayout">
              {filteredDevices.map((dev) => {
                const isLimited =
                  dev.download_limit_kbps > 0 ||
                  dev.upload_limit_kbps > 0 ||
                  dev.qos_tier === 'quarantine' ||
                  dev.qos_tier === 'low'
                const panelClass = dev.is_blocked
                  ? 'hud-panel hud-panel-danger'
                  : isLimited
                  ? 'hud-panel hud-panel-warn'
                  : 'hud-panel'
                const sparkColor = dev.is_blocked
                  ? '#FF2A5F'
                  : isLimited
                  ? '#F59E0B'
                  : '#00F0FF'

                return (
                  <motion.div
                    layout
                    key={dev.mac}
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, scale: 0.96 }}
                    onClick={() => setSelectedMac(dev.mac)}
                    className={`${panelClass} rounded-2xl p-4 cursor-pointer hover:border-cyan-400/50 transition-all group`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-3 min-w-0">
                        <div
                          className={`p-2.5 rounded-xl border shrink-0 ${
                            dev.is_blocked
                              ? 'bg-rose-500/15 border-rose-500/40 text-rose-400'
                              : dev.is_online
                              ? 'bg-cyan-500/10 border-cyan-400/30 text-cyan-300'
                              : 'bg-slate-900 border-slate-800 text-slate-500'
                          }`}
                        >
                          <DeviceIcon type={dev.device_type} />
                        </div>
                        <div className="min-w-0">
                          <h3 className="text-sm font-semibold text-white truncate group-hover:text-cyan-200">
                            {dev.nickname || dev.hostname || dev.ip}
                          </h3>
                          <p className="font-mono-tech text-[11px] text-slate-400 truncate">
                            {dev.ip} • {dev.vendor}
                          </p>
                        </div>
                      </div>

                      <button
                        onClick={(e) => handleQuickBlock(e, dev)}
                        title={dev.is_blocked ? 'Unblock Node' : 'Block Node'}
                        className={`p-2 rounded-lg border transition-all shrink-0 cursor-pointer ${
                          dev.is_blocked
                            ? 'bg-rose-500 text-white border-rose-400 shadow-[0_0_12px_rgba(255,42,95,0.45)]'
                            : 'bg-slate-900/80 border-slate-800 text-slate-400 hover:text-rose-400 hover:border-rose-500/40'
                        }`}
                      >
                        <Ban className="w-3.5 h-3.5" />
                      </button>
                    </div>

                    <div className="mt-3">
                      <Sparkline values={historyMap[dev.mac] || [0, 0]} color={sparkColor} height={26} />
                    </div>

                    <div className="mt-2.5 pt-2.5 border-t border-slate-800/70 flex items-center justify-between text-[10px] font-mono-tech">
                      <div className="flex items-center gap-2 text-slate-400">
                        <span className="text-cyan-300">↓ {formatBps(dev.rx_bps || 0)}</span>
                        <span className="text-emerald-300">↑ {formatBps(dev.tx_bps || 0)}</span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        {dev.is_blocked && (
                          <span className="px-1.5 py-0.5 rounded bg-rose-500/20 text-rose-300">
                            BLOCKED
                          </span>
                        )}
                        {!dev.is_blocked && isLimited && (
                          <span className="px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300">
                            THROTTLED
                          </span>
                        )}
                        {dev.latency_ms && (
                          <span className="text-slate-500">{dev.latency_ms}ms</span>
                        )}
                      </div>
                    </div>
                  </motion.div>
                )
              })}
            </AnimatePresence>
          </div>
        </div>
      </main>

      {/* Mobile Bottom Navigation */}
      <nav className="lg:hidden fixed bottom-0 inset-x-0 z-30 bg-[#05080F]/95 backdrop-blur-xl border-t border-cyan-500/20 flex justify-around py-2">
        {(
          [
            { id: 'radar', label: 'Radar', icon: Radar },
            { id: 'devices', label: `Nodes (${onlineCount})`, icon: Wifi },
            { id: 'logs', label: 'Logs', icon: Terminal },
          ] as const
        ).map((tab) => {
          const Icon = tab.icon
          const active = mobileTab === tab.id
          return (
            <button
              key={tab.id}
              onClick={() => setMobileTab(tab.id)}
              className={`flex flex-col items-center gap-1 px-4 py-1 rounded-xl text-[11px] font-mono-tech cursor-pointer ${
                active ? 'text-cyan-300' : 'text-slate-500'
              }`}
            >
              <Icon className="w-4 h-4" />
              <span>{tab.label}</span>
            </button>
          )
        })}
      </nav>

      {/* Device Control Drawer */}
      <AnimatePresence>
        {selectedDevice && (
          <DeviceControlDrawer
            device={selectedDevice}
            onClose={() => setSelectedMac(null)}
            onUpdated={(updated) => {
              setDevices((prev) => prev.map((d) => (d.mac === updated.mac ? updated : d)))
            }}
          />
        )}
      </AnimatePresence>

      {/* Settings Modal */}
      <AnimatePresence>
        {showSettings && <SettingsModal onClose={() => setShowSettings(false)} />}
      </AnimatePresence>
    </div>
  )
}

export default App

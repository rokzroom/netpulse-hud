import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import {
  Ban,
  Clock,
  Cpu,
  Gauge,
  Globe,
  Save,
  Shield,
  ShieldAlert,
  Tag,
  Wifi,
  X,
} from 'lucide-react'
import { api, formatBps } from '../api'
import type { Device } from '../types'

interface Props {
  device: Device
  onClose: () => void
  onUpdated: (dev: Device, engineMessage?: string) => void
}

const SPEED_PRESETS = [
  { label: 'Unlimited', kbps: 0 },
  { label: '25 Mbps', kbps: 25000 },
  { label: '5 Mbps', kbps: 5000 },
  { label: '1 Mbps', kbps: 1000 },
  { label: '256 Kbps', kbps: 256 },
]

const CATEGORIES = [
  { id: 'social', label: 'Social Media' },
  { id: 'gaming', label: 'Gaming' },
  { id: 'streaming', label: 'Streaming' },
  { id: 'ads', label: 'Ads & Trackers' },
]

export function DeviceControlDrawer({ device, onClose, onUpdated }: Props) {
  const [nickname, setNickname] = useState(device.nickname || '')
  const [trustStatus, setTrustStatus] = useState(device.trust_status || 'trusted')
  const [isBlocked, setIsBlocked] = useState(device.is_blocked)
  const [dlKbps, setDlKbps] = useState(device.download_limit_kbps || 0)
  const [ulKbps, setUlKbps] = useState(device.upload_limit_kbps || 0)
  const [qosTier, setQosTier] = useState<string>(device.qos_tier || 'normal')
  const [blockedCategories, setBlockedCategories] = useState<string[]>(device.blocked_categories || [])
  const [domainsText, setDomainsText] = useState((device.blocked_domains || []).join(', '))
  const [portsText, setPortsText] = useState((device.blocked_ports || []).join(', '))
  const [timerMinutes, setTimerMinutes] = useState<number | null>(null)
  const [schedEnabled, setSchedEnabled] = useState(Boolean(device.schedule?.enabled))
  const [schedStart, setSchedStart] = useState(device.schedule?.start || '23:00')
  const [schedEnd, setSchedEnd] = useState(device.schedule?.end || '07:00')
  const [saving, setSaving] = useState(false)
  const [feedback, setFeedback] = useState('')

  useEffect(() => {
    setNickname(device.nickname || '')
    setTrustStatus(device.trust_status || 'trusted')
    setIsBlocked(device.is_blocked)
    setDlKbps(device.download_limit_kbps || 0)
    setUlKbps(device.upload_limit_kbps || 0)
    setQosTier(device.qos_tier || 'normal')
    setBlockedCategories(device.blocked_categories || [])
    setDomainsText((device.blocked_domains || []).join(', '))
    setPortsText((device.blocked_ports || []).join(', '))
    setSchedEnabled(Boolean(device.schedule?.enabled))
    setSchedStart(device.schedule?.start || '23:00')
    setSchedEnd(device.schedule?.end || '07:00')
    setTimerMinutes(null)
    setFeedback('')
  }, [device.mac])

  const toggleCategory = (cat: string) => {
    setBlockedCategories((prev) =>
      prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat]
    )
  }

  const handleSave = async () => {
    setSaving(true)
    setFeedback('')
    try {
      await api.updateMeta(device.mac, {
        nickname: nickname.trim(),
        trust_status: trustStatus as any,
      })
      const parsedDomains = domainsText
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean)
      const parsedPorts = portsText
        .split(',')
        .map((s) => parseInt(s.trim(), 10))
        .filter((n) => !Number.isNaN(n) && n > 0 && n <= 65535)

      const res = await api.controlDevice(device.mac, {
        is_blocked: isBlocked,
        download_limit_kbps: dlKbps,
        upload_limit_kbps: ulKbps,
        qos_tier: qosTier,
        blocked_domains: parsedDomains,
        blocked_categories: blockedCategories,
        blocked_ports: parsedPorts,
        schedule: {
          enabled: schedEnabled,
          start: schedStart,
          end: schedEnd,
          action: 'block',
        },
        timer_minutes: timerMinutes,
      })
      setFeedback(res.engine_message || 'Rules applied')
      onUpdated(res.device, res.engine_message)
    } catch (e: any) {
      setFeedback(e.message || 'Failed to apply rules')
    } finally {
      setSaving(false)
    }
  }

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      className="fixed inset-0 z-50 bg-black/65 backdrop-blur-sm flex justify-end"
      onClick={onClose}
    >
      <motion.aside
        initial={{ x: '100%' }}
        animate={{ x: 0 }}
        exit={{ x: '100%' }}
        transition={{ type: 'spring', damping: 28, stiffness: 280 }}
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-lg h-full bg-[#070C18] border-l border-cyan-500/25 flex flex-col overflow-hidden"
      >
        {/* Header */}
        <div className="p-4 sm:p-5 border-b border-slate-800/80 flex items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <span
                className={`w-2.5 h-2.5 rounded-full ${
                  isBlocked ? 'bg-rose-500' : device.is_online ? 'bg-cyan-400' : 'bg-slate-600'
                }`}
              />
              <h2 className="font-display text-base sm:text-lg font-bold text-white truncate">
                {device.nickname || device.hostname || device.ip}
              </h2>
            </div>
            <p className="font-mono-tech text-xs text-slate-400 mt-1">
              {device.ip} • {device.mac} • {device.vendor}
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-2 rounded-lg bg-slate-900/80 hover:bg-slate-800 text-slate-400 hover:text-white cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Scrollable Body */}
        <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-5">
          {/* Live Telemetry Strip */}
          <div className="grid grid-cols-3 gap-2.5">
            <div className="hud-panel rounded-xl p-3">
              <p className="text-[10px] font-mono-tech text-slate-400">DOWNLOAD</p>
              <p className="text-sm font-mono-tech font-bold text-cyan-300 mt-0.5">
                {formatBps(device.rx_bps || 0)}
              </p>
            </div>
            <div className="hud-panel rounded-xl p-3">
              <p className="text-[10px] font-mono-tech text-slate-400">UPLOAD</p>
              <p className="text-sm font-mono-tech font-bold text-emerald-300 mt-0.5">
                {formatBps(device.tx_bps || 0)}
              </p>
            </div>
            <div className="hud-panel rounded-xl p-3">
              <p className="text-[10px] font-mono-tech text-slate-400">LATENCY</p>
              <p className="text-sm font-mono-tech font-bold text-slate-200 mt-0.5">
                {device.latency_ms ? `${device.latency_ms} ms` : '—'}
              </p>
            </div>
          </div>

          {/* Kill Switch */}
          <div
            className={`rounded-xl p-4 border transition-colors ${
              isBlocked
                ? 'bg-rose-950/35 border-rose-500/50'
                : 'bg-slate-900/50 border-slate-800'
            }`}
          >
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <div
                  className={`p-2.5 rounded-xl ${
                    isBlocked ? 'bg-rose-500/20 text-rose-400' : 'bg-cyan-500/10 text-cyan-400'
                  }`}
                >
                  {isBlocked ? <Ban className="w-5 h-5" /> : <Wifi className="w-5 h-5" />}
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-white">Connection Kill Switch</h3>
                  <p className="text-xs text-slate-400">
                    {isBlocked
                      ? 'All network & internet traffic dropped for this node'
                      : 'Node currently permitted on Wi-Fi'}
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setIsBlocked(!isBlocked)}
                className={`px-4 py-2 rounded-xl font-mono-tech text-xs font-bold transition-all cursor-pointer ${
                  isBlocked
                    ? 'bg-rose-500 text-white shadow-[0_0_20px_rgba(255,42,95,0.45)]'
                    : 'bg-slate-800 text-slate-200 hover:bg-rose-500/20 hover:text-rose-300 border border-slate-700'
                }`}
              >
                {isBlocked ? 'BLOCKED' : 'BLOCK NODE'}
              </button>
            </div>
          </div>

          {/* Bandwidth Limiter */}
          <div className="hud-panel rounded-xl p-4 space-y-4">
            <div className="flex items-center gap-2 text-cyan-300">
              <Gauge className="w-4 h-4" />
              <h3 className="text-xs font-display font-bold tracking-wider uppercase">
                Bandwidth Throttling (Dummynet Pipes)
              </h3>
            </div>

            <div>
              <div className="flex justify-between text-xs font-mono-tech mb-1.5">
                <span className="text-slate-400">Download Cap</span>
                <span className="text-cyan-300">
                  {dlKbps === 0 ? 'UNLIMITED' : dlKbps >= 1000 ? `${(dlKbps / 1000).toFixed(1)} Mbps` : `${dlKbps} Kbps`}
                </span>
              </div>
              <input
                type="range"
                min={0}
                max={50000}
                step={256}
                value={dlKbps}
                onChange={(e) => setDlKbps(Number(e.target.value))}
                className="w-full accent-cyan-400 cursor-pointer"
              />
            </div>

            <div>
              <div className="flex justify-between text-xs font-mono-tech mb-1.5">
                <span className="text-slate-400">Upload Cap</span>
                <span className="text-emerald-300">
                  {ulKbps === 0 ? 'UNLIMITED' : ulKbps >= 1000 ? `${(ulKbps / 1000).toFixed(1)} Mbps` : `${ulKbps} Kbps`}
                </span>
              </div>
              <input
                type="range"
                min={0}
                max={50000}
                step={256}
                value={ulKbps}
                onChange={(e) => setUlKbps(Number(e.target.value))}
                className="w-full accent-emerald-400 cursor-pointer"
              />
            </div>

            <div className="flex flex-wrap gap-1.5">
              {SPEED_PRESETS.map((p) => (
                <button
                  key={p.label}
                  type="button"
                  onClick={() => {
                    setDlKbps(p.kbps)
                    setUlKbps(p.kbps)
                  }}
                  className={`px-2.5 py-1 rounded-lg text-[11px] font-mono-tech border transition-all cursor-pointer ${
                    dlKbps === p.kbps && ulKbps === p.kbps
                      ? 'bg-cyan-500/20 border-cyan-400 text-cyan-200'
                      : 'bg-slate-900/70 border-slate-800 text-slate-400 hover:text-white'
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>
          </div>

          {/* QoS Priority Tier */}
          <div className="hud-panel rounded-xl p-4 space-y-3">
            <div className="flex items-center gap-2 text-emerald-300">
              <Shield className="w-4 h-4" />
              <h3 className="text-xs font-display font-bold tracking-wider uppercase">QoS Priority Tier</h3>
            </div>
            <div className="grid grid-cols-4 gap-2">
              {(['high', 'normal', 'low', 'quarantine'] as const).map((tier) => (
                <button
                  key={tier}
                  type="button"
                  onClick={() => setQosTier(tier)}
                  className={`py-2 rounded-lg text-[11px] font-mono-tech uppercase border transition-all cursor-pointer ${
                    qosTier === tier
                      ? tier === 'quarantine'
                        ? 'bg-rose-500/25 border-rose-400 text-rose-200'
                        : 'bg-cyan-500/20 border-cyan-400 text-cyan-200'
                      : 'bg-slate-900/70 border-slate-800 text-slate-400 hover:text-white'
                  }`}
                >
                  {tier}
                </button>
              ))}
            </div>
          </div>

          {/* Domain, Category & Port Blocking */}
          <div className="hud-panel rounded-xl p-4 space-y-3">
            <div className="flex items-center gap-2 text-amber-300">
              <Globe className="w-4 h-4" />
              <h3 className="text-xs font-display font-bold tracking-wider uppercase">
                Domain, Category & Port Filtering
              </h3>
            </div>
            <div className="flex flex-wrap gap-2">
              {CATEGORIES.map((cat) => {
                const active = blockedCategories.includes(cat.id)
                return (
                  <button
                    key={cat.id}
                    type="button"
                    onClick={() => toggleCategory(cat.id)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-mono-tech border transition-all cursor-pointer ${
                      active
                        ? 'bg-rose-500/20 border-rose-400 text-rose-200'
                        : 'bg-slate-900/70 border-slate-800 text-slate-400 hover:text-white'
                    }`}
                  >
                    {active ? '✕ ' : '+ '}
                    {cat.label}
                  </button>
                )
              })}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-1">
              <div>
                <label className="block text-[10px] font-mono-tech text-slate-400 mb-1">
                  CUSTOM BLOCKED DOMAINS
                </label>
                <input
                  value={domainsText}
                  onChange={(e) => setDomainsText(e.target.value)}
                  placeholder="tiktok.com, reddit.com"
                  className="w-full px-3 py-2 rounded-lg bg-slate-950/80 border border-slate-800 text-xs font-mono-tech text-slate-200 focus:outline-none focus:border-cyan-400"
                />
              </div>
              <div>
                <label className="block text-[10px] font-mono-tech text-slate-400 mb-1">
                  BLOCKED TCP/UDP PORTS
                </label>
                <input
                  value={portsText}
                  onChange={(e) => setPortsText(e.target.value)}
                  placeholder="22, 445, 3389"
                  className="w-full px-3 py-2 rounded-lg bg-slate-950/80 border border-slate-800 text-xs font-mono-tech text-slate-200 focus:outline-none focus:border-cyan-400"
                />
              </div>
            </div>
          </div>

          {/* Timers & Schedules */}
          <div className="hud-panel rounded-xl p-4 space-y-3">
            <div className="flex items-center gap-2 text-cyan-300">
              <Clock className="w-4 h-4" />
              <h3 className="text-xs font-display font-bold tracking-wider uppercase">
                Auto-Expire Timer & Daily Schedule
              </h3>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {[
                { label: 'No Timer', min: null },
                { label: '15 min', min: 15 },
                { label: '1 hour', min: 60 },
                { label: '4 hours', min: 240 },
              ].map((t) => (
                <button
                  key={t.label}
                  type="button"
                  onClick={() => setTimerMinutes(t.min)}
                  className={`px-2.5 py-1 rounded-lg text-[11px] font-mono-tech border cursor-pointer ${
                    timerMinutes === t.min
                      ? 'bg-cyan-500/20 border-cyan-400 text-cyan-200'
                      : 'bg-slate-900/70 border-slate-800 text-slate-400'
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>

            <div className="flex items-center justify-between pt-2 border-t border-slate-800/80">
              <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={schedEnabled}
                  onChange={(e) => setSchedEnabled(e.target.checked)}
                  className="accent-cyan-400"
                />
                Bedtime / Daily Block Window
              </label>
              <div className="flex items-center gap-1.5">
                <input
                  type="time"
                  value={schedStart}
                  onChange={(e) => setSchedStart(e.target.value)}
                  className="px-2 py-1 rounded bg-slate-950 border border-slate-800 text-xs font-mono-tech text-slate-200"
                />
                <span className="text-slate-500 text-xs">→</span>
                <input
                  type="time"
                  value={schedEnd}
                  onChange={(e) => setSchedEnd(e.target.value)}
                  className="px-2 py-1 rounded bg-slate-950 border border-slate-800 text-xs font-mono-tech text-slate-200"
                />
              </div>
            </div>
          </div>

          {/* Identity & Open Ports */}
          <div className="hud-panel rounded-xl p-4 space-y-3">
            <div className="flex items-center gap-2 text-slate-300">
              <Tag className="w-4 h-4 text-cyan-400" />
              <h3 className="text-xs font-display font-bold tracking-wider uppercase">
                Node Identity & Services
              </h3>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <div>
                <label className="block text-[10px] font-mono-tech text-slate-400 mb-1">CUSTOM NICKNAME</label>
                <input
                  value={nickname}
                  onChange={(e) => setNickname(e.target.value)}
                  placeholder="e.g. Living Room TV"
                  className="w-full px-3 py-2 rounded-lg bg-slate-950/80 border border-slate-800 text-xs text-slate-200 focus:outline-none focus:border-cyan-400"
                />
              </div>
              <div>
                <label className="block text-[10px] font-mono-tech text-slate-400 mb-1">TRUST ZONE</label>
                <select
                  value={trustStatus}
                  onChange={(e) => setTrustStatus(e.target.value as any)}
                  className="w-full px-3 py-2 rounded-lg bg-slate-950/80 border border-slate-800 text-xs font-mono-tech text-slate-200 focus:outline-none focus:border-cyan-400"
                >
                  <option value="trusted">Trusted</option>
                  <option value="guest">Guest</option>
                  <option value="quarantined">Quarantined</option>
                  <option value="blocked">Blocked</option>
                </select>
              </div>
            </div>
            <div className="flex flex-wrap gap-1.5 pt-1">
              <span className="text-[10px] font-mono-tech text-slate-500 flex items-center gap-1 mr-1">
                <Cpu className="w-3 h-3" /> OPEN PORTS:
              </span>
              {device.open_ports?.length ? (
                device.open_ports.map((p, i) => (
                  <span
                    key={p}
                    className="px-2 py-0.5 rounded bg-slate-900 border border-slate-800 text-[10px] font-mono-tech text-cyan-300"
                  >
                    {p} ({device.services?.[i] || 'TCP'})
                  </span>
                ))
              ) : (
                <span className="text-[10px] font-mono-tech text-slate-500">None detected</span>
              )}
            </div>
          </div>

          {feedback && (
            <div className="p-3 rounded-xl bg-cyan-950/40 border border-cyan-500/30 text-xs font-mono-tech text-cyan-200 flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 shrink-0 text-cyan-400" />
              <span>{feedback}</span>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="p-4 border-t border-slate-800/80 bg-[#05080F]/90 flex items-center justify-end gap-2.5">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2.5 rounded-xl text-xs font-mono-tech text-slate-400 hover:text-white bg-slate-900 border border-slate-800 cursor-pointer"
          >
            CANCEL
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={handleSave}
            className="px-5 py-2.5 rounded-xl text-xs font-mono-tech font-bold bg-cyan-500 hover:bg-cyan-400 text-slate-950 shadow-[0_0_20px_rgba(0,240,255,0.35)] flex items-center gap-2 transition-all cursor-pointer disabled:opacity-50"
          >
            <Save className="w-4 h-4" />
            {saving ? 'APPLYING...' : 'APPLY RULES'}
          </button>
        </div>
      </motion.aside>
    </motion.div>
  )
}

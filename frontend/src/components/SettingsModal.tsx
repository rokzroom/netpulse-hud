import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { KeyRound, QrCode, Router, X } from 'lucide-react'
import { api } from '../api'
import type { RouterConfig } from '../types'

interface Props {
  onClose: () => void
}

export function SettingsModal({ onClose }: Props) {
  const [qrUrl, setQrUrl] = useState('')
  const [qrImg, setQrImg] = useState('')
  const [routerCfg, setRouterCfg] = useState<RouterConfig>({
    enabled: false,
    adapter_type: 'openwrt_ssh',
    host: '',
    port: 22,
    username: 'root',
    password: '',
  })
  const [routerMsg, setRouterMsg] = useState('')
  const [curPin, setCurPin] = useState('')
  const [newPin, setNewPin] = useState('')
  const [pinMsg, setPinMsg] = useState('')

  useEffect(() => {
    api.getQr().then((r) => {
      setQrUrl(r.url)
      setQrImg(r.qr_data_url)
    }).catch(() => {})
    api.getRouterConfig().then(setRouterCfg).catch(() => {})
  }, [])

  const testRouter = async () => {
    setRouterMsg('Testing SSH connection...')
    try {
      const res = await api.testRouterConfig(routerCfg)
      setRouterMsg(res.ok ? `✓ ${res.message}` : `✕ ${res.message}`)
    } catch (e: any) {
      setRouterMsg(`✕ ${e.message}`)
    }
  }

  const saveRouter = async () => {
    await api.saveRouterConfig(routerCfg)
    setRouterMsg('✓ Router adapter settings saved')
  }

  const updatePin = async () => {
    try {
      await api.changePin(curPin, newPin)
      setPinMsg('✓ Access PIN updated')
      setCurPin('')
      setNewPin('')
    } catch (e: any) {
      setPinMsg(`✕ ${e.message}`)
    }
  }

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={onClose}
    >
      <motion.div
        initial={{ scale: 0.95, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        exit={{ scale: 0.95, opacity: 0 }}
        onClick={(e) => e.stopPropagation()}
        className="hud-panel rounded-2xl w-full max-w-xl max-h-[90dvh] overflow-y-auto p-5 sm:p-6 space-y-6"
      >
        <div className="flex items-center justify-between">
          <h2 className="font-display text-lg font-bold text-white">COMMAND SETTINGS</h2>
          <button
            onClick={onClose}
            className="p-2 rounded-lg bg-slate-900 text-slate-400 hover:text-white cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Mobile QR Access */}
        <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 flex flex-col sm:flex-row items-center gap-4">
          {qrImg && (
            <img src={qrImg} alt="Mobile QR" className="w-28 h-28 rounded-xl bg-white p-1.5 shrink-0" />
          )}
          <div>
            <div className="flex items-center gap-2 text-cyan-300 text-xs font-display font-bold">
              <QrCode className="w-4 h-4" /> MOBILE DEDICATED IP ACCESS
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Scan with your phone camera on the same Wi-Fi network or open:
            </p>
            <p className="font-mono-tech text-sm text-cyan-200 mt-1.5 select-all">{qrUrl}</p>
          </div>
        </div>

        {/* Router SSH Adapter */}
        <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-emerald-300 text-xs font-display font-bold">
              <Router className="w-4 h-4" /> OPTIONAL ROUTER SSH ADAPTER (OPENWRT)
            </div>
            <label className="flex items-center gap-2 text-xs font-mono-tech text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={routerCfg.enabled}
                onChange={(e) => setRouterCfg({ ...routerCfg, enabled: e.target.checked })}
                className="accent-cyan-400"
              />
              ENABLED
            </label>
          </div>
          <div className="grid grid-cols-2 gap-2.5">
            <input
              placeholder="Router IP (e.g. 192.168.1.1)"
              value={routerCfg.host}
              onChange={(e) => setRouterCfg({ ...routerCfg, host: e.target.value })}
              className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs font-mono-tech text-slate-200"
            />
            <input
              type="number"
              placeholder="SSH Port"
              value={routerCfg.port}
              onChange={(e) => setRouterCfg({ ...routerCfg, port: Number(e.target.value) })}
              className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs font-mono-tech text-slate-200"
            />
            <input
              placeholder="Username"
              value={routerCfg.username}
              onChange={(e) => setRouterCfg({ ...routerCfg, username: e.target.value })}
              className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs font-mono-tech text-slate-200"
            />
            <input
              type="password"
              placeholder="SSH Password"
              value={routerCfg.password}
              onChange={(e) => setRouterCfg({ ...routerCfg, password: e.target.value })}
              className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs font-mono-tech text-slate-200"
            />
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={testRouter}
              className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-mono-tech text-slate-200 cursor-pointer"
            >
              TEST SSH
            </button>
            <button
              onClick={saveRouter}
              className="px-3 py-1.5 rounded-lg bg-cyan-500/20 border border-cyan-400/50 text-xs font-mono-tech text-cyan-200 cursor-pointer"
            >
              SAVE ADAPTER
            </button>
            {routerMsg && <span className="text-xs font-mono-tech text-slate-300">{routerMsg}</span>}
          </div>
        </div>

        {/* Change PIN */}
        <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 space-y-3">
          <div className="flex items-center gap-2 text-amber-300 text-xs font-display font-bold">
            <KeyRound className="w-4 h-4" /> ACCESS PIN SECURITY
          </div>
          <div className="grid grid-cols-2 gap-2.5">
            <input
              type="password"
              placeholder="Current PIN"
              value={curPin}
              onChange={(e) => setCurPin(e.target.value)}
              className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs font-mono-tech text-slate-200"
            />
            <input
              type="password"
              placeholder="New PIN (4+ chars)"
              value={newPin}
              onChange={(e) => setNewPin(e.target.value)}
              className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-xs font-mono-tech text-slate-200"
            />
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={updatePin}
              className="px-3 py-1.5 rounded-lg bg-amber-500/20 border border-amber-400/50 text-xs font-mono-tech text-amber-200 cursor-pointer"
            >
              UPDATE PIN
            </button>
            {pinMsg && <span className="text-xs font-mono-tech text-slate-300">{pinMsg}</span>}
          </div>
        </div>
      </motion.div>
    </motion.div>
  )
}

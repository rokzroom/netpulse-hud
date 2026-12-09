import { useState } from 'react'
import { motion } from 'framer-motion'
import { Delete, Lock, ShieldCheck, Wifi } from 'lucide-react'
import { api } from '../api'

interface Props {
  onUnlocked: (token: string) => void
  lanUrl: string
}

export function PinLockScreen({ onUnlocked, lanUrl }: Props) {
  const [pin, setPin] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const submitPin = async (code: string) => {
    if (code.length < 4 || loading) return
    setLoading(true)
    setError('')
    try {
      const res = await api.login(code)
      onUnlocked(res.token)
    } catch (e: any) {
      setError(e.message || 'Access Denied')
      setPin('')
    } finally {
      setLoading(false)
    }
  }

  const handleDigit = (d: string) => {
    if (pin.length >= 8 || loading) return
    const next = pin + d
    setPin(next)
    setError('')
    if (next.length === 4) {
      // Allow 4-digit auto-submit or user can press Enter
      submitPin(next)
    }
  }

  return (
    <div className="min-h-dvh flex items-center justify-center p-4 relative overflow-hidden">
      {/* Animated ambient orbital rings */}
      <motion.div
        animate={{ rotate: 360 }}
        transition={{ duration: 40, repeat: Infinity, ease: 'linear' }}
        className="absolute w-[520px] h-[520px] rounded-full border border-cyan-500/10 pointer-events-none"
      />
      <motion.div
        animate={{ rotate: -360 }}
        transition={{ duration: 28, repeat: Infinity, ease: 'linear' }}
        className="absolute w-[380px] h-[380px] rounded-full border border-dashed border-cyan-400/15 pointer-events-none"
      />

      <motion.div
        initial={{ opacity: 0, scale: 0.94, y: 16 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        className="hud-panel rounded-2xl p-6 sm:p-8 w-full max-w-sm relative z-10"
      >
        <div className="flex flex-col items-center text-center mb-6">
          <div className="relative mb-4">
            <div className="w-16 h-16 rounded-2xl bg-cyan-500/10 border border-cyan-400/30 flex items-center justify-center">
              {loading ? (
                <ShieldCheck className="w-8 h-8 text-emerald-400 animate-pulse" />
              ) : (
                <Lock className="w-8 h-8 text-cyan-400" />
              )}
            </div>
            <span className="absolute -inset-1 rounded-2xl border border-cyan-400/30 animate-pulse-ring pointer-events-none" />
          </div>

          <h1 className="font-display text-xl font-bold tracking-wider text-white">
            NETPULSE <span className="text-cyan-400">HUD</span>
          </h1>
          <p className="text-xs font-mono-tech text-slate-400 mt-1 flex items-center gap-1.5">
            <Wifi className="w-3.5 h-3.5 text-cyan-400" />
            {lanUrl || 'LOCAL COMMAND NODE'}
          </p>
        </div>

        {/* PIN Dots */}
        <motion.div
          animate={error ? { x: [-8, 8, -6, 6, 0] } : {}}
          transition={{ duration: 0.35 }}
          className="flex justify-center gap-3 mb-4"
        >
          {[0, 1, 2, 3].map((idx) => (
            <div
              key={idx}
              className={`w-3.5 h-3.5 rounded-full border transition-all duration-200 ${
                idx < pin.length
                  ? 'bg-cyan-400 border-cyan-300 shadow-[0_0_12px_#00F0FF]'
                  : 'bg-slate-900/80 border-slate-700'
              }`}
            />
          ))}
        </motion.div>

        {error ? (
          <p className="text-center text-xs font-mono-tech text-rose-400 mb-4">{error}</p>
        ) : (
          <p className="text-center text-[11px] font-mono-tech text-slate-500 mb-4">
            ENTER ACCESS PIN (DEFAULT: 1337)
          </p>
        )}

        {/* Keypad */}
        <div className="grid grid-cols-3 gap-2.5">
          {['1', '2', '3', '4', '5', '6', '7', '8', '9'].map((d) => (
            <button
              key={d}
              type="button"
              onClick={() => handleDigit(d)}
              className="h-12 rounded-xl bg-slate-900/70 hover:bg-cyan-500/15 active:scale-95 border border-slate-800 hover:border-cyan-400/40 font-mono-tech text-lg text-slate-100 transition-all cursor-pointer"
            >
              {d}
            </button>
          ))}
          <button
            type="button"
            onClick={() => setPin('')}
            className="h-12 rounded-xl bg-slate-900/40 hover:bg-slate-800 border border-slate-800/80 font-mono-tech text-xs text-slate-400 transition-all cursor-pointer"
          >
            CLR
          </button>
          <button
            type="button"
            onClick={() => handleDigit('0')}
            className="h-12 rounded-xl bg-slate-900/70 hover:bg-cyan-500/15 active:scale-95 border border-slate-800 hover:border-cyan-400/40 font-mono-tech text-lg text-slate-100 transition-all cursor-pointer"
          >
            0
          </button>
          <button
            type="button"
            onClick={() => setPin((p) => p.slice(0, -1))}
            className="h-12 rounded-xl bg-slate-900/40 hover:bg-rose-500/15 border border-slate-800/80 flex items-center justify-center text-slate-400 hover:text-rose-300 transition-all cursor-pointer"
            aria-label="Backspace"
          >
            <Delete className="w-5 h-5" />
          </button>
        </div>
      </motion.div>
    </div>
  )
}

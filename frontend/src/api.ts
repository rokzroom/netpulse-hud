import type { Device, RouterConfig } from './types'

async function req<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', ...(options?.headers || {}) },
    ...options,
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || 'Request failed')
  }
  return res.json()
}

export const api = {
  health: () => req<{ status: string; net_info: any; port: number; url: string; categories: string[] }>('/api/health'),
  authStatus: () => req<{ authenticated: boolean }>('/api/auth/status'),
  login: (pin: string) => req<{ ok: boolean; token: string }>('/api/auth/login', { method: 'POST', body: JSON.stringify({ pin }) }),
  logout: () => req<{ ok: boolean }>('/api/auth/logout', { method: 'POST' }),
  changePin: (current_pin: string, new_pin: string) =>
    req<{ ok: boolean }>('/api/auth/pin', { method: 'POST', body: JSON.stringify({ current_pin, new_pin }) }),
  getQr: () => req<{ url: string; qr_data_url: string }>('/api/qr'),
  getDevices: () => req<{ devices: Device[]; net_info: any }>('/api/devices'),
  scan: () => req<{ ok: boolean; discovered_count: number; devices: Device[] }>('/api/scan', { method: 'POST' }),
  updateMeta: (mac: string, data: Partial<Pick<Device, 'nickname' | 'device_type' | 'tags' | 'trust_status'>>) =>
    req<{ device: Device }>(`/api/devices/${encodeURIComponent(mac)}`, { method: 'PATCH', body: JSON.stringify(data) }),
  controlDevice: (
    mac: string,
    payload: {
      is_blocked: boolean
      download_limit_kbps: number
      upload_limit_kbps: number
      qos_tier: string
      blocked_domains: string[]
      blocked_categories: string[]
      blocked_ports: number[]
      schedule: Record<string, any>
      timer_minutes?: number | null
    }
  ) =>
    req<{ ok: boolean; enforced: boolean; engine_message: string; device: Device }>(
      `/api/devices/${encodeURIComponent(mac)}/control`,
      { method: 'POST', body: JSON.stringify(payload) }
    ),
  bulkControl: (action: 'block_guests' | 'unblock_all' | 'pause_all', macs?: string[]) =>
    req<{ ok: boolean; affected: number; enforced: boolean; engine_message: string }>('/api/devices/bulk', {
      method: 'POST',
      body: JSON.stringify({ action, macs }),
    }),
  getLogs: () => req<{ logs: any[] }>('/api/logs'),
  getRouterConfig: () => req<RouterConfig>('/api/router/config'),
  saveRouterConfig: (cfg: RouterConfig) => req<{ ok: boolean }>('/api/router/config', { method: 'POST', body: JSON.stringify(cfg) }),
  testRouterConfig: (cfg: RouterConfig) => req<{ ok: boolean; message: string }>('/api/router/test', { method: 'POST', body: JSON.stringify(cfg) }),
}

export function formatBps(bps: number = 0): string {
  if (bps <= 0) return '0 bps'
  if (bps < 1000) return `${bps} bps`
  if (bps < 1_000_000) return `${(bps / 1000).toFixed(1)} Kbps`
  return `${(bps / 1_000_000).toFixed(2)} Mbps`
}

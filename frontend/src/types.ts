export interface NetInfo {
  interface: string
  lan_ip: string
  gateway: string | null
  subnet_mask: string
  is_root: boolean
}

export interface DeviceSchedule {
  enabled?: boolean
  start?: string
  end?: string
  action?: 'block' | 'limit'
}

export interface Device {
  mac: string
  ip: string
  hostname: string
  vendor: string
  device_type: string
  nickname: string
  tags: string[]
  open_ports: number[]
  services: string[]
  latency_ms: number | null
  first_seen: number
  last_seen: number
  is_online: boolean
  trust_status: 'trusted' | 'guest' | 'quarantined' | 'blocked'
  is_blocked: boolean
  download_limit_kbps: number
  upload_limit_kbps: number
  qos_tier: 'high' | 'normal' | 'low' | 'quarantine'
  blocked_domains: string[]
  blocked_categories: string[]
  blocked_ports: number[]
  schedule: DeviceSchedule
  expires_at: number | null
  rx_bps?: number
  tx_bps?: number
}

export interface AuditLog {
  id: number
  ts: number
  level: 'info' | 'warn' | 'error'
  category: string
  mac: string
  message: string
}

export interface RouterConfig {
  enabled: boolean
  adapter_type: string
  host: string
  port: number
  username: string
  password: string
}

export interface TelemetryPayload {
  type: 'telemetry'
  ts: number
  net_info: NetInfo
  total_rx_bps: number
  total_tx_bps: number
  devices: Device[]
  logs: AuditLog[]
}

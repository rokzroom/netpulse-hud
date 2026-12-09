# NetPulse HUD — Wi-Fi Tactical Command Center

A self-hosted, mobile-ready Wi-Fi network monitor and connection-control dashboard with a **Sci-Fi Tactical HUD** aesthetic. Discover all devices on your Wi-Fi/router, inspect live telemetry, and control, block, or throttle connections from your Mac or mobile browser over a dedicated LAN IP.

## Features

- **Multi-Layer LAN Discovery**: ICMP ping + UDP/TCP liveness sweep, ARP table parsing, offline IEEE OUI vendor lookup, reverse DNS hostnames, async TCP port & service probing, and RTT latency measurement.
- **Futuristic Animated HUD (PWA)**:
  - **Animated Topology Radar**: HTML5 Canvas radar sweep with orbiting device nodes, status color-coding, and live packet-flow particles.
  - **Live Telemetry & Sparklines**: Real-time WebSocket updates (`1.5s` interval) for per-device Rx/Tx waveforms and global throughput.
  - **Mobile-Ready PWA**: Touch-friendly bottom navigation, PIN lock screen (`HttpOnly` JWT cookie), and instant mobile QR code in Settings.
- **Full Connection Control Suite** (Hybrid Engine):
  - **Kill Switch**: Instant block/unblock per device or bulk (`Pause All`, `Restore All`, `Block Guests`).
  - **Bandwidth Throttling**: Separate Download & Upload Kbps/Mbps limits via macOS `dnctl` dummynet pipes + `pfctl` anchors.
  - **QoS Priority Tiers**: `High`, `Normal`, `Low`, and `Quarantine`.
  - **Domain, Category & Port Filtering**: One-tap category blocks (`Social`, `Gaming`, `Streaming`, `Ads & Trackers`), custom domains, and TCP/UDP ports.
  - **Timers & Daily Schedules**: Auto-expire timers (`15m`, `1h`, `4h`) and recurring daily block windows (e.g. `23:00 → 07:00`).
  - **Optional Router SSH Adapter**: Built-in OpenWrt SSH adapter (`asyncssh`) for native router-level enforcement.

## Quick Start (macOS)

```bash
git clone https://github.com/<your-username>/netpulse-hud.git
cd netpulse-hud

# 1. Set up Python virtual environment
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt

# 2. Build the frontend
cd frontend && npm install && npm run build && cd ..

# 3. Launch (use sudo for active pfctl/dnctl blocking & throttling, or without sudo for monitor mode)
sudo ./start.sh
```

Open the printed **Mobile URL** (`http://<your-mac-lan-ip>:8440`) on your phone or `http://127.0.0.1:8440` locally.
Default access PIN: **`1337`** (changeable in **Settings**).

## Tech Stack

- **Backend**: Python 3, FastAPI, Uvicorn, WebSockets, SQLite (WAL), PyJWT, Scapy, AsyncSSH
- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS v4, Framer Motion, Lucide Icons, HTML5 Canvas

## Running Tests

```bash
backend/.venv/bin/pytest -v backend/tests/test_netpulse.py
```

## License

MIT

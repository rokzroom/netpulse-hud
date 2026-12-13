#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
PORT="${NETPULSE_PORT:-8440}"
HOST="${NETPULSE_HOST:-0.0.0.0}"

# Build frontend if dist is missing
if [ ! -d "$FRONTEND_DIR/dist" ]; then
  echo "[NetPulse] Building frontend production bundle..."
  (cd "$FRONTEND_DIR" && npm install && npm run build)
fi

# Detect LAN IP & print mobile QR code
"$BACKEND_DIR/.venv/bin/python" - <<EOF
import sys
sys.path.insert(0, "$BACKEND_DIR")
import qrcode
from config import detect_network_info, is_root

net = detect_network_info()
url = f"http://{net['lan_ip']}:$PORT"
print("\n====================================================")
print("  NETPULSE HUD — WI-FI TACTICAL COMMAND CENTER")
print("====================================================")
print(f"  Local URL   : http://127.0.0.1:$PORT")
print(f"  Mobile URL  : {url}")
print(f"  Interface   : {net['interface']} (GW: {net['gateway']})")
print(f"  Control Mode: {'ACTIVE ENFORCEMENT (root)' if is_root() else 'MONITOR MODE (run with sudo ./start.sh for active blocking/throttling)'}")
print("  Default PIN : 1984")
print("====================================================\n")
qr = qrcode.QRCode(border=1)
qr.add_data(url)
qr.print_ascii(invert=True)
print()
EOF

# Seed ARP cache from signed /usr/sbin/arp before starting Python
mkdir -p "$ROOT_DIR/data"
/usr/sbin/arp -an > "$ROOT_DIR/data/arp_cache.txt" 2>/dev/null || true

exec "$BACKEND_DIR/.venv/bin/uvicorn" main:app --app-dir "$BACKEND_DIR" --host "$HOST" --port "$PORT"

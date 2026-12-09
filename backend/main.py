import asyncio
import base64
import io
import os
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

# Ensure backend directory is on sys.path when invoked from project root
BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import qrcode
from fastapi import Depends, FastAPI, HTTPException, Response, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from auth import COOKIE_NAME, create_access_token, decode_token, require_auth, verify_pin
from config import BASE_DIR, DEFAULT_PORT, is_root, set_pin_hash
from database import (
    get_all_devices,
    get_device,
    get_logs,
    get_router_config,
    init_db,
    log_event,
    save_router_config,
    update_device_meta,
    upsert_device_rule,
)
from engine.control import CATEGORY_DOMAINS, ControlEngine
from engine.discovery import DiscoveryEngine
from engine.router_adapter import OpenWrtSSHAdapter

discovery_engine = DiscoveryEngine()
control_engine = ControlEngine()
ws_clients: set[WebSocket] = set()
_bg_tasks: List[asyncio.Task] = []


async def telemetry_loop() -> None:
    tick = 0
    while True:
        try:
            devices = get_all_devices()
            rates = discovery_engine.sample_rates(devices, interval_s=1.5)
            enriched = []
            total_rx = 0
            total_tx = 0
            for d in devices:
                r = rates.get(d["mac"], {"rx_bps": 0, "tx_bps": 0})
                d["rx_bps"] = r["rx_bps"]
                d["tx_bps"] = r["tx_bps"]
                total_rx += r["rx_bps"]
                total_tx += r["tx_bps"]
                enriched.append(d)

            payload = {
                "type": "telemetry",
                "ts": int(time.time()),
                "net_info": discovery_engine.net_info,
                "total_rx_bps": total_rx,
                "total_tx_bps": total_tx,
                "devices": enriched,
                "logs": get_logs(25),
            }

            dead: List[WebSocket] = []
            for ws in list(ws_clients):
                try:
                    await ws.send_json(payload)
                except Exception:
                    dead.append(ws)
            for ws in dead:
                ws_clients.discard(ws)

            tick += 1
            if tick % 4 == 0:
                await control_engine.process_timers_and_schedules()
            if tick % 15 == 0:
                await discovery_engine.run_scan(deep=False)
        except asyncio.CancelledError:
            break
        except Exception:
            pass
        await asyncio.sleep(1.5)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    net = discovery_engine.refresh_net_info()
    control_engine.update_network_context(net)
    discovery_engine.start_packet_meter()
    log_event(
        "info",
        "system",
        f"NetPulse HUD online at {net['lan_ip']}:{DEFAULT_PORT} ({'ACTIVE ENFORCEMENT' if is_root() else 'MONITOR MODE'})",
    )
    asyncio.create_task(discovery_engine.run_scan(deep=True))
    t = asyncio.create_task(telemetry_loop())
    _bg_tasks.append(t)
    yield
    for task in _bg_tasks:
        task.cancel()
    control_engine.cleanup()


app = FastAPI(title="NetPulse HUD API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class LoginRequest(BaseModel):
    pin: str = Field(..., min_length=4, max_length=32)


class PinChangeRequest(BaseModel):
    current_pin: str
    new_pin: str = Field(..., min_length=4, max_length=32)


class DeviceMetaUpdate(BaseModel):
    nickname: Optional[str] = None
    device_type: Optional[str] = None
    tags: Optional[List[str]] = None
    trust_status: Optional[str] = None


class DeviceControlRequest(BaseModel):
    is_blocked: bool = False
    download_limit_kbps: int = Field(0, ge=0, le=10_000_000)
    upload_limit_kbps: int = Field(0, ge=0, le=10_000_000)
    qos_tier: str = "normal"
    blocked_domains: List[str] = []
    blocked_categories: List[str] = []
    blocked_ports: List[int] = []
    schedule: Dict[str, Any] = {}
    timer_minutes: Optional[int] = None


class BulkControlRequest(BaseModel):
    action: str  # "block_guests" | "unblock_all" | "pause_all"
    macs: Optional[List[str]] = None


class RouterConfigRequest(BaseModel):
    enabled: bool = False
    adapter_type: str = "openwrt_ssh"
    host: str = ""
    port: int = 22
    username: str = "root"
    password: str = ""


@app.post("/api/auth/login")
async def login(req: LoginRequest, response: Response):
    if not verify_pin(req.pin):
        log_event("warn", "auth", "Failed PIN unlock attempt")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid PIN")
    token = create_access_token()
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 24 * 7,
    )
    log_event("info", "auth", "HUD session unlocked")
    return {"ok": True, "token": token}


@app.post("/api/auth/logout")
async def logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@app.get("/api/auth/status")
async def auth_status(user: dict = Depends(require_auth)):
    return {"authenticated": True, "sub": user.get("sub")}


@app.post("/api/auth/pin")
async def change_pin(req: PinChangeRequest, _: dict = Depends(require_auth)):
    if not verify_pin(req.current_pin):
        raise HTTPException(status_code=400, detail="Current PIN is incorrect")
    set_pin_hash(req.new_pin)
    log_event("info", "auth", "Access PIN updated")
    return {"ok": True}


@app.get("/api/health")
async def health():
    net = discovery_engine.net_info
    return {
        "status": "online",
        "net_info": net,
        "port": DEFAULT_PORT,
        "url": f"http://{net.get('lan_ip', '127.0.0.1')}:{DEFAULT_PORT}",
        "categories": list(CATEGORY_DOMAINS.keys()),
    }


@app.get("/api/qr")
async def get_mobile_qr(_: dict = Depends(require_auth)):
    net = discovery_engine.net_info
    url = f"http://{net.get('lan_ip', '127.0.0.1')}:{DEFAULT_PORT}"
    img = qrcode.make(url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode()
    return {"url": url, "qr_data_url": f"data:image/png;base64,{b64}"}


@app.get("/api/devices")
async def list_devices(_: dict = Depends(require_auth)):
    devices = get_all_devices()
    rates = discovery_engine.live_rates
    for d in devices:
        r = rates.get(d["mac"], {"rx_bps": 0, "tx_bps": 0})
        d["rx_bps"] = r["rx_bps"]
        d["tx_bps"] = r["tx_bps"]
    return {"devices": devices, "net_info": discovery_engine.net_info}


@app.post("/api/scan")
async def trigger_scan(_: dict = Depends(require_auth)):
    found = await discovery_engine.run_scan(deep=True)
    return {"ok": True, "discovered_count": len(found), "devices": get_all_devices()}


@app.patch("/api/devices/{mac}")
async def patch_device(mac: str, req: DeviceMetaUpdate, _: dict = Depends(require_auth)):
    updated = update_device_meta(
        mac,
        nickname=req.nickname,
        device_type=req.device_type,
        tags=req.tags,
        trust_status=req.trust_status,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Device not found")
    return {"device": updated}


@app.post("/api/devices/{mac}/control")
async def control_device(mac: str, req: DeviceControlRequest, _: dict = Depends(require_auth)):
    dev = get_device(mac)
    if not dev:
        raise HTTPException(status_code=404, detail="Device not found")

    expires_at = None
    if req.timer_minutes and req.timer_minutes > 0:
        expires_at = int(time.time()) + req.timer_minutes * 60

    rule_data = {
        "is_blocked": req.is_blocked,
        "download_limit_kbps": req.download_limit_kbps,
        "upload_limit_kbps": req.upload_limit_kbps,
        "qos_tier": req.qos_tier,
        "blocked_domains": req.blocked_domains,
        "blocked_categories": req.blocked_categories,
        "blocked_ports": req.blocked_ports,
        "schedule": req.schedule,
        "expires_at": expires_at,
    }
    updated = upsert_device_rule(mac, rule_data)
    ok, msg = await control_engine.sync_all_rules()

    action_desc = "BLOCKED" if req.is_blocked else (
        f"THROTTLED ({req.download_limit_kbps}↓/{req.upload_limit_kbps}↑ Kbps)"
        if (req.download_limit_kbps or req.upload_limit_kbps)
        else f"QoS={req.qos_tier.upper()}"
    )
    log_event("warn" if req.is_blocked else "info", "control", f"{dev['ip']} ({mac}): {action_desc}", mac)
    return {"ok": True, "enforced": ok, "engine_message": msg, "device": updated}


@app.post("/api/devices/bulk")
async def bulk_control(req: BulkControlRequest, _: dict = Depends(require_auth)):
    lan_ip = discovery_engine.net_info.get("lan_ip")
    gw_ip = discovery_engine.net_info.get("gateway")
    devices = get_all_devices()
    affected = 0

    for d in devices:
        if d["ip"] in (lan_ip, gw_ip):
            continue
        if req.macs and d["mac"] not in [m.upper() for m in req.macs]:
            continue
        if req.action == "block_guests" and d.get("trust_status") == "guest":
            upsert_device_rule(d["mac"], {**d, "is_blocked": True})
            affected += 1
        elif req.action == "pause_all":
            upsert_device_rule(d["mac"], {**d, "is_blocked": True})
            affected += 1
        elif req.action == "unblock_all":
            upsert_device_rule(
                d["mac"],
                {
                    "is_blocked": False,
                    "download_limit_kbps": 0,
                    "upload_limit_kbps": 0,
                    "qos_tier": "normal",
                    "blocked_domains": [],
                    "blocked_categories": [],
                    "blocked_ports": [],
                    "schedule": {},
                    "expires_at": None,
                },
            )
            affected += 1

    ok, msg = await control_engine.sync_all_rules()
    log_event("warn" if req.action == "pause_all" else "info", "bulk", f"Bulk action '{req.action}' applied to {affected} nodes")
    return {"ok": True, "affected": affected, "enforced": ok, "engine_message": msg}


@app.get("/api/logs")
async def list_logs(_: dict = Depends(require_auth)):
    return {"logs": get_logs(100)}


@app.get("/api/router/config")
async def get_router(_: dict = Depends(require_auth)):
    cfg = get_router_config()
    cfg["password"] = "••••••" if cfg.get("password") else ""
    return cfg


@app.post("/api/router/config")
async def update_router(req: RouterConfigRequest, _: dict = Depends(require_auth)):
    existing = get_router_config()
    pwd = req.password if req.password and req.password != "••••••" else existing.get("password", "")
    save_router_config({**req.model_dump(), "password": pwd})
    log_event("info", "router", f"Router adapter config updated ({req.adapter_type})")
    return {"ok": True}


@app.post("/api/router/test")
async def test_router(req: RouterConfigRequest, _: dict = Depends(require_auth)):
    existing = get_router_config()
    pwd = req.password if req.password and req.password != "••••••" else existing.get("password", "")
    adapter = OpenWrtSSHAdapter(req.host, req.port, req.username, pwd)
    ok, msg = await adapter.test_connection()
    return {"ok": ok, "message": msg}


@app.websocket("/ws/telemetry")
async def ws_telemetry(websocket: WebSocket):
    token = websocket.cookies.get(COOKIE_NAME) or websocket.query_params.get("token")
    if not token or not decode_token(token):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    ws_clients.add(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_clients.discard(websocket)
    except Exception:
        ws_clients.discard(websocket)


# Serve built React PWA frontend
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        target = FRONTEND_DIST / full_path
        if full_path and target.exists() and target.is_file():
            return FileResponse(str(target))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
else:
    @app.get("/")
    async def root_fallback():
        return JSONResponse({"message": "NetPulse HUD Backend Running. Build frontend/dist to view UI."})

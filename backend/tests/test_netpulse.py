import datetime
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import config
import database
from engine.control import build_pf_and_dnctl_rules, is_schedule_active
from engine.oui import infer_device_type, lookup_vendor
from main import app


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "SECRET_PATH", tmp_path / ".secret")
    monkeypatch.setattr(config, "PIN_PATH", tmp_path / ".pin")
    database.init_db()


def test_oui_and_device_inference():
    assert lookup_vendor("00:03:93:11:22:33") == "Apple"
    assert lookup_vendor("02:11:22:33:44:55") == "Private / Randomized MAC"
    assert infer_device_type("192.168.1.1", "192.168.1.1", "", "TP-Link", [])[0] == "router"
    assert infer_device_type("192.168.1.42", "192.168.1.1", "johns-iphone", "Apple", [62078])[0] == "smartphone"


def test_schedule_and_pf_dnctl_generation():
    dt_night = datetime.datetime(2026, 12, 6, 23, 30)
    dt_day = datetime.datetime(2026, 12, 6, 14, 0)
    sched = {"enabled": True, "start": "23:00", "end": "07:00", "action": "block"}
    assert is_schedule_active(sched, dt_night) is True
    assert is_schedule_active(sched, dt_day) is False

    devices = [
        {
            "ip": "192.168.1.10",
            "is_blocked": True,
            "download_limit_kbps": 0,
            "upload_limit_kbps": 0,
            "qos_tier": "normal",
            "blocked_ports": [],
            "blocked_domains": [],
            "blocked_categories": [],
            "schedule": {},
        },
        {
            "ip": "192.168.1.20",
            "is_blocked": False,
            "download_limit_kbps": 5000,
            "upload_limit_kbps": 1000,
            "qos_tier": "normal",
            "blocked_ports": [22, 445],
            "blocked_domains": [],
            "blocked_categories": [],
            "schedule": {},
        },
    ]
    dnctl_cmds, pf_text = build_pf_and_dnctl_rules(devices, lan_ip="192.168.1.5", resolve_dns=False)
    assert "block drop quick from 192.168.1.10 to any" in pf_text
    assert "block drop quick proto { tcp, udp } from 192.168.1.20 to any port { 22, 445 }" in pf_text
    assert ["dnctl", "pipe", "100", "config", "bw", "5000Kbit/s"] in dnctl_cmds
    assert ["dnctl", "pipe", "101", "config", "bw", "1000Kbit/s"] in dnctl_cmds


def test_auth_and_device_control_api():
    client = TestClient(app)

    # Unauthenticated access rejected
    assert client.get("/api/devices").status_code == 401

    # Wrong PIN rejected
    assert client.post("/api/auth/login", json={"pin": "0000"}).status_code == 401

    # Default PIN 1337 succeeds
    res = client.post("/api/auth/login", json={"pin": "1337"})
    assert res.status_code == 200
    token = res.json()["token"]

    # Insert a device and test control + metadata endpoints
    database.upsert_device(
        {
            "ip": "192.168.1.55",
            "mac": "AA:BB:CC:DD:EE:FF",
            "hostname": "test-phone",
            "vendor": "Apple",
            "device_type": "smartphone",
            "open_ports": [62078],
            "services": ["Apple-Lockdown"],
            "latency_ms": 4.2,
        }
    )

    devs = client.get("/api/devices").json()["devices"]
    assert len(devs) == 1
    assert devs[0]["mac"] == "AA:BB:CC:DD:EE:FF"

    meta = client.patch("/api/devices/AA:BB:CC:DD:EE:FF", json={"nickname": "My iPhone", "trust_status": "guest"})
    assert meta.status_code == 200
    assert meta.json()["device"]["nickname"] == "My iPhone"

    ctrl = client.post(
        "/api/devices/AA:BB:CC:DD:EE:FF/control",
        json={
            "is_blocked": False,
            "download_limit_kbps": 2000,
            "upload_limit_kbps": 1000,
            "qos_tier": "low",
            "blocked_domains": ["tiktok.com"],
            "blocked_categories": ["social"],
            "blocked_ports": [445],
            "schedule": {"enabled": True, "start": "23:00", "end": "07:00"},
            "timer_minutes": 60,
        },
    )
    assert ctrl.status_code == 200
    updated = ctrl.json()["device"]
    assert updated["download_limit_kbps"] == 2000
    assert updated["expires_at"] is not None

    # WebSocket telemetry connection works with token
    with client.websocket_connect(f"/ws/telemetry?token={token}") as ws:
        assert ws is not None

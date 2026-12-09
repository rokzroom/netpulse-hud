import json
import sqlite3
import time
from contextlib import contextmanager
from typing import Any, Dict, List, Optional

from config import DB_PATH


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS devices (
                mac TEXT PRIMARY KEY,
                ip TEXT NOT NULL,
                hostname TEXT DEFAULT '',
                vendor TEXT DEFAULT 'Unknown',
                device_type TEXT DEFAULT 'unknown',
                nickname TEXT DEFAULT '',
                tags TEXT DEFAULT '[]',
                open_ports TEXT DEFAULT '[]',
                services TEXT DEFAULT '[]',
                latency_ms REAL DEFAULT NULL,
                first_seen INTEGER NOT NULL,
                last_seen INTEGER NOT NULL,
                is_online INTEGER DEFAULT 1,
                trust_status TEXT DEFAULT 'trusted'
            );

            CREATE TABLE IF NOT EXISTS device_rules (
                mac TEXT PRIMARY KEY,
                is_blocked INTEGER DEFAULT 0,
                download_limit_kbps INTEGER DEFAULT 0,
                upload_limit_kbps INTEGER DEFAULT 0,
                qos_tier TEXT DEFAULT 'normal',
                blocked_domains TEXT DEFAULT '[]',
                blocked_categories TEXT DEFAULT '[]',
                blocked_ports TEXT DEFAULT '[]',
                schedule_json TEXT DEFAULT '{}',
                expires_at INTEGER DEFAULT NULL,
                updated_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS traffic_samples (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mac TEXT NOT NULL,
                ts INTEGER NOT NULL,
                rx_bps INTEGER DEFAULT 0,
                tx_bps INTEGER DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_traffic_mac_ts ON traffic_samples(mac, ts);

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts INTEGER NOT NULL,
                level TEXT NOT NULL,
                category TEXT NOT NULL,
                mac TEXT DEFAULT '',
                message TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS router_config (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                enabled INTEGER DEFAULT 0,
                adapter_type TEXT DEFAULT 'openwrt_ssh',
                host TEXT DEFAULT '',
                port INTEGER DEFAULT 22,
                username TEXT DEFAULT 'root',
                password TEXT DEFAULT ''
            );
            """
        )


@contextmanager
def get_conn():
    conn = sqlite3.connect(str(DB_PATH), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def log_event(level: str, category: str, message: str, mac: str = "") -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO audit_logs (ts, level, category, mac, message) VALUES (?, ?, ?, ?, ?)",
            (int(time.time()), level, category, mac, message),
        )
        conn.execute(
            "DELETE FROM audit_logs WHERE id NOT IN (SELECT id FROM audit_logs ORDER BY id DESC LIMIT 500)"
        )


def upsert_device(device: Dict[str, Any]) -> None:
    now = int(time.time())
    mac = device["mac"].upper()
    is_new = False
    with get_conn() as conn:
        existing = conn.execute("SELECT mac FROM devices WHERE mac = ?", (mac,)).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE devices SET
                    ip = ?,
                    hostname = CASE WHEN ? != '' THEN ? ELSE hostname END,
                    vendor = CASE WHEN ? != 'Unknown' THEN ? ELSE vendor END,
                    device_type = CASE WHEN device_type = 'unknown' THEN ? ELSE device_type END,
                    open_ports = ?,
                    services = ?,
                    latency_ms = ?,
                    last_seen = ?,
                    is_online = 1
                WHERE mac = ?
                """,
                (
                    device["ip"],
                    device.get("hostname", ""),
                    device.get("hostname", ""),
                    device.get("vendor", "Unknown"),
                    device.get("vendor", "Unknown"),
                    device.get("device_type", "unknown"),
                    json.dumps(device.get("open_ports", [])),
                    json.dumps(device.get("services", [])),
                    device.get("latency_ms"),
                    now,
                    mac,
                ),
            )
        else:
            conn.execute(
                """
                INSERT INTO devices (
                    mac, ip, hostname, vendor, device_type, open_ports, services,
                    latency_ms, first_seen, last_seen, is_online, trust_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 'trusted')
                """,
                (
                    mac,
                    device["ip"],
                    device.get("hostname", ""),
                    device.get("vendor", "Unknown"),
                    device.get("device_type", "unknown"),
                    json.dumps(device.get("open_ports", [])),
                    json.dumps(device.get("services", [])),
                    device.get("latency_ms"),
                    now,
                    now,
                ),
            )
            is_new = True
    if is_new:
        log_event("info", "discovery", f"New device joined: {device['ip']} ({mac})", mac)


def mark_offline_except(online_macs: List[str]) -> None:
    upper_macs = [m.upper() for m in online_macs]
    with get_conn() as conn:
        if not upper_macs:
            conn.execute("UPDATE devices SET is_online = 0")
            return
        placeholders = ",".join("?" for _ in upper_macs)
        conn.execute(
            f"UPDATE devices SET is_online = 0 WHERE mac NOT IN ({placeholders})",
            upper_macs,
        )


def get_all_devices() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT d.*, r.is_blocked, r.download_limit_kbps, r.upload_limit_kbps,
                   r.qos_tier, r.blocked_domains, r.blocked_categories,
                   r.blocked_ports, r.schedule_json, r.expires_at
            FROM devices d
            LEFT JOIN device_rules r ON d.mac = r.mac
            ORDER BY d.is_online DESC, d.last_seen DESC
            """
        ).fetchall()

    result = []
    for row in rows:
        d = dict(row)
        d["tags"] = json.loads(d.get("tags") or "[]")
        d["open_ports"] = json.loads(d.get("open_ports") or "[]")
        d["services"] = json.loads(d.get("services") or "[]")
        d["is_online"] = bool(d.get("is_online"))
        d["is_blocked"] = bool(d.get("is_blocked") or 0)
        d["download_limit_kbps"] = d.get("download_limit_kbps") or 0
        d["upload_limit_kbps"] = d.get("upload_limit_kbps") or 0
        d["qos_tier"] = d.get("qos_tier") or "normal"
        d["blocked_domains"] = json.loads(d.get("blocked_domains") or "[]")
        d["blocked_categories"] = json.loads(d.get("blocked_categories") or "[]")
        d["blocked_ports"] = json.loads(d.get("blocked_ports") or "[]")
        d["schedule"] = json.loads(d.pop("schedule_json", None) or "{}")
        result.append(d)
    return result


def get_device(mac: str) -> Optional[Dict[str, Any]]:
    mac = mac.upper()
    for d in get_all_devices():
        if d["mac"] == mac:
            return d
    return None


def update_device_meta(
    mac: str,
    nickname: Optional[str] = None,
    device_type: Optional[str] = None,
    tags: Optional[List[str]] = None,
    trust_status: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    mac = mac.upper()
    with get_conn() as conn:
        row = conn.execute("SELECT mac FROM devices WHERE mac = ?", (mac,)).fetchone()
        if not row:
            return None
        if nickname is not None:
            conn.execute("UPDATE devices SET nickname = ? WHERE mac = ?", (nickname, mac))
        if device_type is not None:
            conn.execute("UPDATE devices SET device_type = ? WHERE mac = ?", (device_type, mac))
        if tags is not None:
            conn.execute("UPDATE devices SET tags = ? WHERE mac = ?", (json.dumps(tags), mac))
        if trust_status is not None:
            conn.execute("UPDATE devices SET trust_status = ? WHERE mac = ?", (trust_status, mac))
    return get_device(mac)


def upsert_device_rule(mac: str, rule: Dict[str, Any]) -> Dict[str, Any]:
    mac = mac.upper()
    now = int(time.time())
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO device_rules (
                mac, is_blocked, download_limit_kbps, upload_limit_kbps,
                qos_tier, blocked_domains, blocked_categories, blocked_ports,
                schedule_json, expires_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(mac) DO UPDATE SET
                is_blocked = excluded.is_blocked,
                download_limit_kbps = excluded.download_limit_kbps,
                upload_limit_kbps = excluded.upload_limit_kbps,
                qos_tier = excluded.qos_tier,
                blocked_domains = excluded.blocked_domains,
                blocked_categories = excluded.blocked_categories,
                blocked_ports = excluded.blocked_ports,
                schedule_json = excluded.schedule_json,
                expires_at = excluded.expires_at,
                updated_at = excluded.updated_at
            """,
            (
                mac,
                1 if rule.get("is_blocked") else 0,
                int(rule.get("download_limit_kbps") or 0),
                int(rule.get("upload_limit_kbps") or 0),
                rule.get("qos_tier", "normal"),
                json.dumps(rule.get("blocked_domains", [])),
                json.dumps(rule.get("blocked_categories", [])),
                json.dumps(rule.get("blocked_ports", [])),
                json.dumps(rule.get("schedule", {})),
                rule.get("expires_at"),
                now,
            ),
        )
    return get_device(mac) or {}


def record_traffic_sample(mac: str, rx_bps: int, tx_bps: int) -> None:
    mac = mac.upper()
    now = int(time.time())
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO traffic_samples (mac, ts, rx_bps, tx_bps) VALUES (?, ?, ?, ?)",
            (mac, now, rx_bps, tx_bps),
        )
        cutoff = now - 3600
        conn.execute("DELETE FROM traffic_samples WHERE ts < ?", (cutoff,))


def get_logs(limit: int = 100) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def get_router_config() -> Dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM router_config WHERE id = 1").fetchone()
    if not row:
        return {
            "enabled": False,
            "adapter_type": "openwrt_ssh",
            "host": "",
            "port": 22,
            "username": "root",
            "password": "",
        }
    d = dict(row)
    d["enabled"] = bool(d["enabled"])
    return d


def save_router_config(cfg: Dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO router_config (id, enabled, adapter_type, host, port, username, password)
            VALUES (1, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                enabled = excluded.enabled,
                adapter_type = excluded.adapter_type,
                host = excluded.host,
                port = excluded.port,
                username = excluded.username,
                password = excluded.password
            """,
            (
                1 if cfg.get("enabled") else 0,
                cfg.get("adapter_type", "openwrt_ssh"),
                cfg.get("host", ""),
                int(cfg.get("port", 22)),
                cfg.get("username", "root"),
                cfg.get("password", ""),
            ),
        )

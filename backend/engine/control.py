"""Hybrid macOS Connection Control Engine (pfctl + dnctl dummynet + ARP + Schedules)."""

import asyncio
import datetime
import socket
import subprocess
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from config import is_root
from database import get_all_devices, get_router_config, log_event, upsert_device_rule
from engine.router_adapter import OpenWrtSSHAdapter

CATEGORY_DOMAINS: Dict[str, List[str]] = {
    "social": [
        "instagram.com", "www.instagram.com", "facebook.com", "www.facebook.com",
        "tiktok.com", "www.tiktok.com", "x.com", "twitter.com", "snapchat.com", "reddit.com",
    ],
    "gaming": [
        "steampowered.com", "store.steampowered.com", "epicgames.com", "roblox.com",
        "riotgames.com", "twitch.tv", "discord.com",
    ],
    "streaming": [
        "youtube.com", "www.youtube.com", "netflix.com", "www.netflix.com",
        "hulu.com", "disneyplus.com", "primevideo.com",
    ],
    "ads": [
        "doubleclick.net", "googlesyndication.com", "adservice.google.com",
        "ads.facebook.com", "analytics.tiktok.com",
    ],
}

QOS_CAP_KBPS = {
    "high": 0,       # Unlimited
    "normal": 0,     # Unlimited
    "low": 2000,     # 2 Mbps soft cap when QoS is low and no explicit limit
    "quarantine": 128,  # 128 Kbps strict quarantine
}

PF_ANCHOR = "com.netpulse"


def is_schedule_active(schedule: Dict[str, Any], now_dt: Optional[datetime.datetime] = None) -> bool:
    """Return True if a recurring daily HH:MM-HH:MM block/limit window is currently active."""
    if not schedule or not schedule.get("enabled"):
        return False
    start_str = schedule.get("start", "23:00")
    end_str = schedule.get("end", "07:00")
    try:
        sh, sm = map(int, start_str.split(":"))
        eh, em = map(int, end_str.split(":"))
    except Exception:
        return False

    now = now_dt or datetime.datetime.now()
    cur_mins = now.hour * 60 + now.minute
    start_mins = sh * 60 + sm
    end_mins = eh * 60 + em

    if start_mins <= end_mins:
        return start_mins <= cur_mins < end_mins
    # Overnight window (e.g. 23:00 to 07:00)
    return cur_mins >= start_mins or cur_mins < end_mins


def resolve_domains_to_ips(domains: List[str]) -> List[str]:
    ips: List[str] = []
    for dom in domains:
        dom = dom.strip()
        if not dom:
            continue
        try:
            _, _, addrlist = socket.gethostbyname_ex(dom)
            for addr in addrlist:
                if addr not in ips:
                    ips.append(addr)
        except Exception:
            pass
    return ips


def build_pf_and_dnctl_rules(
    devices: List[Dict[str, Any]],
    lan_ip: str,
    resolve_dns: bool = True,
) -> Tuple[List[List[str]], str]:
    """Generate deterministic `dnctl` commands and `pf` anchor ruleset for all active rules."""
    dnctl_cmds: List[List[str]] = []
    pf_lines: List[str] = [
        "# NetPulse HUD Managed Rules",
    ]
    pipe_id = 100

    for dev in devices:
        ip = dev.get("ip")
        if not ip or ip == lan_ip:
            continue

        is_blocked = bool(dev.get("is_blocked"))
        sched = dev.get("schedule") or {}
        if is_schedule_active(sched):
            if sched.get("action", "block") == "block":
                is_blocked = True

        if is_blocked:
            pf_lines.append(f"block drop quick from {ip} to any")
            pf_lines.append(f"block drop quick from any to {ip}")
            continue

        # Blocked ports
        blocked_ports = [int(p) for p in dev.get("blocked_ports", []) if str(p).isdigit()]
        if blocked_ports:
            port_list = ", ".join(str(p) for p in blocked_ports)
            pf_lines.append(f"block drop quick proto {{ tcp, udp }} from {ip} to any port {{ {port_list} }}")

        # Blocked domains + categories
        domains = list(dev.get("blocked_domains", []))
        for cat in dev.get("blocked_categories", []):
            domains.extend(CATEGORY_DOMAINS.get(cat, []))
        if domains and resolve_dns:
            target_ips = resolve_domains_to_ips(list(set(domains)))
            if target_ips:
                tbl = f"<np_blk_{ip.replace('.', '_')}>"
                pf_lines.append(f"table {tbl} {{ {', '.join(target_ips)} }}")
                pf_lines.append(f"block drop quick from {ip} to {tbl}")

        # Bandwidth limits (explicit or QoS tier fallback)
        qos = dev.get("qos_tier", "normal")
        dl_kbps = int(dev.get("download_limit_kbps") or 0)
        ul_kbps = int(dev.get("upload_limit_kbps") or 0)
        if dl_kbps == 0 and QOS_CAP_KBPS.get(qos, 0) > 0:
            dl_kbps = QOS_CAP_KBPS[qos]
        if ul_kbps == 0 and QOS_CAP_KBPS.get(qos, 0) > 0:
            ul_kbps = QOS_CAP_KBPS[qos]

        if dl_kbps > 0:
            dl_pipe = pipe_id
            pipe_id += 1
            dnctl_cmds.append(["dnctl", "pipe", str(dl_pipe), "config", "bw", f"{dl_kbps}Kbit/s"])
            pf_lines.append(f"dummynet out to {ip} pipe {dl_pipe}")

        if ul_kbps > 0:
            ul_pipe = pipe_id
            pipe_id += 1
            dnctl_cmds.append(["dnctl", "pipe", str(ul_pipe), "config", "bw", f"{ul_kbps}Kbit/s"])
            pf_lines.append(f"dummynet in from {ip} pipe {ul_pipe}")

    return dnctl_cmds, "\n".join(pf_lines) + "\n"


class ControlEngine:
    def __init__(self) -> None:
        self._arp_stop = threading.Event()
        self._arp_thread: Optional[threading.Thread] = None
        self._active_targets: List[Tuple[str, str]] = []
        self._gateway_ip: Optional[str] = None
        self._gateway_mac: Optional[str] = None
        self._iface: str = "en0"
        self._lan_ip: str = "127.0.0.1"

    def update_network_context(self, net_info: Dict[str, Any]) -> None:
        self._iface = net_info.get("interface", "en0")
        self._lan_ip = net_info.get("lan_ip", "127.0.0.1")
        self._gateway_ip = net_info.get("gateway")

    def _run_sync(self, devices: List[Dict[str, Any]]) -> Tuple[bool, str]:
        if not is_root():
            return False, "Monitor-only mode (non-root): rule saved to DB; run with sudo for live packet enforcement"

        dnctl_cmds, pf_ruleset = build_pf_and_dnctl_rules(devices, self._lan_ip)

        try:
            subprocess.run(["sysctl", "-w", "net.inet.ip.forwarding=1"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["dnctl", "-q", "flush"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for cmd in dnctl_cmds:
                subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            subprocess.run(
                ["pfctl", "-a", PF_ANCHOR, "-f", "-"],
                input=pf_ruleset,
                text=True,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            subprocess.run(["pfctl", "-e"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._sync_arp_targets(devices)
            return True, f"Enforced {len(dnctl_cmds)} dummynet pipes & pf anchor rules"
        except Exception as exc:
            return False, str(exc)

    def _sync_arp_targets(self, devices: List[Dict[str, Any]]) -> None:
        targets: List[Tuple[str, str]] = []
        gw = self._gateway_ip
        for d in devices:
            ip = d.get("ip")
            mac = d.get("mac")
            if not ip or not mac or ip == self._lan_ip or ip == gw:
                continue
            has_rule = (
                d.get("is_blocked")
                or (d.get("download_limit_kbps") or 0) > 0
                or (d.get("upload_limit_kbps") or 0) > 0
                or bool(d.get("blocked_ports"))
                or bool(d.get("blocked_domains"))
                or bool(d.get("blocked_categories"))
                or d.get("qos_tier") in ("low", "quarantine")
                or is_schedule_active(d.get("schedule") or {})
            )
            if has_rule and d.get("is_online"):
                targets.append((ip, mac))
                if ip == gw:
                    self._gateway_mac = mac
            elif ip == gw:
                self._gateway_mac = mac

        self._active_targets = targets
        if targets and (self._arp_thread is None or not self._arp_thread.is_alive()):
            self._arp_stop.clear()
            self._arp_thread = threading.Thread(target=self._arp_loop, daemon=True)
            self._arp_thread.start()
        elif not targets and self._arp_thread and self._arp_thread.is_alive():
            self._arp_stop.set()

    def _arp_loop(self) -> None:
        try:
            from scapy.all import ARP, sendp, Ether, getmacbyip  # type: ignore
        except Exception:
            return

        gw_ip = self._gateway_ip
        if not gw_ip:
            return
        gw_mac = self._gateway_mac or getmacbyip(gw_ip)
        if not gw_mac:
            return

        while not self._arp_stop.is_set() and self._active_targets:
            for target_ip, target_mac in list(self._active_targets):
                try:
                    # Tell target we are the gateway, and tell gateway we are target
                    pkt1 = Ether(dst=target_mac) / ARP(op=2, pdst=target_ip, hwdst=target_mac, psrc=gw_ip)
                    pkt2 = Ether(dst=gw_mac) / ARP(op=2, pdst=gw_ip, hwdst=gw_mac, psrc=target_ip)
                    sendp([pkt1, pkt2], iface=self._iface, verbose=False)
                except Exception:
                    pass
            self._arp_stop.wait(2.0)

    async def sync_all_rules(self) -> Tuple[bool, str]:
        devices = get_all_devices()
        ok, msg = await asyncio.get_running_loop().run_in_executor(None, self._run_sync, devices)

        # Also push to Router Adapter if configured
        rcfg = get_router_config()
        if rcfg.get("enabled") and rcfg.get("host"):
            adapter = OpenWrtSSHAdapter(
                host=rcfg["host"],
                port=rcfg.get("port", 22),
                username=rcfg.get("username", "root"),
                password=rcfg.get("password", ""),
            )
            for d in devices:
                if d.get("is_blocked") or d.get("blocked_ports"):
                    await adapter.apply_device_rule(d["ip"], d["mac"], d)
        return ok, msg

    async def process_timers_and_schedules(self) -> None:
        """Expire temporary timers and re-sync if any rules changed."""
        now = int(time.time())
        changed = False
        for d in get_all_devices():
            exp = d.get("expires_at")
            if exp and now >= exp:
                upsert_device_rule(
                    d["mac"],
                    {
                        "is_blocked": False,
                        "download_limit_kbps": 0,
                        "upload_limit_kbps": 0,
                        "qos_tier": "normal",
                        "blocked_domains": d.get("blocked_domains", []),
                        "blocked_categories": d.get("blocked_categories", []),
                        "blocked_ports": d.get("blocked_ports", []),
                        "schedule": d.get("schedule", {}),
                        "expires_at": None,
                    },
                )
                log_event("info", "timer", f"Timer expired — restored normal access for {d['ip']}", d["mac"])
                changed = True
        if changed:
            await self.sync_all_rules()

    def cleanup(self) -> None:
        self._arp_stop.set()
        if not is_root():
            return
        try:
            subprocess.run(["pfctl", "-a", PF_ANCHOR, "-F", "all"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["dnctl", "-q", "flush"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["sysctl", "-w", "net.inet.ip.forwarding=0"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

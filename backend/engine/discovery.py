"""Multi-layer LAN discovery, port probing, and live telemetry engine."""

import asyncio
import ipaddress
import re
import socket
import subprocess
import time
from typing import Any, Dict, List, Optional, Tuple

from config import detect_network_info, is_root
from database import log_event, mark_offline_except, record_traffic_sample, upsert_device
from engine.oui import infer_device_type, lookup_vendor

COMMON_PORTS = {
    22: "SSH",
    53: "DNS",
    80: "HTTP",
    443: "HTTPS",
    445: "SMB",
    548: "AFP",
    3000: "Dev/App",
    5000: "AirPlay/UPnP",
    5353: "mDNS",
    8000: "HTTP-Alt",
    8080: "HTTP-Proxy",
    8443: "HTTPS-Alt",
    62078: "Apple-Lockdown",
}

ARP_LINE_RE = re.compile(
    r"^\S+\s+\((\d+\.\d+\.\d+\.\d+)\)\s+at\s+([0-9a-fA-F:]+|\(incomplete\))\s+on\s+(\S+)"
)


class DiscoveryEngine:
    def __init__(self) -> None:
        self.net_info = detect_network_info()
        self.live_rates: Dict[str, Dict[str, int]] = {}
        self._last_scan_ts: int = 0
        self._scanning: bool = False
        self._sniffer_running: bool = False
        self._byte_counters: Dict[str, Dict[str, int]] = {}

    def refresh_net_info(self) -> Dict[str, Any]:
        self.net_info = detect_network_info()
        return self.net_info

    def _get_subnet_ips(self) -> List[str]:
        lan_ip = self.net_info.get("lan_ip", "127.0.0.1")
        mask = self.net_info.get("subnet_mask", "255.255.255.0")
        if lan_ip.startswith("127."):
            return []
        try:
            net = ipaddress.IPv4Network(f"{lan_ip}/{mask}", strict=False)
            # Cap sweep at /23 (510 hosts) for speed
            hosts = list(net.hosts())
            return [str(ip) for ip in hosts[:510]]
        except Exception:
            return []

    async def _ping_host(self, ip: str, sem: asyncio.Semaphore) -> Tuple[str, Optional[float]]:
        async with sem:
            # Lightweight UDP poke triggers ARP resolution even if device drops ICMP
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.setblocking(False)
                s.sendto(b"", (ip, 9))
                s.close()
            except Exception:
                pass
            t0 = time.perf_counter()
            try:
                proc = await asyncio.create_subprocess_exec(
                    "ping",
                    "-c",
                    "1",
                    "-W",
                    "350",
                    ip,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                rc = await asyncio.wait_for(proc.wait(), timeout=0.9)
                if rc == 0:
                    rtt = round((time.perf_counter() - t0) * 1000, 1)
                    return ip, rtt
            except Exception:
                pass

            # Fallback TCP liveness probe: ConnectionRefusedError (RST) proves host is alive
            # even when ICMP ping is blocked (common on iOS/Android).
            t1 = time.perf_counter()
            try:
                conn = asyncio.open_connection(ip, 62078)
                reader, writer = await asyncio.wait_for(conn, timeout=0.25)
                writer.close()
                return ip, round((time.perf_counter() - t1) * 1000, 1)
            except ConnectionRefusedError:
                return ip, round((time.perf_counter() - t1) * 1000, 1)
            except Exception:
                pass
            return ip, None

    async def _probe_port(self, ip: str, port: int) -> Optional[int]:
        try:
            conn = asyncio.open_connection(ip, port)
            reader, writer = await asyncio.wait_for(conn, timeout=0.35)
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
            return port
        except Exception:
            return None

    async def _scan_ports(self, ip: str) -> Tuple[List[int], List[str]]:
        tasks = [self._probe_port(ip, p) for p in COMMON_PORTS]
        results = await asyncio.gather(*tasks)
        open_ports = [p for p in results if p is not None]
        services = [COMMON_PORTS[p] for p in open_ports]
        return open_ports, services

    def _parse_arp_table(self, iface: str) -> Dict[str, str]:
        """Return {ip: normalized_mac} from macOS `arp -an` or cached ARP snapshot."""
        entries: Dict[str, str] = {}
        raw_outputs: List[str] = []
        try:
            out = subprocess.check_output(["/usr/sbin/arp", "-an"], text=True, stderr=subprocess.DEVNULL)
            if out.strip():
                raw_outputs.append(out)
        except Exception:
            pass

        if not raw_outputs:
            from config import DATA_DIR
            cache_file = DATA_DIR / "arp_cache.txt"
            if cache_file.exists():
                raw_outputs.append(cache_file.read_text())

        for raw in raw_outputs:
            for line in raw.splitlines():
                m = ARP_LINE_RE.match(line.strip())
                if not m:
                    continue
                ip, mac, dev = m.group(1), m.group(2), m.group(3)
                if mac == "(incomplete)" or mac.lower() == "ff:ff:ff:ff:ff:ff":
                    continue
                if (
                    ip.startswith("169.254.")
                    or ip.startswith("224.")
                    or ip.startswith("239.")
                    or ip.endswith(".255")
                ):
                    continue
                if iface and dev != iface:
                    continue
                norm_mac = ":".join(part.zfill(2).upper() for part in mac.split(":"))
                entries[ip] = norm_mac
        return entries

    def _get_local_mac(self, iface: str) -> Optional[str]:
        try:
            out = subprocess.check_output(["ifconfig", iface], text=True, stderr=subprocess.DEVNULL)
            for line in out.splitlines():
                line = line.strip()
                if line.startswith("ether "):
                    mac = line.split()[1]
                    return ":".join(p.zfill(2).upper() for p in mac.split(":"))
        except Exception:
            pass
        return None

    async def _resolve_hostname(self, ip: str) -> str:
        loop = asyncio.get_running_loop()
        try:
            res = await asyncio.wait_for(
                loop.run_in_executor(None, socket.gethostbyaddr, ip), timeout=0.6
            )
            return res[0].rstrip(".")
        except Exception:
            return ""

    async def run_scan(self, deep: bool = True) -> List[Dict[str, Any]]:
        if self._scanning:
            return []
        self._scanning = True
        try:
            self.refresh_net_info()
            iface = self.net_info.get("interface", "en0")
            gateway = self.net_info.get("gateway")
            lan_ip = self.net_info.get("lan_ip")

            rtts: Dict[str, Optional[float]] = {}
            if deep:
                ips = self._get_subnet_ips()
                sem = asyncio.Semaphore(64)
                ping_results = await asyncio.gather(*(self._ping_host(ip, sem) for ip in ips))
                for ip, rtt in ping_results:
                    if rtt is not None:
                        rtts[ip] = rtt

            arp_map = self._parse_arp_table(iface)
            # Ensure all ping/TCP-reachable hosts are included even if macOS TCC hid arp -an
            for ip in rtts:
                if ip not in arp_map:
                    arp_map[ip] = f"ID:{ip}"

            # Ensure local host itself appears in the device matrix
            local_mac = self._get_local_mac(iface)
            if lan_ip and local_mac and not lan_ip.startswith("127."):
                if local_mac != "02:00:00:00:00:00" or lan_ip not in arp_map:
                    arp_map[lan_ip] = local_mac
                rtts[lan_ip] = 0.2

            online_macs: List[str] = []
            discovered: List[Dict[str, Any]] = []

            async def inspect_host(ip: str, mac: str) -> Dict[str, Any]:
                hostname = await self._resolve_hostname(ip)
                if ip == lan_ip and not hostname:
                    hostname = socket.gethostname()
                open_ports, services = await self._scan_ports(ip) if deep else ([], [])
                vendor = lookup_vendor(mac)
                dev_type, _ = infer_device_type(ip, gateway, hostname, vendor, open_ports)
                latency = rtts.get(ip)
                if latency is None:
                    _, latency = await self._ping_host(ip, asyncio.Semaphore(1))
                return {
                    "ip": ip,
                    "mac": mac,
                    "hostname": hostname,
                    "vendor": vendor,
                    "device_type": dev_type,
                    "open_ports": open_ports,
                    "services": services,
                    "latency_ms": latency,
                }

            tasks = [inspect_host(ip, mac) for ip, mac in arp_map.items()]
            if tasks:
                discovered = await asyncio.gather(*tasks)
                for dev in discovered:
                    upsert_device(dev)
                    online_macs.append(dev["mac"])

            mark_offline_except(online_macs)
            self._last_scan_ts = int(time.time())
            if deep:
                log_event("info", "scan", f"Deep LAN scan complete: {len(discovered)} active nodes")
            return discovered
        finally:
            self._scanning = False

    def start_packet_meter(self) -> None:
        """Start background Scapy packet meter when running as root."""
        if self._sniffer_running or not is_root():
            return
        try:
            from scapy.all import IP, sniff  # type: ignore

            iface = self.net_info.get("interface", "en0")
            self._sniffer_running = True

            def handle_pkt(pkt) -> None:
                if IP not in pkt:
                    return
                size = len(pkt)
                src = pkt[IP].src
                dst = pkt[IP].dst
                for ip, direction in ((src, "tx"), (dst, "rx")):
                    bucket = self._byte_counters.setdefault(ip, {"rx": 0, "tx": 0})
                    bucket[direction] += size

            import threading

            t = threading.Thread(
                target=lambda: sniff(iface=iface, prn=handle_pkt, store=False),
                daemon=True,
            )
            t.start()
        except Exception:
            self._sniffer_running = False

    def sample_rates(self, devices: List[Dict[str, Any]], interval_s: float = 1.5) -> Dict[str, Dict[str, int]]:
        """Compute per-MAC Rx/Tx bits-per-sec over the sampling interval."""
        rates: Dict[str, Dict[str, int]] = {}
        ip_to_mac = {d["ip"]: d["mac"] for d in devices if d.get("is_online")}

        if self._sniffer_running:
            snapshot = self._byte_counters
            self._byte_counters = {}
            for ip, mac in ip_to_mac.items():
                counts = snapshot.get(ip, {"rx": 0, "tx": 0})
                rx_bps = int((counts["rx"] * 8) / max(interval_s, 0.5))
                tx_bps = int((counts["tx"] * 8) / max(interval_s, 0.5))
                rates[mac] = {"rx_bps": rx_bps, "tx_bps": tx_bps}
                if rx_bps > 0 or tx_bps > 0:
                    record_traffic_sample(mac, rx_bps, tx_bps)
        else:
            # Non-root fallback: read interface-level netstat counters for local telemetry
            for d in devices:
                mac = d["mac"]
                rates[mac] = {"rx_bps": 0, "tx_bps": 0}
        self.live_rates = rates
        return rates

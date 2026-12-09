"""Optional Router SSH/API Adapter for native gateway enforcement (e.g. OpenWrt)."""

from typing import Any, Dict, Tuple

import asyncssh


class RouterAdapter:
    async def test_connection(self) -> Tuple[bool, str]:
        raise NotImplementedError

    async def apply_device_rule(self, ip: str, mac: str, rule: Dict[str, Any]) -> Tuple[bool, str]:
        raise NotImplementedError


class OpenWrtSSHAdapter(RouterAdapter):
    def __init__(self, host: str, port: int = 22, username: str = "root", password: str = "") -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password

    async def _run_cmd(self, cmd: str) -> Tuple[int, str]:
        async with asyncssh.connect(
            self.host,
            port=self.port,
            username=self.username,
            password=self.password or None,
            known_hosts=None,
            connect_timeout=5,
        ) as conn:
            res = await conn.run(cmd, check=False)
            return res.exit_status or 0, (res.stdout or "") + (res.stderr or "")

    async def test_connection(self) -> Tuple[bool, str]:
        if not self.host:
            return False, "Router host is empty"
        try:
            code, out = await self._run_cmd("uname -a")
            if code == 0:
                return True, f"Connected: {out.strip()}"
            return False, f"SSH exited {code}: {out.strip()}"
        except Exception as exc:
            return False, str(exc)

    async def apply_device_rule(self, ip: str, mac: str, rule: Dict[str, Any]) -> Tuple[bool, str]:
        if not self.host:
            return False, "Router host not configured"
        mac_tag = mac.replace(":", "").lower()
        cmds = [
            f"iptables -D FORWARD -m mac --mac-source {mac} -j DROP 2>/dev/null || true",
            f"iptables -D FORWARD -s {ip} -j DROP 2>/dev/null || true",
        ]
        if rule.get("is_blocked"):
            cmds.append(f"iptables -I FORWARD 1 -m mac --mac-source {mac} -j DROP")

        # Port blocks
        for port in rule.get("blocked_ports", []):
            p = int(port)
            cmds.append(
                f"iptables -C FORWARD -s {ip} -p tcp --dport {p} -j DROP 2>/dev/null || "
                f"iptables -I FORWARD 1 -s {ip} -p tcp --dport {p} -j DROP"
            )

        try:
            code, out = await self._run_cmd(" ; ".join(cmds))
            return code == 0, out.strip() or f"Applied router rule for {mac_tag}"
        except Exception as exc:
            return False, str(exc)

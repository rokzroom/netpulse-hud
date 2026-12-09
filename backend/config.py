import hashlib
import os
import secrets
import socket
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "netpulse.db"
SECRET_PATH = DATA_DIR / ".netpulse_secret"
PIN_PATH = DATA_DIR / ".netpulse_pin"

DEFAULT_PORT = int(os.environ.get("NETPULSE_PORT", "8440"))
BIND_HOST = os.environ.get("NETPULSE_HOST", "0.0.0.0")
DEFAULT_PIN = os.environ.get("NETPULSE_PIN", "1337")


def get_jwt_secret() -> str:
    if SECRET_PATH.exists():
        return SECRET_PATH.read_text().strip()
    secret = secrets.token_hex(32)
    SECRET_PATH.write_text(secret)
    os.chmod(SECRET_PATH, 0o600)
    return secret


def hash_pin(pin: str) -> str:
    return hashlib.sha256(f"netpulse:{pin}".encode()).hexdigest()


def get_pin_hash() -> str:
    if PIN_PATH.exists():
        return PIN_PATH.read_text().strip()
    h = hash_pin(DEFAULT_PIN)
    PIN_PATH.write_text(h)
    os.chmod(PIN_PATH, 0o600)
    return h


def set_pin_hash(new_pin: str) -> None:
    h = hash_pin(new_pin)
    PIN_PATH.write_text(h)
    os.chmod(PIN_PATH, 0o600)


def is_root() -> bool:
    return os.geteuid() == 0


def detect_network_info() -> dict:
    """Detect active default interface, local LAN IP, and gateway IP on macOS."""
    iface = "en0"
    gateway = None
    lan_ip = "127.0.0.1"
    subnet_mask = "255.255.255.0"

    try:
        out = subprocess.check_output(
            ["route", "-n", "get", "default"], text=True, stderr=subprocess.DEVNULL
        )
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("interface:"):
                iface = line.split(":", 1)[1].strip()
            elif line.startswith("gateway:"):
                gateway = line.split(":", 1)[1].strip()
    except Exception:
        pass

    try:
        ip_out = subprocess.check_output(
            ["ipconfig", "getifaddr", iface], text=True, stderr=subprocess.DEVNULL
        ).strip()
        if ip_out:
            lan_ip = ip_out
    except Exception:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            lan_ip = s.getsockname()[0]
            s.close()
        except Exception:
            pass

    try:
        mask_out = subprocess.check_output(
            ["ipconfig", "getoption", iface, "subnet_mask"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        if mask_out:
            subnet_mask = mask_out
    except Exception:
        pass

    return {
        "interface": iface,
        "lan_ip": lan_ip,
        "gateway": gateway,
        "subnet_mask": subnet_mask,
        "is_root": is_root(),
    }

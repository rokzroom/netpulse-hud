"""Offline IEEE OUI vendor lookup & device type heuristics."""

from typing import Tuple

# Common OUI prefixes (normalized uppercase XX:XX:XX)
OUI_TABLE = {
    # Apple
    "00:03:93": "Apple", "00:0A:27": "Apple", "00:0A:95": "Apple", "00:11:24": "Apple",
    "00:14:51": "Apple", "00:16:CB": "Apple", "00:17:F2": "Apple", "00:19:E3": "Apple",
    "00:1B:63": "Apple", "00:1E:C2": "Apple", "00:21:E9": "Apple", "00:23:12": "Apple",
    "00:23:32": "Apple", "00:25:00": "Apple", "00:25:BC": "Apple", "00:26:BB": "Apple",
    "04:0C:CE": "Apple", "08:66:98": "Apple", "10:DD:B1": "Apple", "14:10:9F": "Apple",
    "18:AF:61": "Apple", "1C:AB:A7": "Apple", "20:C9:D0": "Apple", "24:A0:74": "Apple",
    "28:CF:E9": "Apple", "34:15:9E": "Apple", "38:C9:86": "Apple", "3C:15:C2": "Apple",
    "40:6C:8F": "Apple", "44:D8:84": "Apple", "48:60:BC": "Apple", "50:EA:D6": "Apple",
    "54:26:96": "Apple", "58:55:CA": "Apple", "5C:96:9D": "Apple", "60:03:08": "Apple",
    "64:A5:C3": "Apple", "68:5B:35": "Apple", "6C:40:08": "Apple", "70:56:81": "Apple",
    "74:E1:B6": "Apple", "78:31:C1": "Apple", "7C:D1:C3": "Apple", "80:E6:50": "Apple",
    "84:38:35": "Apple", "88:66:A5": "Apple", "8C:85:90": "Apple", "90:72:40": "Apple",
    "98:01:A7": "Apple", "9C:20:7B": "Apple", "A4:5E:60": "Apple", "A8:20:66": "Apple",
    "AC:BC:32": "Apple", "B0:34:95": "Apple", "B4:F0:AB": "Apple", "B8:E8:56": "Apple",
    "BC:52:B7": "Apple", "C0:CC:F8": "Apple", "C4:2C:03": "Apple", "C8:2A:14": "Apple",
    "CC:08:8D": "Apple", "D0:03:4B": "Apple", "D4:9A:20": "Apple", "D8:30:62": "Apple",
    "DC:2B:2A": "Apple", "E0:AC:CB": "Apple", "E4:CE:8F": "Apple", "E8:80:2E": "Apple",
    "EC:35:86": "Apple", "F0:18:98": "Apple", "F4:5C:89": "Apple", "F8:1E:DF": "Apple",
    "FC:25:3F": "Apple",
    # Samsung
    "00:07:AB": "Samsung", "00:12:47": "Samsung", "00:15:99": "Samsung", "00:16:32": "Samsung",
    "00:1D:25": "Samsung", "00:21:19": "Samsung", "00:24:54": "Samsung", "08:D4:2B": "Samsung",
    "10:1D:C0": "Samsung", "14:49:E0": "Samsung", "18:3A:2D": "Samsung", "1C:62:B8": "Samsung",
    "24:4B:81": "Samsung", "28:27:BF": "Samsung", "34:23:BA": "Samsung", "38:01:95": "Samsung",
    "48:44:F7": "Samsung", "50:01:BB": "Samsung", "54:88:0E": "Samsung", "5C:0A:5B": "Samsung",
    "64:B3:10": "Samsung", "70:F9:27": "Samsung", "78:47:1D": "Samsung", "84:25:DB": "Samsung",
    "8C:77:12": "Samsung", "94:35:0A": "Samsung", "A0:82:1F": "Samsung", "AC:5F:3E": "Samsung",
    "B4:3A:28": "Samsung", "BC:14:85": "Samsung", "C0:BD:D1": "Samsung", "CC:07:AB": "Samsung",
    "D0:22:BE": "Samsung", "D8:90:E8": "Samsung", "E4:7C:F9": "Samsung", "F0:25:B7": "Samsung",
    "F4:42:8F": "Samsung", "FC:A1:3E": "Samsung",
    # Google
    "00:1A:11": "Google", "3C:5A:B4": "Google", "54:60:09": "Google", "94:EB:2C": "Google",
    "A4:77:33": "Google", "D8:6C:63": "Google", "F4:F5:D8": "Google", "F8:8F:CA": "Google",
    # Intel
    "00:02:B3": "Intel", "00:13:02": "Intel", "00:1B:21": "Intel", "00:1E:64": "Intel",
    "00:21:6A": "Intel", "00:24:D7": "Intel", "34:13:E8": "Intel", "48:51:B7": "Intel",
    "5C:51:4F": "Intel", "68:05:CA": "Intel", "7C:B0:C2": "Intel", "84:3A:4B": "Intel",
    "94:65:9C": "Intel", "A4:4C:C8": "Intel", "B4:B6:76": "Intel", "C8:5B:76": "Intel",
    "D4:3D:7E": "Intel", "E8:B1:FC": "Intel", "F8:63:3F": "Intel",
    # Routers & Networking (TP-Link, Netgear, Asus, Cisco, Ubiquiti, MikroTik)
    "00:0A:EB": "TP-Link", "14:CC:20": "TP-Link", "50:C7:BF": "TP-Link", "60:E3:27": "TP-Link",
    "84:16:F9": "TP-Link", "98:DA:C4": "TP-Link", "B0:4E:26": "TP-Link", "C0:25:E9": "TP-Link",
    "E8:DE:27": "TP-Link", "F4:F2:6D": "TP-Link",
    "00:09:5B": "Netgear", "00:14:6C": "Netgear", "00:1E:2A": "Netgear", "20:4E:7F": "Netgear",
    "28:C6:8E": "Netgear", "84:1B:5E": "Netgear", "A0:21:B7": "Netgear", "C4:04:15": "Netgear",
    "00:0C:6E": "ASUS", "04:92:26": "ASUS", "10:BF:48": "ASUS", "2C:56:DC": "ASUS",
    "38:D5:47": "ASUS", "50:46:5D": "ASUS", "74:D0:2B": "ASUS", "AC:22:0B": "ASUS",
    "B0:6E:BF": "ASUS", "F4:6D:04": "ASUS",
    "00:00:0C": "Cisco", "00:1B:54": "Cisco", "00:26:CB": "Cisco", "04:DA:D2": "Cisco",
    "00:15:6D": "Ubiquiti", "00:27:22": "Ubiquiti", "24:A4:3C": "Ubiquiti", "44:D9:E7": "Ubiquiti",
    "78:8A:20": "Ubiquiti", "80:2A:A8": "Ubiquiti", "B4:FB:E4": "Ubiquiti", "F0:9F:C2": "Ubiquiti",
    "00:0C:42": "MikroTik", "4C:5E:0C": "MikroTik", "64:D1:54": "MikroTik", "CC:2D:E0": "MikroTik",
    # IoT / Smart Home (Espressif, Amazon, Sonos, Roku, Raspberry Pi)
    "18:FE:34": "Espressif", "24:0A:C4": "Espressif", "30:AE:A4": "Espressif", "5C:CF:7F": "Espressif",
    "84:F3:EB": "Espressif", "A4:CF:12": "Espressif", "BC:DD:C2": "Espressif", "CC:50:E3": "Espressif",
    "00:FC:8B": "Amazon", "0C:47:C9": "Amazon", "34:D2:70": "Amazon", "44:65:0D": "Amazon",
    "68:37:E9": "Amazon", "74:C2:46": "Amazon", "84:D6:D0": "Amazon", "F0:27:2D": "Amazon",
    "00:0E:58": "Sonos", "5C:AA:FD": "Sonos", "78:28:CA": "Sonos", "94:9F:3E": "Sonos",
    "B8:27:EB": "Raspberry Pi", "DC:A6:32": "Raspberry Pi", "E4:5F:01": "Raspberry Pi",
    "00:0D:4B": "Roku", "B0:A7:37": "Roku", "CC:6D:A0": "Roku", "D8:31:34": "Roku",
    # Consoles & TVs (Sony, Nintendo, Microsoft, LG)
    "00:04:1F": "Sony", "00:13:A9": "Sony", "00:D9:D1": "Sony", "28:0D:FC": "Sony",
    "78:C8:81": "Sony", "BC:60:A7": "Sony", "F8:D0:AC": "Sony",
    "00:09:BF": "Nintendo", "00:17:AB": "Nintendo", "34:AF:2C": "Nintendo", "98:B6:E9": "Nintendo",
    "00:0D:3A": "Microsoft", "00:50:F2": "Microsoft", "28:18:78": "Microsoft", "7C:1E:52": "Microsoft",
    "00:1E:75": "LG", "10:68:3F": "LG", "34:4D:F7": "LG", "64:99:5D": "LG", "A8:23:FE": "LG",
    # Xiaomi / Huawei / Dell / HP
    "04:CF:8C": "Xiaomi", "28:6C:07": "Xiaomi", "34:CE:00": "Xiaomi", "64:09:80": "Xiaomi",
    "78:11:DC": "Xiaomi", "F8:A4:5F": "Xiaomi",
    "00:E0:FC": "Huawei", "28:31:52": "Huawei", "48:46:FB": "Huawei", "88:28:B3": "Huawei",
    "00:14:22": "Dell", "14:FE:B5": "Dell", "18:03:73": "Dell", "F8:B1:56": "Dell",
    "00:17:A4": "HP", "00:21:5A": "HP", "3C:D9:2B": "HP", "D4:C9:EF": "HP",
}


def lookup_vendor(mac: str) -> str:
    if not mac:
        return "Unknown"
    parts = mac.upper().replace("-", ":").split(":")
    if len(parts) < 3:
        return "Unknown"
    prefix = ":".join(p.zfill(2) for p in parts[:3])
    if prefix in OUI_TABLE:
        return OUI_TABLE[prefix]
    # Check locally administered MAC bit (randomized MAC on modern iOS/Android)
    try:
        first_octet = int(parts[0], 16)
        if first_octet & 0x02:
            return "Private / Randomized MAC"
    except ValueError:
        pass
    return "Unknown"


def infer_device_type(
    ip: str,
    gateway: str | None,
    hostname: str,
    vendor: str,
    open_ports: list[int],
) -> Tuple[str, str]:
    """Return (device_type, friendly_label) based on network signals."""
    if gateway and ip == gateway:
        return "router", "Gateway / Router"

    h = (hostname or "").lower()
    v = (vendor or "").lower()

    if any(k in h for k in ("iphone", "android", "pixel", "galaxy", "oneplus", "phone")):
        return "smartphone", "Smartphone"
    if 62078 in open_ports:
        return "smartphone", "iPhone / iPad"
    if any(k in h for k in ("ipad", "tablet")):
        return "tablet", "Tablet"
    if any(k in h for k in ("macbook", "imac", "mac-", "laptop", "thinkpad", "xps", "desktop", "pc")):
        return "laptop", "Computer"
    if any(k in h for k in ("apple-tv", "appletv", "roku", "bravia", "webos", "tv", "chromecast")):
        return "tv", "Smart TV / Streamer"
    if any(k in h for k in ("playstation", "ps5", "ps4", "xbox", "nintendo", "switch")):
        return "console", "Game Console"
    if any(k in v for k in ("espressif", "sonos", "raspberry", "amazon")):
        return "iot", "Smart / IoT Device"
    if any(k in v for k in ("ubiquiti", "mikrotik", "tp-link", "netgear", "asus", "cisco")):
        return "router", "Network Gear"
    if "apple" in v:
        return "laptop", "Apple Device"
    if "samsung" in v or "xiaomi" in v or "huawei" in v or "private" in v:
        return "smartphone", "Mobile Device"
    if "sony" in v or "nintendo" in v:
        return "console", "Console / Media"
    if "intel" in v or "dell" in v or "hp" in v:
        return "laptop", "PC / Workstation"
    return "unknown", "Network Node"

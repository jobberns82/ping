import re


def norm_mac(mac):
    """Maakt van elk MAC-formaat 12 kleine hexcijfers: 5C-2F-AF.. en 5c:2f:af.. zijn gelijk."""
    return re.sub(r"[^0-9a-f]", "", str(mac or "").lower())


def is_private_mac(mac):
    """Willekeurig (privacy) MAC-adres: tweede bit van het eerste byte staat aan."""
    m = norm_mac(mac)
    if len(m) != 12:
        return False
    return bool(int(m[1], 16) & 0x2)


ICON_WORDS = [
    ("router", ("deco", "router", "gateway")),
    ("server", ("zima", "server", "nas", "synology", "proxmox")),
    ("tv", ("appletv", "apple tv", "webos", "bravia", "chromecast", "tv", "shield")),
    ("speaker", ("homepod", "sonos", "speaker", "echo", "soundbar")),
    ("phone", ("iphone", "android", "galaxy", "pixel", "phone")),
    ("tablet", ("ipad", "tablet")),
    ("laptop", ("macbook", "laptop", "mini-van", "mac", "imac")),
    ("printer", ("brw", "printer", "canon", "epson", "hp")),
    ("camera", ("cam", "camera")),
    ("doorbell", ("doorbell", "deurbel")),
    ("thermostat", ("tado", "thermostat", "nest")),
    ("heater", ("heater", "kachel")),
    ("plug", ("socket", "plug", "stekker")),
    ("solar", ("envoy", "enphase", "solar", "zonne")),
    ("sensor", ("p1meter", "meter", "sensor")),
]
VALID_ICONS = {
    "phone", "tablet", "laptop", "desktop", "tv", "speaker", "printer", "camera", "router",
    "server", "game", "iot", "thermostat", "airco", "heater", "fan", "purifier", "sensor",
    "plug", "lamp", "lock", "doorbell", "vacuum", "blinds", "hub", "smoke", "solar", "ev",
    "unknown",
}


def guess_icon(*texts):
    """Raadt een icoon op naam. Alleen als terugval wanneer Peek er geen heeft."""
    text = " ".join(t for t in texts if t).lower()
    for icon, words in ICON_WORDS:
        if any(w in text for w in words):
            return icon
    return "unknown"

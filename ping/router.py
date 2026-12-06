"""Verbinding met de TP-Link router. Lezen altijd; schrijven alleen wat de router echt ondersteunt."""
import math
import random
import threading
import time

TOGGLE_BANDS = {
    "guest": ("WIFI_GUEST_2G", "WIFI_GUEST_5G", "WIFI_GUEST_6G"),
    "iot": ("WIFI_IOT_2G", "WIFI_IOT_5G", "WIFI_IOT_6G"),
}
STATUS_FLAGS = {
    "guest": ("guest_2g_enable", "guest_5g_enable", "guest_5g_2_enable", "guest_6g_enable"),
    "iot": ("iot_2g_enable", "iot_5g_enable", "iot_6g_enable"),
}


def _mac12(x):
    return "".join(ch for ch in str(x or "").lower() if ch in "0123456789abcdef")[:12]


class Unsupported(Exception):
    """De router (of de bibliotheek) kan dit niet."""


def _s(x):
    return "" if x is None else str(x)


def _toggles(st):
    """Alleen wat de router meldt: een vlag die None is bestaat niet op dit model."""
    out = {}
    for name, flags in STATUS_FLAGS.items():
        vals = [getattr(st, f, None) for f in flags]
        vals = [v for v in vals if v is not None]
        if vals:
            out[name] = any(vals)
    return out


class TplinkSource:
    """Gebruikt de bibliotheek tplinkrouterc6u. Wordt pas geladen als hij nodig is."""

    def __init__(self, url, user, password, speed_unit="bytes"):
        self.url, self.user, self.password = url, user, password
        self.factor = 8 if speed_unit == "bytes" else 1
        self.client = None
        self.lock = threading.RLock()   # één opdracht tegelijk naar de router
        self.toggles = {}

    def _client(self):
        if self.client is None:
            from tplinkrouterc6u import TplinkRouterProvider
            self.client = TplinkRouterProvider.get_client(self.url, self.password, self.user)
            self.client.authorize()
        return self.client

    def fetch(self):
        with self.lock:
            try:
                st = self._client().get_status()
            except Exception:
                self.close()
                raise
        devices = []
        for d in st.devices:
            devices.append({
                "mac": _s(getattr(d, "macaddr", "")),
                "ip": _s(getattr(d, "ipaddr", "")),
                "name": _s(getattr(d, "hostname", "")),
                "down_bps": (getattr(d, "down_speed", 0) or 0) * self.factor,
                "up_bps": (getattr(d, "up_speed", 0) or 0) * self.factor,
                "traffic": getattr(d, "traffic_usage", None),
                "online_seconds": getattr(d, "online_time", None),
            })
        self.toggles = _toggles(st)
        info = {
            "internet": _s(getattr(st, "internet_status", "")),
            "uptime": getattr(st, "wan_ipv4_uptime", None),
            "cpu": getattr(st, "cpu_usage", None),
            "mem": getattr(st, "mem_usage", None),
            "toggles": dict(self.toggles),
        }
        return {"devices": devices, "info": info}

    # ---- wat kan deze router? ----
    def caps(self):
        methods = []
        with self.lock:
            if self.client is not None:
                methods = sorted(m for m in dir(self.client) if not m.startswith("_") and callable(getattr(self.client, m, None)))
        return {
            "toggles": sorted(self.toggles), "reboot": "reboot" in methods,
            "reserve": "add_ipv4_reservation" in methods, "block": "block_device" in methods and "unblock_device" in methods, "dns": "request" in methods and self._dns_readable(),
            "methods": methods,
        }

    def _dns_readable(self):
        if getattr(self, "_dns_ok", False):
            return True
        try:
            self.get_dns()
            return True
        except Exception:
            return False

    # ---- schrijven ----
    def set_toggle(self, name, enable):
        if name not in self.toggles:
            raise Unsupported("Deze router meldt geen " + name + "-netwerk")
        with self.lock:
            c = self._client()
            from tplinkrouterc6u import Wifi
            ok, errors = 0, []
            for band in TOGGLE_BANDS[name]:
                w = getattr(Wifi, band, None)
                if w is None:
                    continue
                try:
                    c.set_wifi(w, bool(enable))
                    ok += 1
                except Exception as e:
                    errors.append(f"{band}: {type(e).__name__}")
            if not ok:
                raise RuntimeError("Schakelen mislukt (" + ", ".join(errors) + ")" if errors else "Schakelen niet mogelijk")
            self.toggles[name] = bool(enable)

    def reboot(self):
        with self.lock:
            c = self._client()
            if not hasattr(c, "reboot"):
                raise Unsupported("De bibliotheek kan deze router niet herstarten")
            c.reboot()
            self.close()

    def reserve(self, mac, ip):
        with self.lock:
            c = self._client()
            try:
                from tplinkrouterc6u import IPv4Reservation
            except ImportError:
                raise Unsupported("Vaste IP's worden door deze bibliotheekversie niet ondersteund")
            res = IPv4Reservation(mac.upper().replace(":", "-"), ip, "", True)
            existing = []
            if hasattr(c, "get_ipv4_reservations"):
                try:
                    existing = list(c.get_ipv4_reservations() or [])
                except Exception:
                    existing = []
            mine = [r for r in existing if _mac12(getattr(r, "macaddress", "")) == _mac12(mac)]
            if mine and hasattr(c, "update_ipv4_reservation"):
                c.update_ipv4_reservation(res)
            elif hasattr(c, "add_ipv4_reservation"):
                c.add_ipv4_reservation(res)
            else:
                raise Unsupported("Vaste IP's worden door deze bibliotheekversie niet ondersteund")

    def block(self, mac, blocked):
        with self.lock:
            c = self._client()
            fn = getattr(c, "block_device" if blocked else "unblock_device", None)
            if fn is None:
                raise Unsupported("Blokkeren wordt door deze bibliotheekversie niet ondersteund")
            fn(mac.upper().replace(":", "-"))
            self._blocked = None

    WAN_FORMS = ("wan_ipv4_dynamic", "wan_ipv4_static", "wan_ipv4_pppoe", "internet", "wan_ipv4_dhcp")

    def probe_wan(self):
        """Alleen lezen: probeert een paar bekende leesopdrachten en geeft terug wat de router antwoordt."""
        out = {}
        with self.lock:
            c = self._client()
            req = getattr(c, "request", None)
            if req is None:
                raise Unsupported("Deze bibliotheekversie heeft geen losse opdracht (request)")
            for form in self.WAN_FORMS:
                try:
                    r = req("admin/network?form=" + form, "operation=read")
                    out[form] = r if isinstance(r, (dict, list, str, int, float, bool, type(None))) else str(r)
                except Exception as e:
                    out[form] = "fout: " + type(e).__name__ + ": " + str(e)[:120]
        return out

    DNS_FORM = "admin/network?form=wan_ipv4_dynamic"
    DNS_KEEP = ("conntype", "hostname", "mtu", "unicast", "mac_clone_type")

    def _read_wan(self, c):
        r = c.request(self.DNS_FORM, "operation=read")
        if not isinstance(r, dict) or "dns_mode" not in r:
            raise Unsupported("Deze router geeft zijn DNS-instelling niet door zoals verwacht")
        if r.get("conntype") not in (None, "dhcp"):
            raise Unsupported("De DNS-schakelaar werkt alleen als de router het internet via DHCP krijgt")
        return r

    def get_dns(self):
        """provider = DNS automatisch van de provider, eigen = vaste DNS (AdGuard) ingevuld in de router."""
        with self.lock:
            r = self._read_wan(self._client())
        self._dns_ok = True
        return "provider" if r.get("dns_mode") == "dynamic" else "eigen"

    def set_dns(self, mode):
        if mode not in ("provider", "eigen"):
            raise Unsupported("Onbekende stand")
        with self.lock:
            c = self._client()
            cur = self._read_wan(c)
            if not (cur.get("manual_pridns") or "").strip() or cur.get("manual_pridns") == "0.0.0.0":
                raise Unsupported("Er staat geen eigen DNS in de router om naar terug te schakelen")
            want = "dynamic" if mode == "provider" else "static"
            if cur.get("dns_mode") == want:
                return

            def schrijf(dns_mode):
                data = {k: cur[k] for k in self.DNS_KEEP if k in cur}
                data.update({"dns_mode": dns_mode, "manual_pridns": cur.get("manual_pridns", ""), "manual_snddns": cur.get("manual_snddns", "")})
                from urllib.parse import urlencode
                c.request(self.DNS_FORM, "operation=write&" + urlencode(data))

            try:
                schrijf(want)
                nu = self._read_wan(c)
            except Exception:
                try:
                    schrijf(cur.get("dns_mode") or "static")   # terugzetten
                except Exception:
                    pass
                raise
            if nu.get("dns_mode") != want:
                try:
                    schrijf(cur.get("dns_mode") or "static")
                except Exception:
                    pass
                raise RuntimeError("De router nam de wijziging niet over, de oude instelling is teruggezet")

    def blocked_macs(self):
        if getattr(self, "_blocked", None) is not None:
            return self._blocked
        out = set()
        with self.lock:
            c = self.client
            if c is not None and hasattr(c, "get_blocked_devices"):
                try:
                    for d in c.get_blocked_devices() or []:
                        out.add(_mac12(getattr(d, "macaddress", None) or getattr(d, "macaddr", None) or d))
                except Exception:
                    pass
        out.discard("")
        if c is not None:
            self._blocked = out
        return out

    def close(self):
        c, self.client = self.client, None
        try:
            if c is not None:
                c.logout()
        except Exception:
            pass


class DemoSource:
    """Verzonnen apparaten met bewegende snelheden. Alle functies werken in het geheugen, voor screenshots en tests."""

    DEVICES = [
        ("c8:fe:0f:fd:98:eb", "192.168.2.3", "ZimaOS", 2_800_000, 1_800_000),
        ("6c:1f:f7:20:c9:f0", "192.168.2.9", "Mini-van-Job", 900_000, 2_400_000),
        ("58:d3:49:0a:82:94", "192.168.2.105", "HomePodderkamer", 6_000, 15_000),
        ("5c:2f:af:46:f4:72", "192.168.2.34", "HW-energysocket-46F472", 250, 220),
        ("00:1d:c0:86:00:7e", "192.168.2.120", "envoy", 100, 100),
        ("20:04:84:18:5b:55", "192.168.2.240", "iPad-van-Job-2", 40_000, 700_000),
        ("c0:95:6d:64:02:8f", "192.168.2.75", "AppleTVoonkamer", 0, 0),
        ("b2:4b:80:53:08:7e", "192.168.2.28", "iPhone", 12_000, 90_000),
        ("6c:15:db:a2:e8:6e", "192.168.2.191", "LGwebOSTV", 0, 0),
        ("8c:85:80:7d:c3:4c", "192.168.2.116", "Indoorcam", 180_000, 4_000),
        ("ec:e5:12:18:e4:45", "192.168.2.117", "tado", 300, 200),
        ("54:ef:44:4e:62:d9", "192.168.2.118", "Doorbell", 1_000, 900),
    ]

    def __init__(self):
        self.t0 = time.time()
        self.toggles = {"guest": False, "iot": False}
        self.blocked = set()
        self.dns = "eigen"
        self.reservations = {}
        self.traffic = {m: (i + 1) * 123_456_789 for i, (m, *_r) in enumerate(self.DEVICES)}
        self.last = self.t0

    def fetch(self):
        now = time.time()
        t = now - self.t0
        dt, self.last = now - self.last, now
        out = []
        for i, (mac, ip, name, up, down) in enumerate(self.DEVICES):
            wave = 0.55 + 0.45 * math.sin(t / 3 + i)
            j = random.uniform(0.9, 1.1)
            blocked = mac.replace(":", "") in self.blocked
            u, d = (0, 0) if blocked else (int(up * 8 * wave * j), int(down * 8 * wave * j))
            # teller loopt echt op, zodat verbruik per dag iets laat zien
            self.traffic[mac] += int((u + d) / 8 * max(dt, 0))
            out.append({
                "mac": mac, "ip": self.reservations.get(mac, ip), "name": name,
                "down_bps": d, "up_bps": u, "traffic": self.traffic[mac], "online_seconds": 3600 * (i + 1) * 7,
            })
        return {"devices": out, "info": {"internet": "connected", "uptime": 117_597, "cpu": 0.03, "mem": 0.42, "toggles": dict(self.toggles)}}

    def caps(self):
        return {"toggles": sorted(self.toggles), "reboot": True, "reserve": True, "block": True, "dns": True,
                "methods": ["authorize", "get_status", "reboot", "set_wifi", "set_ipv4_reservation"]}

    def set_toggle(self, name, enable):
        if name not in self.toggles:
            raise Unsupported("Onbekend netwerk")
        self.toggles[name] = bool(enable)

    def reboot(self):
        pass

    def reserve(self, mac, ip):
        self.reservations[mac] = ip

    def block(self, mac, blocked):
        (self.blocked.add if blocked else self.blocked.discard)(mac.replace(":", ""))

    def get_dns(self):
        return self.dns

    def set_dns(self, mode):
        if mode not in ("provider", "eigen"):
            raise Unsupported("Onbekende stand")
        self.dns = mode

    def blocked_macs(self):
        return set(self.blocked)

    def close(self):
        pass


DEMO_PEEK = {
    "c8fe0ffd98eb": {"name": "ZimaOS server", "customName": "ZimaOS server", "note": "Thuisserver", "icon": "server", "vendor": "ASRock", "privateMac": False},
    "6c1ff720c9f0": {"name": "Mini van Job", "customName": "Mini van Job", "note": "", "icon": "desktop", "vendor": "Apple", "privateMac": False},
    "58d3490a8294": {"name": "HomePod Kantoor", "customName": "HomePod Kantoor", "note": "", "icon": "speaker", "vendor": "Apple", "privateMac": False},
    "5c2faf46f472": {"name": "Energiestekker", "customName": "Energiestekker", "note": "", "icon": "plug", "vendor": "HomeWizard", "privateMac": False},
    "001dc086007e": {"name": "Zonnepanelen", "customName": "Zonnepanelen", "note": "", "icon": "solar", "vendor": "Enphase", "privateMac": False},
    "200484185b55": {"name": "iPad van Job", "customName": "iPad van Job", "note": "", "icon": "tablet", "vendor": "Apple", "privateMac": False},
    "c0956d64028f": {"name": "Apple TV woonkamer", "customName": "Apple TV woonkamer", "note": "", "icon": "tv", "vendor": "Apple", "privateMac": False},
    "b24b8053087e": {"name": "iPhone", "customName": "", "note": "", "icon": "phone", "vendor": "", "privateMac": True},
    "6c15dba2e86e": {"name": "LG televisie", "customName": "LG televisie", "note": "", "icon": "tv", "vendor": "LG", "privateMac": False},
    "8c85807dc34c": {"name": "Binnencamera", "customName": "Binnencamera", "note": "", "icon": "camera", "vendor": "", "privateMac": False},
    "ece5121 8e445".replace(" ", ""): {"name": "Thermostaat", "customName": "Thermostaat", "note": "", "icon": "thermostat", "vendor": "tado", "privateMac": False},
    "54ef444e62d9": {"name": "Deurbel", "customName": "Deurbel", "note": "", "icon": "doorbell", "vendor": "", "privateMac": False},
}

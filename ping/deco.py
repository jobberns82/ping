"""Alleen lezen: kijkt wat de Deco over zijn nodes en apparaten meldt. Doet niets met wifi-instellingen."""
import threading
from enum import Enum

_GEVOELIG = ("pass", "pwd", "secret", "token", "stok", "key")


def _plat(o, diep=0):
    if diep > 3:
        return str(o)
    if isinstance(o, Enum):
        return f"{o.name} ({o.value})"
    if isinstance(o, (str, int, float, bool)) or o is None:
        return o
    if isinstance(o, dict):
        return {str(k): ("***" if any(w in str(k).lower() for w in _GEVOELIG) else _plat(v, diep + 1)) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [_plat(v, diep + 1) for v in o]
    if hasattr(o, "__dict__"):
        return _plat({k: v for k, v in vars(o).items() if not k.startswith("_")}, diep + 1)
    return str(o)


def _kort(o, n=5):
    """Lijsten inkorten tot de eerste n items, zodat de uitlezing leesbaar blijft."""
    if isinstance(o, dict):
        return {k: _kort(v, n) for k, v in o.items()}
    if isinstance(o, list):
        return [_kort(v, n) for v in o[:n]] + ([f"... nog {len(o) - n}"] if len(o) > n else [])
    return o


class DecoProbe:
    def __init__(self, url, user, password):
        self.url, self.user, self.password = url, user, password
        self.lock = threading.Lock()

    @property
    def enabled(self):
        return bool(self.url and self.password)

    def client(self):
        from tplinkrouterc6u import TPLinkDecoClient
        # De Deco heeft een eigen (zelf ondertekend) certificaat: alleen voor deze lokale verbinding niet controleren.
        try:
            return TPLinkDecoClient(self.url, self.password, verify_ssl=False)
        except TypeError:
            try:
                return TPLinkDecoClient(self.url, self.password, self.user, verify_ssl=False)
            except TypeError:
                c = TPLinkDecoClient(self.url, self.password)
                if hasattr(c, "_verify_ssl"):
                    c._verify_ssl = False
                return c

    def probe(self):
        out = {}
        with self.lock:
            c = self.client()
            c.authorize()
            try:
                try:
                    out["nodes"] = _plat(c.get_mesh_nodes())
                except Exception as e:
                    out["nodes"] = "fout: " + type(e).__name__ + ": " + str(e)[:120]
                try:
                    st = c.get_status()
                    devs = list(getattr(st, "devices", []) or [])
                    out["apparaten_totaal"] = len(devs)
                    out["voorbeeld"] = [_plat({k: getattr(d, k, None) for k in ("type", "signal", "ap_name", "ssid", "frequency", "hostname", "macaddr", "ipaddr", "down_speed", "up_speed", "active")}) for d in devs[:8]]
                except Exception as e:
                    out["status"] = "fout: " + type(e).__name__ + ": " + str(e)[:120]
                # Ruwe antwoorden (alleen lezen) om te zien welke velden jouw Deco geeft per node en per apparaat
                import json
                out["methoden"] = sorted(n for n in dir(c) if not n.startswith("_") and callable(getattr(c, n, None)))
                for naam, pad, data in (
                    ("ruw_nodes", "admin/device?form=device_list", {"operation": "read"}),
                    ("ruw_apparaten", "admin/client?form=client_list", {"operation": "read", "params": {"device_mac": "default"}}),
                ):
                    try:
                        r = c.request(pad, json.dumps(data))
                        out[naam] = _kort(_plat(r))
                    except Exception as e:
                        out[naam] = "fout: " + type(e).__name__ + ": " + str(e)[:120]
            finally:
                try:
                    c.logout()
                except Exception:
                    pass
        return out


BAND = {"2G": "2,4 GHz", "5G": "5 GHz", "6G": "6 GHz"}
NETWERK = {"HOST": "Wifi", "IOT": "IoT", "GUEST": "Gast"}


def conn_label(type_name):
    """WIRED, HOST_5G, IOT_2G, GUEST_6G... naar een korte leesbare tekst."""
    t = str(type_name or "").upper()
    if t == "WIRED":
        return "Kabel"
    soort, _, band = t.partition("_")
    if soort in NETWERK:
        return NETWERK[soort] + (" " + BAND[band] if band in BAND else "")
    return ""


class DecoSource:
    """Leest elke 30 seconden hoe apparaten verbonden zijn (kabel of wifi) en de Deco-nodes. Alleen lezen."""

    def __init__(self, probe, interval=30.0):
        self.p, self.interval = probe, interval
        self.lock = threading.Lock()
        self.conn, self.nodes, self.error, self.ok = {}, [], "", False
        self._stop = threading.Event()

    @property
    def enabled(self):
        return self.p.enabled

    def start(self):
        if self.enabled:
            threading.Thread(target=self._loop, name="deco", daemon=True).start()

    def _loop(self):
        while not self._stop.is_set():
            self.refresh()
            self._stop.wait(self.interval)

    def refresh(self):
        from .util import norm_mac
        try:
            with self.p.lock:
                c = self.p.client()
                c.authorize()
                try:
                    st = c.get_status()
                    try:
                        nodes = c.get_mesh_nodes()
                    except Exception:
                        nodes = []
                finally:
                    try:
                        c.logout()
                    except Exception:
                        pass
            conn = {}
            for d in list(getattr(st, "devices", []) or []):
                t = getattr(d, "type", None)
                conn[norm_mac(getattr(d, "macaddr", ""))] = conn_label(getattr(t, "name", t))
            nl = [{"name": n.name, "master": bool(getattr(n, "is_main_router", False)), "status": str(getattr(n, "status", "") or ""),
                   "internet": str(getattr(n, "internet_status", "") or "").lower() in ("online", "connected")} for n in nodes]
            with self.lock:
                self.conn, self.nodes, self.error, self.ok = conn, nl, "", True
        except Exception as e:
            with self.lock:
                self.error, self.ok = f"{type(e).__name__}: {e}"[:200], False

    def view(self):
        with self.lock:
            return {"enabled": self.enabled, "ok": self.ok, "error": self.error, "conn": dict(self.conn), "nodes": list(self.nodes)}


class DemoDeco:
    enabled = True

    def start(self):
        pass

    def _conn(self):
        from .router import DemoSource
        labels = ["Kabel", "Wifi 5 GHz", "Wifi 6 GHz", "IoT 2,4 GHz", "Wifi 5 GHz", "Kabel"]
        from .util import norm_mac
        return {norm_mac(d[0]): labels[i % len(labels)] for i, d in enumerate(DemoSource.DEVICES)}

    def view(self):
        return {"enabled": True, "ok": True, "error": "",
                "conn": self._conn(),
                "nodes": [{"name": "Living Room", "master": True, "status": "connected", "internet": True},
                          {"name": "Office", "master": False, "status": "connected", "internet": True},
                          {"name": "Zolder", "master": False, "status": "connected", "internet": True}]}
